from django import forms
from django.forms import inlineformset_factory

from clients.models import Client

from .models import Invoice, LineItem


class InvoiceForm(forms.ModelForm):
    class Meta:
        model = Invoice
        fields = [
            "client",
            "currency",
            "issue_date",
            "due_date",
            "status",
            "tax_rate",
            "notes",
        ]
        widgets = {
            "issue_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "due_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            self.fields["client"].queryset = Client.objects.filter(owner=user)

    def clean(self):
        cleaned_data = super().clean()
        issue_date = cleaned_data.get("issue_date")
        due_date = cleaned_data.get("due_date")
        if issue_date and due_date and due_date < issue_date:
            self.add_error("due_date", "The due date can't be before the issue date.")
        return cleaned_data


LineItemFormSet = inlineformset_factory(
    Invoice,
    LineItem,
    fields=["description", "quantity", "unit_price"],
    extra=2,
    min_num=1,
    validate_min=True,
    can_delete=False,
)

LineItemEditFormSet = inlineformset_factory(
    Invoice,
    LineItem,
    fields=["description", "quantity", "unit_price"],
    extra=1,
    min_num=1,
    validate_min=True,
    can_delete=True,
)

class EmailDocumentForm(forms.Form):
    to = forms.EmailField()
    subject = forms.CharField(max_length=200)
    message = forms.CharField(widget=forms.Textarea(attrs={"rows": 8}))

    def clean_subject(self):
        # Collapse whitespace: line breaks aren't allowed in email headers.
        return " ".join(self.cleaned_data["subject"].split())
