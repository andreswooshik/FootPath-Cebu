"""Input types shared by the academy API before ORM lookups and serializer dispatch."""

from collections.abc import Mapping

from django.utils.dateparse import parse_date
from rest_framework.exceptions import ValidationError


def object_data(request):
    data = request.data
    if not isinstance(data, Mapping):
        raise ValidationError('Expected an object containing named fields.')
    return data


def record_id(value, field):
    """Accept JSON integers and decimal IDs from multipart forms or query strings."""
    text = str(value)
    if (
        not 1 <= len(text) <= 19
        or not text.isascii()
        or not text.isdecimal()
        or not 1 <= int(text) <= 2**63 - 1
    ):
        raise ValidationError({field: 'Use a positive record ID.'})
    return int(text)


def filter_date(value, field):
    # parse_date returns None for bad syntax but raises for impossible dates.
    try:
        day = parse_date(value)
    except ValueError:
        day = None
    if day is None:
        raise ValidationError({field: 'Use a valid date in YYYY-MM-DD format.'})
    return day
