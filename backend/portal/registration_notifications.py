import logging
import smtplib

from django.conf import settings
from django.core.exceptions import DisallowedHost
from django.core.mail import send_mail
from django.db import DatabaseError
from django.urls import reverse

from accounts.models import ClubRegistrationEmailRecipient

logger = logging.getLogger(__name__)


def email_club_registration_recipients(club, request):
    """Email configured recipients after a club application has been saved."""
    try:
        recipients = list(
            ClubRegistrationEmailRecipient.objects.filter(is_active=True).values_list(
                'email', flat=True
            )
        )
    except DatabaseError:
        logger.exception(
            'Could not load Super Admin email recipients (club_id=%s).',
            club.pk,
        )
        return False
    if not recipients:
        logger.warning(
            'Club registration email skipped; no active recipients are configured '
            '(club_id=%s).',
            club.pk,
        )
        return False

    try:
        review_path = f'{reverse("admin:accounts_club_changelist")}?registration_state=PENDING'
        review_url = request.build_absolute_uri(review_path)
        message = (
            'A new club registration is waiting for review.\n\n'
            f'Club: {club.name}\n\n'
            f'Review pending applications: {review_url}\n'
        )
        sent = send_mail(
            subject='New club registration awaiting review',
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=recipients,
            fail_silently=False,
        )
    except (DisallowedHost, OSError, smtplib.SMTPException, TimeoutError, ValueError):
        logger.exception(
            'Could not email Super Admins about club registration (club_id=%s).',
            club.pk,
        )
        return False

    if sent != 1:
        logger.error(
            'Email backend did not confirm club registration notification '
            '(club_id=%s, sent=%s).',
            club.pk,
            sent,
        )
        return False
    return True
