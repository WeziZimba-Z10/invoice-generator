from .models import Invoice


def next_number(queryset, prefix):
    """Next free number, e.g. INV-0003, within the given (per-owner) queryset."""
    count = queryset.count() + 1
    while queryset.filter(number=f"{prefix}-{count:04d}").exists():
        count += 1
    return f"{prefix}-{count:04d}"


def generate_invoice_number(owner):
    return next_number(Invoice.objects.filter(owner=owner), "INV")
