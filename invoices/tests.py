from datetime import date, timedelta
from decimal import Decimal
from smtplib import SMTPException
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from clients.models import Client

from .models import Invoice, LineItem


def item_data(*items, initial=0):
    """Formset POST data for (description, quantity, unit_price) tuples."""
    data = {"items-TOTAL_FORMS": len(items), "items-INITIAL_FORMS": initial}
    for index, (description, quantity, unit_price) in enumerate(items):
        data[f"items-{index}-description"] = description
        data[f"items-{index}-quantity"] = quantity
        data[f"items-{index}-unit_price"] = unit_price
    return data


class InvoiceTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("owner", email="owner@example.com")
        self.customer = Client.objects.create(
            owner=self.user, name="Acme & <Sons>", email="acme@example.com"
        )
        self.client.force_login(self.user)

    def make_invoice(self, number="INV-0001", price="100.00", **kwargs):
        today = date.today()
        values = {"issue_date": today, "due_date": today + timedelta(days=30), **kwargs}
        invoice = Invoice.objects.create(
            owner=self.user, client=self.customer, number=number, **values
        )
        LineItem.objects.create(
            invoice=invoice, description="Design", quantity=2, unit_price=price
        )
        return invoice

    def form_data(self, **overrides):
        return {
            "client": self.customer.pk,
            "currency": "USD",
            "issue_date": "2026-01-01",
            "due_date": "2026-01-31",
            "status": "draft",
            "tax_rate": "16.00",
            **overrides,
        }


class InvoiceModelTests(InvoiceTestCase):
    def test_totals(self):
        invoice = self.make_invoice(price="10.55", tax_rate=Decimal("16"))
        LineItem.objects.create(
            invoice=invoice, description="Hosting", quantity="1.5", unit_price="3.00"
        )
        self.assertEqual(invoice.subtotal, Decimal("25.60"))
        self.assertEqual(invoice.tax_amount, Decimal("4.10"))
        self.assertEqual(invoice.total, Decimal("29.70"))

    def test_only_sent_invoices_past_due_are_overdue(self):
        today = date.today()
        yesterday = today - timedelta(days=1)
        for status, due, expected in (
            ("sent", yesterday, True),
            ("sent", today, False),
            ("draft", yesterday, False),
            ("paid", yesterday, False),
        ):
            with self.subTest(status=status, due=due):
                self.assertIs(Invoice(status=status, due_date=due).is_overdue, expected)


class InvoicePageTests(InvoiceTestCase):
    def test_create_numbers_invoices_in_order(self):
        for expected in ("INV-0001", "INV-0002"):
            data = self.form_data() | item_data(("Design", "2", "50"))
            response = self.client.post(reverse("invoice_create"), data)
            invoice = Invoice.objects.get(number=expected)
            self.assertRedirects(response, invoice.get_absolute_url())
            self.assertEqual(invoice.total, Decimal("116.00"))

    def test_create_rejects_bad_input(self):
        other = Client.objects.create(owner=User.objects.create_user("x"), name="Other")
        item = ("Design", "1", "50")
        for label, data in {
            "no items": self.form_data() | item_data(),
            "due before issue": self.form_data(due_date="2025-12-31") | item_data(item),
            "someone else's client": self.form_data(client=other.pk) | item_data(item),
        }.items():
            with self.subTest(label):
                response = self.client.post(reverse("invoice_create"), data)
                self.assertEqual(response.status_code, 200)
                self.assertFalse(Invoice.objects.exists())

    def test_edit_updates_and_removes_items(self):
        invoice = self.make_invoice()
        item = invoice.items.get()
        data = self.form_data() | item_data(
            ("Design", "2", "100"), ("Logo", "1", "75"), initial=1
        )
        data |= {"items-0-id": item.pk, "items-0-DELETE": "on"}
        self.client.post(reverse("invoice_update", args=[invoice.pk]), data)
        self.assertEqual([i.description for i in invoice.items.all()], ["Logo"])

    def test_detail_has_a_heading_for_every_column(self):
        response = self.client.get(self.make_invoice().get_absolute_url())
        self.assertContains(response, "<th>Unit price (USD)</th>", html=True)

    def test_status_change_ignores_unknown_values(self):
        invoice = self.make_invoice()
        url = reverse("invoice_set_status", args=[invoice.pk])
        for posted, expected in (("sent", "sent"), ("bogus", "sent"), ("paid", "paid")):
            self.client.post(url, {"status": posted})
            invoice.refresh_from_db()
            self.assertEqual(invoice.status, expected)
        self.assertEqual(self.client.get(url).status_code, 405)

    def test_list_filters(self):
        past = date.today() - timedelta(days=1)
        self.make_invoice("INV-0001")
        self.make_invoice("INV-0002", status="sent", due_date=past)
        response = self.client.get(reverse("invoice_list"), {"status": "overdue"})
        self.assertEqual([i.number for i in response.context["invoices"]], ["INV-0002"])

    def test_dashboard_keeps_currencies_apart(self):
        past = date.today() - timedelta(days=1)
        self.make_invoice("INV-0001", status="sent", currency="USD")
        self.make_invoice("INV-0002", status="sent", currency="ZMW", due_date=past)
        self.make_invoice("INV-0003", status="paid", currency="USD")
        context = self.client.get(reverse("dashboard")).context
        self.assertEqual(
            context["outstanding_totals"], [("USD", Decimal(200)), ("ZMW", Decimal(200))]
        )
        self.assertEqual(context["overdue_totals"], [("ZMW", Decimal(200))])
        self.assertEqual(context["paid_totals"], [("USD", Decimal(200))])

    def test_pdf_handles_special_characters(self):
        invoice = self.make_invoice(notes="Thanks & <b>bye")
        response = self.client.get(reverse("invoice_pdf", args=[invoice.pk]))
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_pdf_handles_very_long_address(self):
        self.customer.address = "Line\n" * 400
        self.customer.save()
        invoice = self.make_invoice()
        response = self.client.get(reverse("invoice_pdf", args=[invoice.pk]))
        self.assertEqual(response.status_code, 200)

    def test_line_items_of_other_users_cannot_be_edited(self):
        invoice = self.make_invoice()
        item = invoice.items.get()
        self.user = User.objects.create_user("other")
        self.customer = Client.objects.create(owner=self.user, name="Other")
        own = self.make_invoice()
        self.client.force_login(self.user)
        data = self.form_data() | item_data(("Changed", "1", "1"), initial=1)
        data["items-0-id"] = item.pk
        self.client.post(reverse("invoice_update", args=[own.pk]), data)
        item.refresh_from_db()
        self.assertEqual(item.description, "Design")
        self.assertEqual(item.invoice, invoice)

    def test_delete(self):
        invoice = self.make_invoice()
        self.client.post(reverse("invoice_delete", args=[invoice.pk]))
        self.assertFalse(Invoice.objects.exists())

    def test_other_users_get_404(self):
        invoice = self.make_invoice()
        self.client.force_login(User.objects.create_user("other"))
        for action in ("detail", "update", "delete", "pdf", "email"):
            with self.subTest(action):
                url = reverse(f"invoice_{action}", args=[invoice.pk])
                self.assertEqual(self.client.get(url).status_code, 404)
        for action in ("update", "delete", "set_status", "email"):
            with self.subTest(f"POST {action}"):
                url = reverse(f"invoice_{action}", args=[invoice.pk])
                self.assertEqual(self.client.post(url).status_code, 404)


@override_settings(EMAIL_ENABLED=True)
class InvoiceEmailTests(InvoiceTestCase):
    message = {"to": "acme@example.com", "subject": "Your invoice", "message": "Hello"}

    def setUp(self):
        super().setUp()
        self.invoice = self.make_invoice()
        self.url = reverse("invoice_email", args=[self.invoice.pk])

    def test_form_is_prefilled(self):
        initial = self.client.get(self.url).context["form"].initial
        self.assertEqual(initial["to"], "acme@example.com")
        self.assertIn("USD 200.00", initial["message"])

    def test_sends_pdf_and_marks_draft_as_sent(self):
        self.assertRedirects(
            self.client.post(self.url, self.message), self.invoice.get_absolute_url()
        )
        (email,) = mail.outbox
        self.assertEqual(email.to, ["acme@example.com"])
        self.assertEqual(email.reply_to, ["owner@example.com"])
        attachment = email.attachments[0]
        self.assertEqual(attachment.filename, "INV-0001.pdf")
        self.assertTrue(attachment.content.startswith(b"%PDF"))
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, "sent")

    def test_emailing_a_paid_invoice_keeps_it_paid(self):
        Invoice.objects.update(status="paid")
        self.client.post(self.url, self.message)
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, "paid")

    def test_failure_is_reported_and_invoice_stays_a_draft(self):
        with (
            patch("invoices.emails.EmailMessage.send", side_effect=SMTPException),
            self.assertLogs("invoices.emails", "ERROR"),
        ):
            response = self.client.post(self.url, self.message)
        self.assertContains(response, "couldn&#x27;t be sent")
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, "draft")

    def test_line_breaks_in_subject_are_removed(self):
        self.client.post(self.url, self.message | {"subject": "Hi\r\nBcc: a@b.com"})
        self.assertEqual(mail.outbox[0].subject, "Hi Bcc: a@b.com")

    @override_settings(EMAIL_ENABLED=False)
    def test_unavailable_without_a_mail_server(self):
        self.assertNotContains(
            self.client.get(self.invoice.get_absolute_url()), self.url
        )
        self.client.post(self.url, self.message)
        self.assertEqual(mail.outbox, [])
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, "draft")
