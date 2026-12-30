from django import forms

from .models import Profile


class ProfileForm(forms.ModelForm):
    """Edits the profile plus the name and email stored on the user.

    The name and email appear in the "From" section of PDFs, and the email is
    the reply-to address when an invoice or quote is emailed to a client.
    """

    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)
    email = forms.EmailField(
        required=False,
        help_text="Shown on your PDFs. Clients' replies to your emails go here.",
    )

    field_order = ["first_name", "last_name", "email", "default_currency"]

    class Meta:
        model = Profile
        fields = ["default_currency"]
        labels = {"default_currency": "Default currency for new invoices and quotes"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("first_name", "last_name", "email"):
            self.fields[name].initial = getattr(self.instance.user, name)

    def save(self, commit=True):
        profile = super().save(commit=commit)
        user = profile.user
        for name in ("first_name", "last_name", "email"):
            setattr(user, name, self.cleaned_data[name])
        if commit:
            user.save(update_fields=["first_name", "last_name", "email"])
        return profile
