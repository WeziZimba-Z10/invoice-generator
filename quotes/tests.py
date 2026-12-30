from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from clients.models import Client
from invoices.models import Invoice
from invoices.tests import item_data

from .models import Quote, QuoteLineItem


class QuoteTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("owner")
        self.customer = Client.objects.create(
            owner=self.user, name="Acme", email="acme@example.com"
        )
        self.client.force_login(self.user)
        self.quote = Quote.objects.create(
            owner=self.user,
            client=self.customer,
            number="QUO-0001",
            currency="ZMW",
            issue_date=date.today(),
            expiry_date=date.today() + timedelta(days=30),
            tax_rate=Decimal("16"),
            notes="50% up front",
        )
        for description, price in (("Design", "100"), ("Hosting", "20")):
            QuoteLineItem.objects.create(
                quote=self.quote, description=description, quantity=2, unit_price=price
            )

    def url(self, action):
        return reverse(f"quote_{action}", args=[self.quote.pk])

    def form_data(self, **overrides):
        return {
            "client": self.customer.pk,
            "currency": "USD",
            "issue_date": "2026-01-01",
            "expiry_date": "2026-01-31",
            "status": "draft",
            "tax_rate": "0",
            **overrides,
        }

    def test_create(self):
        data = self.form_data() | item_data(("Logo", "1", "75"))
        response = self.client.post(reverse("quote_create"), data)
        quote = Quote.objects.get(number="QUO-0002")
        self.assertRedirects(response, quote.get_absolute_url())
        self.assertEqual(quote.total, Decimal("75.00"))

    def test_expiry_cannot_be_before_issue_date(self):
        data = self.form_data(expiry_date="2025-12-31") | item_data(("Logo", "1", "75"))
        response = self.client.post(reverse("quote_create"), data)
        self.assertContains(response, "expiry date can&#x27;t be before")

    def test_expired_label_and_filter(self):
        Quote.objects.update(status="sent", expiry_date=date.today() - timedelta(days=1))
        response = self.client.get(reverse("quote_list"), {"status": "expired"})
        self.assertContains(response, "QUO-0001")
        self.assertContains(response, "badge-expired")

    def test_convert_copies_everything_into_a_draft_invoice(self):
        response = self.client.post(self.url("convert"))
        invoice = Invoice.objects.get()
        self.assertRedirects(response, invoice.get_absolute_url())
        self.quote.refresh_from_db()
        self.assertEqual(self.quote.invoice, invoice)
        self.assertEqual(self.quote.status, "accepted")
        self.assertEqual(invoice.number, "INV-0001")
        self.assertEqual(invoice.status, "draft")
        self.assertEqual(invoice.owner, self.user)
        for field in ("client", "currency", "tax_rate", "notes", "total"):
            self.assertEqual(getattr(invoice, field), getattr(self.quote, field), field)
        self.assertEqual(
            [i.description for i in invoice.items.order_by("pk")], ["Design", "Hosting"]
        )

    def test_convert_twice_creates_one_invoice(self):
        self.client.post(self.url("convert"))
        self.client.post(self.url("convert"))
        self.assertEqual(Invoice.objects.count(), 1)

    def test_declined_quote_cannot_be_converted(self):
        Quote.objects.update(status="declined")
        self.client.post(self.url("convert"))
        self.assertFalse(Invoice.objects.exists())

    def test_converted_quote_is_locked(self):
        self.client.post(self.url("convert"))
        self.client.post(self.url("set_status"), {"status": "declined"})
        self.quote.refresh_from_db()
        self.assertEqual(self.quote.status, "accepted")
        self.assertRedirects(
            self.client.get(self.url("update")), self.quote.get_absolute_url()
        )

    def test_quote_can_be_converted_again_after_invoice_is_deleted(self):
        self.client.post(self.url("convert"))
        Invoice.objects.get().delete()
        self.client.post(self.url("convert"))
        self.assertEqual(Invoice.objects.count(), 1)

    def test_pdf(self):
        response = self.client.get(self.url("pdf"))
        self.assertTrue(response.content.startswith(b"%PDF"))

    @override_settings(EMAIL_ENABLED=True)
    def test_email_marks_draft_as_sent(self):
        initial = self.client.get(self.url("email")).context["form"].initial
        self.client.post(self.url("email"), initial)
        self.assertEqual(mail.outbox[0].attachments[0].filename, "QUO-0001.pdf")
        self.quote.refresh_from_db()
        self.assertEqual(self.quote.status, "sent")

    def test_other_users_get_404(self):
        self.client.force_login(User.objects.create_user("other"))
        for action in ("detail", "update", "delete", "pdf", "email"):
            with self.subTest(action):
                self.assertEqual(self.client.get(self.url(action)).status_code, 404)
        for action in ("update", "delete", "set_status", "convert", "email"):
            with self.subTest(f"POST {action}"):
                self.assertEqual(self.client.post(self.url(action)).status_code, 404)
