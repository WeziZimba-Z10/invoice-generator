from django import forms
from django.forms import inlineformset_factory

from clients.models import Client

from .models import Quote, QuoteLineItem


class QuoteForm(forms.ModelForm):
    class Meta:
        model = Quote
        fields = [
            "client",
            "currency",
            "issue_date",
            "expiry_date",
            "status",
            "tax_rate",
            "notes",
        ]
        widgets = {
            "issue_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "expiry_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["client"].queryset = Client.objects.filter(owner=user)

    def clean(self):
        cleaned_data = super().clean()
        issue_date = cleaned_data.get("issue_date")
        expiry_date = cleaned_data.get("expiry_date")
        if issue_date and expiry_date and expiry_date < issue_date:
            self.add_error(
                "expiry_date", "The expiry date can't be before the issue date."
            )
        return cleaned_data


QuoteItemFormSet = inlineformset_factory(
    Quote,
    QuoteLineItem,
    fields=["description", "quantity", "unit_price"],
    extra=2,
    min_num=1,
    validate_min=True,
    can_delete=False,
)

QuoteItemEditFormSet = inlineformset_factory(
    Quote,
    QuoteLineItem,
    fields=["description", "quantity", "unit_price"],
    extra=1,
    min_num=1,
    validate_min=True,
    can_delete=True,
)
