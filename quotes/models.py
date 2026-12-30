from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.db import models, transaction
from django.urls import reverse

from clients.models import Client
from config.currencies import CURRENCY_CHOICES, DEFAULT_CURRENCY
from invoices.models import DocumentTotalsMixin, Invoice, LineItem, LineTotalMixin
from invoices.numbering import generate_invoice_number


class Quote(DocumentTotalsMixin, models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SENT = "sent", "Sent"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="quotes",
    )
    client = models.ForeignKey(
        Client,
        on_delete=models.PROTECT,
        related_name="quotes",
    )
    # Set once the quote is converted. Deleting the invoice clears it again,
    # so the quote can be converted a second time.
    invoice = models.OneToOneField(
        Invoice,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        editable=False,
        related_name="quote",
    )
    number = models.CharField(max_length=20)
    currency = models.CharField(
        max_length=3,
        choices=CURRENCY_CHOICES,
        default=DEFAULT_CURRENCY,
    )
    issue_date = models.DateField()
    expiry_date = models.DateField()
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    tax_rate = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("0.00")
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-issue_date", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "number"],
                name="unique_quote_number_per_owner",
            )
        ]

    def __str__(self):
        return f"Quote {self.number}"

    def get_absolute_url(self):
        return reverse("quote_detail", args=[self.pk])

    @property
    def is_expired(self):
        return self.status == self.Status.SENT and self.expiry_date < date.today()

    @property
    def status_label(self):
        if self.is_expired:
            return "Expired"
        return self.get_status_display()

    @property
    def is_converted(self):
        return self.invoice_id is not None

    @property
    def can_convert(self):
        return not self.is_converted and self.status != self.Status.DECLINED

    @transaction.atomic
    def convert_to_invoice(self):
        """Create a draft invoice from this quote and mark the quote accepted."""
        # Lock and re-read the row so a double click can't create two invoices.
        quote = Quote.objects.select_for_update().get(pk=self.pk)
        if not quote.can_convert:
            raise ValueError("This quote can't be converted.")
        today = date.today()
        invoice = Invoice.objects.create(
            owner_id=quote.owner_id,
            client_id=quote.client_id,
            number=generate_invoice_number(quote.owner),
            currency=quote.currency,
            issue_date=today,
            due_date=today + timedelta(days=30),
            tax_rate=quote.tax_rate,
            notes=quote.notes,
        )
        LineItem.objects.bulk_create(
            LineItem(
                invoice=invoice,
                description=item.description,
                quantity=item.quantity,
                unit_price=item.unit_price,
            )
            for item in quote.items.order_by("pk")
        )
        quote.invoice = invoice
        quote.status = self.Status.ACCEPTED
        quote.save(update_fields=["invoice", "status"])
        return invoice


class QuoteLineItem(LineTotalMixin, models.Model):
    quote = models.ForeignKey(
        Quote,
        on_delete=models.CASCADE,
        related_name="items",
    )
    description = models.CharField(max_length=255)
    quantity = models.DecimalField(
        max_digits=8, decimal_places=2, default=Decimal("1.00")
    )
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return self.description
