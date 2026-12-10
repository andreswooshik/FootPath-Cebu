from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from .models import Club, ClubRegistrationEmailRecipient, Roles

User = get_user_model()


class ClubRegistrationNotificationAdminTests(TestCase):
    def setUp(self):
        self.super_admin = User.objects.create_superuser(
            username='registration-notification-admin',
            email='registration-notification-admin@example.test',
            password='Admin!Galaxy2026',
            role=Roles.ADMIN,
        )

    def test_recipient_email_is_normalized_and_unique(self):
        recipient = ClubRegistrationEmailRecipient.objects.create(
            email='  Team.Member@Example.Test '
        )

        self.assertEqual(recipient.email, 'team.member@example.test')
        with self.assertRaises(IntegrityError), transaction.atomic():
            ClubRegistrationEmailRecipient.objects.create(
                email='TEAM.MEMBER@example.test'
            )

    def test_super_admin_can_manage_email_recipients(self):
        self.client.force_login(self.super_admin)

        response = self.client.get(
            reverse('admin:accounts_clubregistrationemailrecipient_changelist')
        )

        self.assertEqual(response.status_code, 200)

    def test_only_super_admin_sees_registration_notice(self):
        club = Club.objects.create(
            name='Pending Notice FC',
            slug='pending-notice-fc',
        )
        User.objects.create_user(
            username='pending-coordinator@example.test',
            email='pending-coordinator@example.test',
            role=Roles.COORDINATOR,
            club=club,
            is_active=False,
        )
        self.client.force_login(self.super_admin)

        response = self.client.get(reverse('admin:index'))

        self.assertContains(response, '1 club registration pending review')
        self.assertContains(
            response,
            reverse('admin:accounts_club_changelist')
            + '?registration_state=PENDING',
        )

    def test_other_staff_does_not_see_registration_notice_or_recipients(self):
        staff_user = User.objects.create_user(
            username='staff-coach',
            email='staff-coach@example.test',
            password='Coach!Galaxy2026',
            role=Roles.COACH,
            is_staff=True,
        )
        self.client.force_login(staff_user)

        dashboard = self.client.get(reverse('admin:index'))
        recipient_list = self.client.get(
            reverse('admin:accounts_clubregistrationemailrecipient_changelist')
        )

        self.assertNotContains(dashboard, 'club registration pending review')
        self.assertEqual(recipient_list.status_code, 403)
