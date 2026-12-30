from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import get_profile
from invoices.emails import email_enabled, send_document
from invoices.forms import EmailDocumentForm
from invoices.numbering import next_number
from invoices.pdf import build_document_pdf

from .forms import QuoteForm, QuoteItemEditFormSet, QuoteItemFormSet
from .models import Quote


def get_quote(request, pk):
    queryset = Quote.objects.select_related(
        "client", "owner", "invoice"
    ).prefetch_related("items")
    return get_object_or_404(queryset, pk=pk, owner=request.user)


def build_quote_pdf(quote):
    return build_document_pdf(quote, "Quote", "Valid until", quote.expiry_date)


def redirect_converted(request, quote):
    messages.error(
        request, "This quote has been converted to an invoice, so it can't be changed."
    )
    return redirect(quote)


@login_required
def quote_list(request):
    status = request.GET.get("status", "")
    quotes = (
        Quote.objects.filter(owner=request.user)
        .select_related("client")
        .prefetch_related("items")
    )
    if status == "expired":
        quotes = quotes.filter(status=Quote.Status.SENT, expiry_date__lt=date.today())
    elif status in Quote.Status.values:
        quotes = quotes.filter(status=status)
    return render(
        request,
        "quotes/quote_list.html",
        {"quotes": quotes, "current_status": status},
    )


@login_required
def quote_detail(request, pk):
    return render(
        request,
        "quotes/quote_detail.html",
        {"quote": get_quote(request, pk), "email_enabled": email_enabled()},
    )


@login_required
def quote_create(request):
    if request.method == "POST":
        form = QuoteForm(request.POST, user=request.user)
        formset = QuoteItemFormSet(request.POST)
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                quote = form.save(commit=False)
                quote.owner = request.user
                quote.number = next_number(
                    Quote.objects.filter(owner=request.user), "QUO"
                )
                quote.save()
                formset.instance = quote
                formset.save()
            return redirect(quote)
    else:
        today = date.today()
        form = QuoteForm(
            user=request.user,
            initial={
                "issue_date": today,
                "expiry_date": today + timedelta(days=30),
                "currency": get_profile(request.user).default_currency,
            },
        )
        formset = QuoteItemFormSet()
    return render(
        request,
        "quotes/quote_form.html",
        {"form": form, "formset": formset, "title": "New quote"},
    )


@login_required
def quote_update(request, pk):
    quote = get_quote(request, pk)
    if quote.is_converted:
        return redirect_converted(request, quote)
    if request.method == "POST":
        form = QuoteForm(request.POST, instance=quote, user=request.user)
        formset = QuoteItemEditFormSet(request.POST, instance=quote)
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                form.save()
                formset.save()
            return redirect(quote)
    else:
        form = QuoteForm(instance=quote, user=request.user)
        formset = QuoteItemEditFormSet(instance=quote)
    return render(
        request,
        "quotes/quote_form.html",
        {"form": form, "formset": formset, "title": f"Edit quote {quote.number}"},
    )


@login_required
def quote_delete(request, pk):
    quote = get_quote(request, pk)
    if request.method == "POST":
        quote.delete()
        return redirect("quote_list")
    return render(request, "quotes/quote_confirm_delete.html", {"quote": quote})


@login_required
@require_POST
def quote_set_status(request, pk):
    quote = get_quote(request, pk)
    if quote.is_converted:
        return redirect_converted(request, quote)
    new_status = request.POST.get("status")
    if new_status in Quote.Status.values:
        quote.status = new_status
        quote.save(update_fields=["status"])
    return redirect(quote)


@login_required
@require_POST
def quote_convert(request, pk):
    quote = get_quote(request, pk)
    try:
        invoice = quote.convert_to_invoice()
    except ValueError as error:
        messages.error(request, str(error))
        return redirect(quote)
    messages.success(
        request, f"Created draft invoice {invoice.number} from {quote.number}."
    )
    return redirect(invoice)


@login_required
def quote_pdf(request, pk):
    quote = get_quote(request, pk)
    response = HttpResponse(build_quote_pdf(quote), content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="{quote.number}.pdf"'
    return response


@login_required
def quote_email(request, pk):
    quote = get_quote(request, pk)
    if not email_enabled():
        messages.error(request, "Email isn't set up on this server.")
        return redirect(quote)

    if request.method == "POST":
        form = EmailDocumentForm(request.POST)
        if form.is_valid():
            # Same order as invoice_email: the PDF must not say "Draft".
            if quote.status == Quote.Status.DRAFT:
                quote.status = Quote.Status.SENT
            if send_document(quote, build_quote_pdf(quote), form.cleaned_data):
                quote.save(update_fields=["status"])
                messages.success(
                    request, f"{quote.number} emailed to {form.cleaned_data['to']}."
                )
                return redirect(quote)
            messages.error(request, "The email couldn't be sent. Please try again.")
    else:
        sender = request.user.get_full_name() or request.user.username
        form = EmailDocumentForm(
            initial={
                "to": quote.client.email,
                "subject": f"Quote {quote.number} from {sender}",
                "message": (
                    f"Hello {quote.client.name},\n\n"
                    f"Please find attached quote {quote.number} for "
                    f"{quote.currency} {quote.total:,.2f}, "
                    f"valid until {quote.expiry_date:%d %b %Y}.\n\n"
                    f"Thank you,\n{sender}"
                ),
            }
        )
    return render(
        request,
        "documents/email_form.html",
        {
            "form": form,
            "title": f"Email quote {quote.number}",
            "cancel_url": quote.get_absolute_url(),
        },
    )
