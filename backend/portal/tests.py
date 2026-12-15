"""Tests for the Club Coordinator web portal.

Covers signup + approval gating, session-auth role access control, club-scoped
account creation (players/coaches/guardians) and tenant isolation. Firebase is
mocked wherever an app user (Coordinator / Coach
/ guardian) is provisioned, so the suite runs offline like the rest.
"""

import tempfile
from datetime import date
from unittest.mock import Mock, patch

from django.contrib.admin.sites import site
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.text import slugify
from firebase_admin import auth as firebase_auth

from academy.models import (
    AuditLog,
    Eligibility,
    PlayerPrivacyPin,
    PlayerProfile,
)
from accounts.admin import ClubAdmin, CustomUserAdmin
from accounts.models import Club, GuardianLink, Roles, User
from test_uploads import jpeg_bytes, pdf_bytes

_PASSWORD = 'Str0ng!passphrase9'

# The three patches every app-user (Firebase) provisioning needs.
_fb_patches = lambda fn: patch('accounts.services.ensure_initialized')(  # noqa: E731
    patch('accounts.services.firebase_auth.create_user')(
        patch('accounts.services.firebase_auth.get_user_by_email')(fn)
    )
)


_MEDIA_ROOT = tempfile.mkdtemp()


def _license_file():
    """A fresh in-memory PDF upload (SimpleUploadedFile is single-read)."""
    return SimpleUploadedFile('license.pdf', pdf_bytes(), content_type='application/pdf')


def _signup_data(**overrides):
    """Full valid club-registration POST payload; override individual fields."""
    data = {
        'club_name': 'Cebu United',
        'coordinator_name': 'Jane Doe',
        'head_coach_name': 'Coach Carter',
        'cvfa_membership': 'CVFA-12345',
        'email': 'jane@club.test',
        'password1': _PASSWORD,
        'password2': _PASSWORD,
        'coach_license': _license_file(),
    }
    data.update(overrides)
    return data


def make_coordinator(email='coord@club.test', club_name='Alpha FC', is_school_affiliated=True):
    """An approved Coordinator owning a fresh test club."""
    club = Club.objects.create(
        name=club_name,
        slug=slugify(club_name),
        is_school_affiliated=is_school_affiliated,
        school_name='Demo School' if is_school_affiliated else '',
    )
    user = User.objects.create_user(
        username=email,
        email=email,
        first_name='Coord',
        last_name='One',
        password=_PASSWORD,
        role=Roles.COORDINATOR,
        club=club,
        firebase_uid=f'uid-{email}',
    )
    return user, club


def make_player(club, email):
    user = User.objects.create(
        username=email,
        email=email,
        role=Roles.PLAYER,
        club=club,
        firebase_uid=f'uid-{email}',
    )
    profile = PlayerProfile.objects.create(
        user=user,
        date_of_birth=date(2011, 1, 1),
        eligibility=Eligibility.PENDING,
    )
    return user, profile


@override_settings(MEDIA_ROOT=_MEDIA_ROOT)
class CoordinatorSignupTests(TestCase):
    def setUp(self):
        get_user = patch('accounts.services.firebase_auth.get_user_by_email').start()
        create_user = patch('accounts.services.firebase_auth.create_user').start()
        patch('accounts.services.ensure_initialized').start()
        self.addCleanup(patch.stopall)
        get_user.side_effect = firebase_auth.UserNotFoundError('not found')
        create_user.side_effect = lambda **kwargs: Mock(uid=f'uid-{kwargs["email"]}')

    def test_signup_creates_club_and_pending_coordinator(self):
        resp = self.client.post(
            reverse('portal:signup'),
            _signup_data(
                coordinator_name='Jane Doe',
                email='Jane@Club.Test',  # normalised
                club_name='Cebu United',
            ),
        )
        self.assertEqual(
            resp.status_code,
            302,
            resp.context and resp.context['form'].errors,
        )
        self.assertRedirects(resp, reverse('portal:signup-done'))

        club = Club.objects.get(name='Cebu United')
        user = User.objects.get(email='jane@club.test')
        self.assertEqual(user.role, Roles.COORDINATOR)
        self.assertEqual((user.first_name, user.last_name), ('Jane', 'Doe'))
        self.assertEqual(user.club, club)
        self.assertFalse(user.is_active)
        self.assertTrue(user.has_usable_password())
        self.assertEqual(user.firebase_uid, 'uid-jane@club.test')
        self.assertFalse(club.is_school_affiliated)
        self.assertEqual(club.head_coach_name, 'Coach Carter')
        self.assertEqual(club.cvfa_membership, 'CVFA-12345')
        self.assertTrue(club.coach_license.name.startswith('coach-licenses/'))

    def test_existing_firebase_identity_is_logged_without_personal_data(self):
        with patch(
            'accounts.services.firebase_auth.get_user_by_email',
            return_value=Mock(uid='existing-firebase-uid'),
        ):
            with self.assertLogs('portal.views', level='WARNING') as logs:
                response = self.client.post(
                    reverse('portal:signup'),
                    _signup_data(),
                )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'The application could not be submitted.')
        self.assertIn('reason=firebase_email_conflict', logs.output[0])
        self.assertNotIn('jane@club.test', logs.output[0])
        self.assertFalse(Club.objects.filter(name='Cebu United').exists())

    def test_school_affiliated_signup_sets_flag(self):
        resp = self.client.post(
            reverse('portal:signup'),
            _signup_data(
                email='sa@club.test',
                club_name='Academy FC',
                is_school_affiliated='on',
                school_name='Cebu High',
            ),
        )
        self.assertEqual(
            resp.status_code,
            302,
            resp.context and resp.context['form'].errors,
        )
        self.assertRedirects(resp, reverse('portal:signup-done'))
        club = Club.objects.get(name='Academy FC')
        self.assertTrue(club.is_school_affiliated)
        self.assertEqual(club.school_name, 'Cebu High')

    def test_affiliated_without_school_name_rejected(self):
        resp = self.client.post(
            reverse('portal:signup'),
            _signup_data(
                email='ns@club.test',
                club_name='NoName FC',
                is_school_affiliated='on',  # missing school_name
            ),
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Club.objects.filter(name='NoName FC').exists())

    def test_license_rejects_wrong_type(self):
        bad = SimpleUploadedFile('x.txt', b'nope', content_type='text/plain')
        resp = self.client.post(
            reverse('portal:signup'),
            _signup_data(
                email='bt@club.test',
                club_name='BadType FC',
                coach_license=bad,
            ),
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Club.objects.filter(name='BadType FC').exists())

    def test_license_rejects_oversize(self):
        # Validate at the form level so the size cap is asserted without
        # allocating a 50 MB payload — a POST round-trip would recompute size
        # from the real bytes and ignore an overridden .size.
        from accounts.validators import COACH_LICENSE_MAX_BYTES

        from .forms import CoordinatorSignupForm

        big = SimpleUploadedFile('big.pdf', b'%PDF-1.4', content_type='application/pdf')
        big.size = COACH_LICENSE_MAX_BYTES + 1  # pretend it's over the cap
        form = CoordinatorSignupForm(
            data={
                'club_name': 'Big FC',
                'coordinator_name': 'A B',
                'head_coach_name': 'HC',
                'cvfa_membership': 'X-1',
                'email': 'big@club.test',
                'password1': _PASSWORD,
                'password2': _PASSWORD,
            },
            files={'coach_license': big},
        )
        self.assertFalse(form.is_valid())
        self.assertIn('coach_license', form.errors)

    def test_duplicate_email_rejected(self):
        make_coordinator(email='dupe@club.test', club_name='First FC')
        resp = self.client.post(
            reverse('portal:signup'),
            _signup_data(
                email='dupe@club.test',
                club_name='Second FC',
            ),
        )
        self.assertEqual(resp.status_code, 200)  # re-rendered with an error
        self.assertEqual(User.objects.filter(email='dupe@club.test').count(), 1)
        self.assertFalse(Club.objects.filter(name='Second FC').exists())

    def test_password_mismatch_rejected(self):
        resp = self.client.post(
            reverse('portal:signup'),
            _signup_data(
                email='mm@club.test',
                club_name='MM FC',
                password2='different',
            ),
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(User.objects.filter(email='mm@club.test').exists())

    def test_pending_coordinator_cannot_login_until_approved(self):
        club = Club.objects.create(name='Pending FC', slug='pending-fc')
        User.objects.create_user(
            username='pending@club.test',
            first_name='P',
            last_name='Q',
            email='pending@club.test',
            role=Roles.COORDINATOR,
            club=club,
            password=_PASSWORD,
            firebase_uid='pending-uid',
            is_active=False,
        )
        # Inactive -> ModelBackend refuses the login (OWASP A01).
        self.assertFalse(self.client.login(username='pending@club.test', password=_PASSWORD))
        user = User.objects.get(email='pending@club.test')
        user.is_active = True
        user.save(update_fields=['is_active'])
        self.assertTrue(self.client.login(username='pending@club.test', password=_PASSWORD))


@override_settings(MEDIA_ROOT=_MEDIA_ROOT, RATELIMIT_ENABLE=True)
class SignupHardeningTests(TestCase):
    """Abuse resistance on the public signup (audit finding S3)."""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()  # isolate the per-IP counter from other tests

    def test_license_rejects_forged_signature(self):
        # Correct extension AND declared content-type, but the bytes are HTML —
        # exactly the polyglot the extension/content-type checks alone accept.
        forged = SimpleUploadedFile(
            'license.pdf',
            b'<html><script>alert(1)</script></html>',
            content_type='application/pdf',
        )
        resp = self.client.post(
            reverse('portal:signup'),
            _signup_data(
                email='forge@club.test',
                club_name='Forge FC',
                coach_license=forged,
            ),
        )
        self.assertEqual(resp.status_code, 200)  # re-rendered with an error
        self.assertFalse(Club.objects.filter(name='Forge FC').exists())

    def test_signup_is_rate_limited_per_ip(self):
        # The limiter runs before validation, so five requests are accepted
        # and the sixth is throttled even when their form data is invalid.
        for _ in range(5):
            self.assertEqual(self.client.post(reverse('portal:signup'), {}).status_code, 200)
        self.assertEqual(self.client.post(reverse('portal:signup'), {}).status_code, 429)

    @override_settings(TRUSTED_PROXY_COUNT=0)
    def test_forwarded_for_is_ignored_without_a_trusted_proxy(self):
        from .ratelimit import _client_ip

        request = self.client.request().wsgi_request
        request.META['REMOTE_ADDR'] = '192.0.2.10'
        request.META['HTTP_X_FORWARDED_FOR'] = '198.51.100.9'
        self.assertEqual(_client_ip(request), '192.0.2.10')

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_configured_proxy_uses_the_rightmost_untrusted_address(self):
        from .ratelimit import _client_ip

        request = self.client.request().wsgi_request
        request.META['REMOTE_ADDR'] = '192.0.2.10'
        request.META['HTTP_X_FORWARDED_FOR'] = '203.0.113.8, 198.51.100.9'
        self.assertEqual(_client_ip(request), '198.51.100.9')


class IndependentClubRosterTests(TestCase):
    def test_players_omit_academic_eligibility_controls(self):
        coordinator, club = make_coordinator(
            email='independent@club.test',
            club_name='Independent FC',
            is_school_affiliated=False,
        )
        make_player(club, 'player@independent.test')
        self.client.force_login(coordinator)

        response = self.client.get(reverse('portal:players'))

        self.assertNotContains(response, '>Eligibility<')
        self.assertNotContains(response, 'id="player-eligibility-filter"')
        self.assertNotContains(response, 'data-eligibility=')
        self.assertNotContains(response, 'Not Applicable')

    def test_mobile_sidebar_has_no_close_button(self):
        coordinator, _club = make_coordinator(
            email='sidebar@club.test',
            club_name='Sidebar FC',
            is_school_affiliated=False,
        )
        self.client.force_login(coordinator)

        response = self.client.get(reverse('portal:dashboard'))

        self.assertNotContains(response, 'data-mobile-menu-close')


class AccessControlTests(TestCase):
    def setUp(self):
        self.coord, self.club = make_coordinator()

    def test_anonymous_redirected_to_login(self):
        resp = self.client.get(reverse('portal:create-account'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/portal/login/', resp['Location'])

    def test_portal_pages_carry_csp_header(self):
        resp = self.client.get(reverse('portal:login'))
        csp = resp['Content-Security-Policy']
        self.assertIn("script-src 'self'", csp)
        self.assertNotIn('unsafe-eval', csp)
        self.assertNotIn('cdn.tailwindcss.com', csp)
        self.assertContains(resp, 'portal/tailwind.css')
        self.assertNotContains(resp, 'cdn.tailwindcss.com')


class CreateAccountTests(TestCase):
    def setUp(self):
        self.coord, self.club = make_coordinator()
        self.client.force_login(self.coord)

    def test_creation_page_has_role_tabs_and_unique_field_ids(self):
        response = self.client.get(reverse('portal:create-account'))
        self.assertContains(response, 'role="tablist"')
        self.assertContains(response, 'data-account-tab="player"')
        self.assertContains(response, 'data-account-tab="guardian"')
        self.assertContains(response, 'id="id_player_first_name"')
        self.assertContains(response, 'id="id_guardian_first_name"')

    def test_login_form_has_password_visibility_and_loading_hooks(self):
        self.client.logout()
        response = self.client.get(reverse('portal:login'))
        self.assertContains(response, 'data-password-toggle')
        self.assertContains(response, 'data-submit-once')
        self.assertContains(response, 'autocomplete="username"')

    @_fb_patches
    def test_create_player(self, mock_get, mock_create, _init):
        mock_get.side_effect = firebase_auth.UserNotFoundError('nf')
        mock_create.return_value = Mock(uid='unused-player-uid')
        guardian = User.objects.create(
            username='parent@club.test',
            email='parent@club.test',
            role=Roles.GUARDIAN,
            club=self.club,
            firebase_uid='guardian-uid',
        )
        resp = self.client.post(
            reverse('portal:create-account'),
            {
                'account_type': 'player',
                'first_name': 'Pat',
                'last_name': 'Kick',
                'date_of_birth': '2010-05-01',
                'middle_initial': 'X',
                'guardian': guardian.id,
            },
        )
        self.assertEqual(resp.status_code, 200)
        user = User.objects.get(first_name='Pat', role=Roles.PLAYER)
        self.assertEqual(user.role, Roles.PLAYER)
        self.assertEqual(user.club, self.club)
        self.assertTrue(GuardianLink.objects.filter(guardian=guardian, player=user).exists())
        self.assertTrue(PlayerProfile.objects.filter(user=user).exists())
        self.assertEqual(user.email, '')
        self.assertIsNone(user.firebase_uid)
        self.assertFalse(user.has_usable_password())
        mock_create.assert_not_called()

    @_fb_patches
    def test_create_player_requires_guardian_link(
        self,
        mock_get,
        mock_create,
        _init,
    ):
        mock_get.side_effect = firebase_auth.UserNotFoundError('nf')
        mock_create.return_value = Mock(uid='unused-player-uid')
        response = self.client.post(
            reverse('portal:create-account'),
            {
                'account_type': 'player',
                'first_name': 'No',
                'last_name': 'Parent',
                'date_of_birth': '2010-05-01',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'This field is required.')
        self.assertFalse(User.objects.filter(first_name='No', role=Roles.PLAYER).exists())
        mock_create.assert_not_called()

    def test_create_player_without_email_creates_guardian_managed_profile(self):
        guardian = User.objects.create(
            username='managed-parent@club.test',
            email='managed-parent@club.test',
            role=Roles.GUARDIAN,
            club=self.club,
            firebase_uid='managed-parent-uid',
        )
        response = self.client.post(
            reverse('portal:create-account'),
            {
                'account_type': 'player',
                'first_name': 'Managed',
                'last_name': 'Child',
                'date_of_birth': '2010-05-01',
                'middle_initial': '',
                'guardian': guardian.id,
            },
        )
        self.assertEqual(response.status_code, 200)
        player = User.objects.get(first_name='Managed', last_name='Child')
        self.assertEqual(player.email, '')
        self.assertIsNone(player.firebase_uid)
        self.assertTrue(player.username.startswith('managed-player-'))
        self.assertTrue(GuardianLink.objects.filter(guardian=guardian, player=player).exists())
        self.assertContains(response, 'guardian-managed profile')

    def test_player_email_payload_is_rejected(self):
        guardian = User.objects.create(
            username='same-email-parent@club.test',
            email='same-email-parent@club.test',
            role=Roles.GUARDIAN,
            club=self.club,
            firebase_uid='same-email-parent-uid',
        )
        response = self.client.post(
            reverse('portal:create-account'),
            {
                'account_type': 'player',
                'first_name': 'Same',
                'last_name': 'Email',
                'email': guardian.email,
                'date_of_birth': '2010-05-01',
                'middle_initial': '',
                'guardian': guardian.id,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Player profiles do not have a separate login email.')
        self.assertFalse(User.objects.filter(first_name='Same').exists())

    def test_coordinator_can_reset_player_privacy_pin(self):
        player, _ = make_player(self.club, 'pin-player@club.test')
        PlayerPrivacyPin.objects.create(
            player=player,
            pin_hash='argon2$placeholder',
            failed_attempts=3,
        )
        response = self.client.post(reverse('portal:player-pin-reset', args=[player.id]))
        self.assertRedirects(response, reverse('portal:players'))
        state = PlayerPrivacyPin.objects.get(player=player)
        self.assertEqual(state.pin_hash, '')
        self.assertEqual(state.failed_attempts, 0)
        self.assertTrue(
            AuditLog.objects.filter(
                action='player_pin.reset',
                actor=self.coord,
                target=player.email,
            ).exists()
        )

    @_fb_patches
    def test_create_coach(self, mock_get, mock_create, _init):
        mock_get.side_effect = firebase_auth.UserNotFoundError('nf')
        mock_create.return_value = Mock(uid='coach-uid')
        self.client.post(
            reverse('portal:create-account'),
            {
                'account_type': 'coach',
                'first_name': 'Coa',
                'last_name': 'Ch',
                'email': 'coach@club.test',
            },
        )
        user = User.objects.get(email='coach@club.test')
        self.assertEqual(user.role, Roles.COACH)
        self.assertEqual(user.club, self.club)
        self.assertEqual(user.firebase_uid, 'coach-uid')
        self.assertEqual(user.middle_initial, '')

    @_fb_patches
    def test_create_guardian_links_to_club_player(self, mock_get, mock_create, _init):
        mock_get.side_effect = firebase_auth.UserNotFoundError('nf')
        mock_create.return_value = Mock(uid='guardian-uid')
        player, _ = make_player(self.club, 'linkme@club.test')
        self.client.post(
            reverse('portal:create-account'),
            {
                'account_type': 'guardian',
                'first_name': 'Guar',
                'last_name': 'Dian',
                'email': 'guardian@club.test',
                'player': player.id,
            },
        )
        guardian = User.objects.get(email='guardian@club.test')
        self.assertEqual(guardian.role, Roles.GUARDIAN)
        self.assertEqual(guardian.middle_initial, '')
        self.assertTrue(GuardianLink.objects.filter(guardian=guardian, player=player).exists())

    @_fb_patches
    def test_email_field_is_lowercased(self, mock_get, mock_create, _init):
        mock_get.side_effect = firebase_auth.UserNotFoundError('nf')
        mock_create.return_value = Mock(uid='mixed-case-guardian-uid')
        self.client.post(
            reverse('portal:create-account'),
            {
                'account_type': 'guardian',
                'first_name': 'Up',
                'last_name': 'Per',
                'email': 'MixedCase@Club.Test',
            },
        )
        self.assertTrue(User.objects.filter(email='mixedcase@club.test').exists())


class ClubIsolationTests(TestCase):
    def test_players_page_shows_only_own_club(self):
        coord_a, club_a = make_coordinator(email='a@club.test', club_name='Club A')
        _coord_b, club_b = make_coordinator(email='b@club.test', club_name='Club B')
        make_player(club_a, 'in-a@club.test')
        inactive, _profile = make_player(club_a, 'inactive@club.test')
        inactive.is_active = False
        inactive.save(update_fields=['is_active'])
        make_player(club_b, 'in-b@club.test')

        self.client.force_login(coord_a)
        resp = self.client.get(reverse('portal:players'))
        self.assertContains(resp, 'in-a@club.test')
        self.assertNotContains(resp, 'inactive@club.test')
        self.assertNotContains(resp, 'in-b@club.test')


class DashboardUxTests(TestCase):
    def test_coordinator_dashboard_surfaces_membership_and_roster_tasks(self):
        coordinator, club = make_coordinator()
        player, profile = make_player(club, 'dashboard-player@club.test')
        User.objects.create(
            username='dashboard-coach@club.test',
            email='dashboard-coach@club.test',
            role=Roles.COACH,
            club=club,
            firebase_uid='dashboard-coach-uid',
        )
        User.objects.create(
            username='dashboard-guardian@club.test',
            email='dashboard-guardian@club.test',
            role=Roles.GUARDIAN,
            club=club,
            firebase_uid='dashboard-guardian-uid',
        )
        inactive_player, _ = make_player(club, 'inactive-player@club.test')
        inactive_player.is_active = False
        inactive_player.save(update_fields=['is_active'])
        User.objects.create(
            username='inactive-coach@club.test',
            role=Roles.COACH,
            club=club,
            is_active=False,
        )
        User.objects.create(
            username='inactive-guardian@club.test',
            role=Roles.GUARDIAN,
            club=club,
            is_active=False,
        )
        self.assertIsNone(profile.photo_path)
        self.client.force_login(coordinator)

        response = self.client.get(reverse('portal:dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context['dashboard_stats'],
            {
                'players': 1,
                'coaches': 1,
                'guardians': 1,
                'unlinked_players': 1,
                'missing_photos': 1,
            },
        )
        self.assertContains(response, 'Club overview')
        self.assertContains(response, 'Players without guardian')
        self.assertContains(response, 'Roster items needing attention')


class GuardianLinkManagementTests(TestCase):
    """Coordinators add/remove guardian↔player links after creation."""

    def setUp(self):
        self.coord, self.club = make_coordinator()
        self.guardian = User.objects.create(
            username='g@club.test',
            email='g@club.test',
            role=Roles.GUARDIAN,
            club=self.club,
            firebase_uid='uid-g',
        )
        self.player, _ = make_player(self.club, 'linkme@club.test')
        self.client.force_login(self.coord)

    def test_coordinator_links_and_unlinks(self):
        resp = self.client.post(
            reverse('portal:guardians'),
            {
                'guardian': self.guardian.pk,
                'players': [self.player.pk],
            },
        )
        self.assertRedirects(resp, reverse('portal:guardians'))
        link = GuardianLink.objects.get(guardian=self.guardian, player=self.player)

        resp = self.client.post(reverse('portal:guardian-unlink', args=[link.pk]))
        self.assertRedirects(resp, reverse('portal:guardians'))
        self.assertFalse(GuardianLink.objects.filter(pk=link.pk).exists())

    def test_cross_club_accounts_are_not_offered(self):
        other_club = Club.objects.create(name='X FC', slug='x-fc')
        outsider, _ = make_player(other_club, 'outsider@club.test')
        resp = self.client.post(
            reverse('portal:guardians'),
            {
                'guardian': self.guardian.pk,
                'players': [outsider.pk],
            },
        )
        # Not in the club-scoped choices -> form error, no link.
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(GuardianLink.objects.count(), 0)

    def test_coordinator_links_multiple_players_at_once(self):
        second_player, _ = make_player(self.club, 'second@club.test')

        resp = self.client.post(
            reverse('portal:guardians'),
            {
                'guardian': self.guardian.pk,
                'players': [self.player.pk, second_player.pk],
            },
        )

        self.assertRedirects(resp, reverse('portal:guardians'))
        self.assertEqual(
            set(
                GuardianLink.objects.filter(
                    guardian=self.guardian,
                ).values_list('player_id', flat=True)
            ),
            {self.player.pk, second_player.pk},
        )

    def test_already_linked_players_are_hidden_from_picker(self):
        other_guardian = User.objects.create(
            username='other-g@club.test',
            email='other-g@club.test',
            role=Roles.GUARDIAN,
            club=self.club,
            firebase_uid='uid-other-g',
        )
        GuardianLink.objects.create(
            guardian=other_guardian,
            player=self.player,
        )
        unlinked_player, _ = make_player(self.club, 'available@club.test')

        resp = self.client.get(reverse('portal:guardians'))

        choices = resp.context['link_form'].fields['players'].queryset
        self.assertNotIn(self.player, choices)
        self.assertIn(unlinked_player, choices)

        resp = self.client.post(
            reverse('portal:guardians'),
            {
                'guardian': self.guardian.pk,
                'players': [self.player.pk],
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(GuardianLink.objects.count(), 1)

    def test_cannot_unlink_another_clubs_link(self):
        other_club = Club.objects.create(name='Y FC', slug='y-fc')
        other_guardian = User.objects.create(
            username='og@club.test',
            email='og@club.test',
            role=Roles.GUARDIAN,
            club=other_club,
            firebase_uid='uid-og',
        )
        other_player, _ = make_player(other_club, 'op@club.test')
        link = GuardianLink.objects.create(guardian=other_guardian, player=other_player)
        resp = self.client.post(reverse('portal:guardian-unlink', args=[link.pk]))
        self.assertEqual(resp.status_code, 403)
        self.assertTrue(GuardianLink.objects.filter(pk=link.pk).exists())


class PlayerPhotoUploadTests(TestCase):
    def setUp(self):
        self.coord, self.club = make_coordinator()
        self.player, self.profile = make_player(self.club, 'photo@club.test')
        self.client.force_login(self.coord)

    def _photo(self, name='p.jpg', content_type='image/jpeg', size=100):
        content = jpeg_bytes()
        return SimpleUploadedFile(name, content, content_type=content_type)

    @patch('portal.views.upload_photo', return_value='player-photos/1.jpg')
    def test_coordinator_uploads_a_photo(self, mock_upload):
        resp = self.client.post(
            reverse('portal:player-photo', args=[self.player.pk]),
            {'photo': self._photo()},
        )
        self.assertRedirects(resp, reverse('portal:players'))
        mock_upload.assert_called_once()
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.photo_path, 'player-photos/1.jpg')

    @patch('portal.views.upload_photo')
    def test_non_image_is_rejected(self, mock_upload):
        resp = self.client.post(
            reverse('portal:player-photo', args=[self.player.pk]),
            {'photo': self._photo('x.pdf', content_type='application/pdf')},
        )
        self.assertRedirects(resp, reverse('portal:players'))
        mock_upload.assert_not_called()

    @patch('portal.views.upload_photo')
    def test_other_clubs_player_is_404(self, mock_upload):
        other_club = Club.objects.create(name='Z FC', slug='z-fc')
        outsider, _ = make_player(other_club, 'zp@club.test')
        resp = self.client.post(
            reverse('portal:player-photo', args=[outsider.pk]),
            {'photo': self._photo()},
        )
        self.assertEqual(resp.status_code, 404)
        mock_upload.assert_not_called()


class PasswordChangeTests(TestCase):
    """Portal users can rotate their own password."""

    def test_anonymous_is_redirected_to_login(self):
        resp = self.client.get(reverse('portal:password-change'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse('portal:login'), resp['Location'])


class ApprovalActionTests(TestCase):
    def test_action_activates_only_pending_coordinators(self):
        club = Club.objects.create(name='Approve FC', slug='approve-fc')
        user = User.objects.create_user(
            username='approve@club.test',
            first_name='P',
            last_name='Q',
            email='approve@club.test',
            club=club,
            password=_PASSWORD,
            role=Roles.COORDINATOR,
            firebase_uid='approve-uid',
            is_active=False,
        )
        self.assertFalse(user.is_active)

        admin = CustomUserAdmin(User, site)
        with (
            patch.object(CustomUserAdmin, 'message_user'),
            patch('accounts.admin.set_coordinator_firebase_disabled', return_value=True),
        ):
            admin.approve_coordinators(Mock(), User.objects.filter(pk=user.pk))

        user.refresh_from_db()
        self.assertTrue(user.is_active)

    def test_club_registration_actions_approve_and_disapprove(self):
        request = Mock(
            user=User.objects.create_superuser(
                username='club-action-admin',
                email='club-action-admin@footpath.test',
                password=_PASSWORD,
                role=Roles.ADMIN,
            )
        )
        club = Club.objects.create(name='Club Action FC', slug='club-action-fc')
        user = User.objects.create_user(
            username='club-action@club.test',
            first_name='C',
            last_name='A',
            email='club-action@club.test',
            club=club,
            password=_PASSWORD,
            role=Roles.COORDINATOR,
            firebase_uid='club-action-uid',
            is_active=False,
        )
        admin = ClubAdmin(Club, site)

        club.is_active = False
        club.save(update_fields=['is_active'])
        with (
            patch.object(ClubAdmin, 'message_user'),
            patch('accounts.admin.set_coordinator_firebase_disabled', return_value=True),
        ):
            admin.approve_registrations(request, Club.objects.filter(pk=club.pk))

        user.refresh_from_db()
        club.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertTrue(club.is_active)

        with (
            patch.object(ClubAdmin, 'message_user'),
            patch('accounts.admin.set_coordinator_firebase_disabled', return_value=True),
        ):
            admin.disapprove_registrations(request, Club.objects.filter(pk=club.pk))

        user.refresh_from_db()
        club.refresh_from_db()
        self.assertFalse(user.is_active)
        self.assertFalse(club.is_active)
