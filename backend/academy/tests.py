"""Academy API tests — RBAC, object-level authorization (BOLA), the JSON wire
contract the Flutter client parses, and the push-notification fan-out.

Firebase is never contacted: FirebaseAuthentication is bypassed with
force_authenticate, and the FCM SDK is mocked. Mirrors accounts/tests.py.
"""

from datetime import date, timedelta
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import Club, GuardianLink, Roles, User
from config.application_errors import ForbiddenOperation as PermissionDenied
from test_uploads import jpeg_bytes

from .dispute_service import append_dispute_response
from .models import (
    AgeTier,
    AgeTierSetting,
    Attendance,
    AttendanceStatus,
    AttendanceSubmission,
    AuditLog,
    ConfirmationStatus,
    DeviceToken,
    Dispute,
    DisputeCategory,
    DisputeResponse,
    DisputeStatus,
    Eligibility,
    EligibilityHistory,
    InjuryRecord,
    InjuryStatus,
    PlayerEligibility,
    PlayerPrivacyPin,
    PlayerProfile,
    SessionConfirmation,
    SessionFocus,
    TrainingSession,
    TrainingSessionStatus,
)
from .notifications import _recipients_for_session
from .player_unlock import issue_player_unlock
from .serializer_workflows import AttendanceBatchSerializer


def default_test_club():
    club, _ = Club.objects.get_or_create(
        name='Academy API Test Club',
        defaults={
            'slug': 'academy-api-test-club',
            'is_school_affiliated': True,
            'school_name': 'Academy API Test School',
        },
    )
    return club


def make_user(role, email=None):
    email = email or f'{role.lower()}@footpathcebu.test'
    return User.objects.create(
        username=email,
        email=email,
        role=role,
        firebase_uid=f'uid-{email}',
        # Super Admin intentionally remains cross-club; every ordinary test
        # account follows the production tenant invariant.
        club=None if role == Roles.ADMIN else default_test_club(),
    )


def make_player(email, tier=AgeTier.DEVELOPMENT, **kwargs):
    user = make_user(Roles.PLAYER, email=email)
    PlayerProfile.objects.create(
        user=user,
        age=kwargs.get('age', 15),
        class_year='Class of 2027',
        age_tier=tier,
        position=kwargs.get('position', 'CM'),
        pace=80,
        shooting=80,
        passing=80,
        dribbling=80,
        defending=80,
        physical=80,
        eligibility=Eligibility.ELIGIBLE,
    )
    return user


class SquadEndpointTests(APITestCase):
    def setUp(self):
        self.coach = make_user(Roles.COACH)
        self.player = make_player('p1@footpathcebu.test')

    def test_coach_can_list_squad(self):
        self.client.force_authenticate(self.coach)
        resp = self.client.get(reverse('players-list'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.data), 1)

    def test_coordinator_can_list_own_club_roster(self):
        self.client.force_authenticate(make_user(Roles.COORDINATOR))
        response = self.client.get(reverse('players-list'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

    def test_non_coach_roles_are_denied(self):
        for role in (Roles.PLAYER, Roles.GUARDIAN):
            self.client.force_authenticate(make_user(role, f'{role}@x.test'))
            self.assertEqual(
                self.client.get(reverse('players-list')).status_code,
                403,
                msg=f'{role} should not see the squad',
            )

    def test_player_json_matches_flutter_contract(self):
        """PlayerSerializer must emit exactly the keys Player.fromJson reads."""
        self.client.force_authenticate(self.coach)
        row = self.client.get(reverse('players-list')).data[0]
        self.assertEqual(
            set(row.keys()),
            {
                'id',
                'name',
                'age',
                'classYear',
                'ageTier',
                'position',
                'ratings',
                'eligibility',
                'academicEligibilityApplicable',
                'photoUrl',
                'coachNotes',
                'developmentAssessment',
                'currentPlayerStats',
                'latestPlayerStats',
            },
        )
        self.assertEqual(
            set(row['ratings'].keys()),
            {
                'pace',
                'shooting',
                'passing',
                'dribbling',
                'defending',
                'physical',
                'diving',
                'handling',
                'kicking',
                'reflexes',
                'speed',
                'positioning',
            },
        )
        # id is a string (client does json['id'].toString(), and attendance
        # keys off the same value as a hard String).
        self.assertIsInstance(row['id'], str)
        self.assertEqual(row['ageTier'], 'DEVELOPMENT')  # uppercase wire value
        self.assertIsNone(row['developmentAssessment'])
        self.assertIsNone(row['currentPlayerStats'])
        self.assertIsNone(row['latestPlayerStats'])


class MyProfileTests(APITestCase):
    def test_player_reads_own_profile_only(self):
        player = make_player('me@footpathcebu.test')
        self.client.force_authenticate(player)
        resp = self.client.get(reverse('players-me'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['id'], str(player.id))

    def test_non_player_denied(self):
        self.client.force_authenticate(make_user(Roles.COACH))
        self.assertEqual(self.client.get(reverse('players-me')).status_code, 403)


class LinkedPlayersTests(APITestCase):
    def test_guardian_sees_only_linked_children(self):
        guardian = make_user(Roles.GUARDIAN)
        mine = make_player('mine@footpathcebu.test')
        make_player('other@footpathcebu.test')  # not linked
        GuardianLink.objects.create(guardian=guardian, player=mine)

        self.client.force_authenticate(guardian)
        resp = self.client.get(reverse('players-linked'))
        self.assertEqual(resp.status_code, 200)
        ids = {r['id'] for r in resp.data}
        self.assertEqual(ids, {str(mine.id)})


class PlayerDetailPrivacyTests(APITestCase):
    def setUp(self):
        self.guardian = make_user(Roles.GUARDIAN)
        self.child = make_player('detail-child@footpathcebu.test')
        GuardianLink.objects.create(guardian=self.guardian, player=self.child)

    def test_linked_guardian_can_read_child_before_a_pin_is_created(self):
        self.client.force_authenticate(self.guardian)
        response = self.client.get(reverse('player-detail', args=[self.child.id]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['id'], str(self.child.id))

    def test_linked_guardian_still_needs_unlock_after_pin_is_created(self):
        PlayerPrivacyPin.objects.create(
            player=self.child,
            pin_hash='configured-pin',
        )
        self.client.force_authenticate(self.guardian)
        url = reverse('player-detail', args=[self.child.id])
        self.assertEqual(self.client.get(url).status_code, 403)
        response = self.client.get(
            url,
            HTTP_X_PLAYER_UNLOCK=issue_player_unlock(self.guardian.id, self.child.id),
        )
        self.assertEqual(response.status_code, 200)


class AttendanceAuthorizationTests(APITestCase):
    """F3 — object-level authz: a guardian may only read a linked player."""

    def setUp(self):
        self.guardian = make_user(Roles.GUARDIAN)
        self.my_child = make_player('child@footpathcebu.test')
        self.other_child = make_player('other@footpathcebu.test')
        GuardianLink.objects.create(guardian=self.guardian, player=self.my_child)
        Attendance.objects.create(player=self.my_child, status=AttendanceStatus.PRESENT)
        Attendance.objects.create(player=self.other_child, status=AttendanceStatus.PRESENT)

    def _url(self, player_id):
        return f'{reverse("attendance-list")}?player={player_id}'

    def test_guardian_can_read_linked_child(self):
        self.client.force_authenticate(self.guardian)
        resp = self.client.get(
            self._url(self.my_child.id),
            HTTP_X_PLAYER_UNLOCK=issue_player_unlock(self.guardian.id, self.my_child.id),
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.data), 1)
        self.assertEqual(resp.data[0]['playerId'], str(self.my_child.id))

    def test_guardian_cannot_read_unlinked_child(self):
        self.client.force_authenticate(self.guardian)
        resp = self.client.get(self._url(self.other_child.id))
        self.assertEqual(resp.status_code, 403)

    def test_player_cannot_read_another_player(self):
        self.client.force_authenticate(self.other_child)
        resp = self.client.get(self._url(self.my_child.id))
        self.assertEqual(resp.status_code, 403)

    def test_coach_can_read_any_player(self):
        self.client.force_authenticate(make_user(Roles.COACH))
        resp = self.client.get(self._url(self.my_child.id))
        self.assertEqual(resp.status_code, 200)

    def test_coordinator_can_read_player_in_their_club(self):
        self.client.force_authenticate(make_user(Roles.COORDINATOR))
        resp = self.client.get(self._url(self.my_child.id))
        self.assertEqual(resp.status_code, 200)

    def test_attendance_json_matches_flutter_contract(self):
        self.client.force_authenticate(make_user(Roles.COACH))
        row = self.client.get(self._url(self.my_child.id)).data[0]
        self.assertEqual(
            set(row.keys()),
            {
                'playerId',
                'sessionId',
                'status',
                'effort',
                'note',
                'performanceScore',
                'updatedAt',
                'sessionName',
                'sessionFocus',
                'sessionDate',
                'coachUid',
            },
        )


class SessionAttendanceTests(APITestCase):
    """The roll-call endpoint: GET club staff/admin, POST coach-only with
    replace-this-session upsert semantics."""

    def setUp(self):
        self.coach = make_user(Roles.COACH)
        self.p1 = make_player('p1@footpathcebu.test')
        self.p2 = make_player('p2@footpathcebu.test')
        self.session = TrainingSession.objects.create(
            title='Evening Training',
            date=date.today(),
            age_tiers=[AgeTier.DEVELOPMENT],
            focus=SessionFocus.TECHNICAL,
            club=self.coach.club,
        )

    def _url(self):
        return reverse('attendance-session', args=[self.session.id])

    def _payload(self):
        return {
            'records': [
                {
                    'playerId': str(self.p1.id),
                    'status': 'PRESENT',
                    'effort': 85,
                    'note': 'Sharp in the final third.',
                },
                {'playerId': str(self.p2.id), 'status': 'ABSENT'},
            ]
        }

    def test_coach_post_then_get_round_trip(self):
        self.client.force_authenticate(self.coach)
        resp = self.client.post(self._url(), self._payload(), format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.data), 2)

        resp = self.client.get(self._url())
        self.assertEqual(resp.status_code, 200)
        by_player = {r['playerId']: r for r in resp.data}
        p1_row = by_player[str(self.p1.id)]
        self.assertEqual(p1_row['status'], 'PRESENT')
        self.assertEqual(p1_row['effort'], 85)
        self.assertEqual(p1_row['note'], 'Sharp in the final third.')
        self.assertEqual(p1_row['sessionId'], str(self.session.id))
        self.assertEqual(p1_row['coachUid'], self.coach.firebase_uid)
        p2_row = by_player[str(self.p2.id)]
        self.assertEqual(p2_row['status'], 'ABSENT')
        self.assertIsNone(p2_row['effort'])
        self.assertIsNone(p2_row['note'])

    def test_coordinator_can_read_but_cannot_replace_attendance(self):
        self.client.force_authenticate(self.coach)
        self.client.post(self._url(), self._payload(), format='json')
        coordinator = make_user(Roles.COORDINATOR)
        self.client.force_authenticate(coordinator)

        self.assertEqual(self.client.get(self._url()).status_code, 200)
        self.assertEqual(
            self.client.post(self._url(), self._payload(), format='json').status_code,
            403,
        )

    def test_resubmit_replaces_not_duplicates(self):
        self.client.force_authenticate(self.coach)
        self.client.post(self._url(), self._payload(), format='json')

        # Resubmit with p1 corrected and p2 dropped entirely.
        resp = self.client.post(
            self._url(),
            {
                'records': [
                    {'playerId': str(self.p1.id), 'status': 'EXCUSED'},
                ]
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 200)

        records = Attendance.objects.filter(session=self.session)
        self.assertEqual(records.count(), 1)
        self.assertEqual(records.get().player_id, self.p1.id)
        self.assertEqual(records.get().status, AttendanceStatus.EXCUSED)

    def test_idempotency_key_replays_the_committed_response_once(self):
        self.client.force_authenticate(self.coach)
        headers = {
            'HTTP_IDEMPOTENCY_KEY': 'attendance-request-0001',
            'HTTP_IF_MATCH': '"0"',
        }
        first = self.client.post(self._url(), self._payload(), format='json', **headers)
        second = self.client.post(self._url(), self._payload(), format='json', **headers)

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.data, second.data)
        self.assertEqual(first['X-Attendance-Revision'], '1')
        self.assertEqual(second['X-Attendance-Revision'], '1')
        self.assertEqual(AttendanceSubmission.objects.count(), 1)
        self.assertEqual(
            AuditLog.objects.filter(action='attendance.replaced').count(),
            1,
        )

    def test_stale_revision_is_rejected_without_changing_attendance(self):
        self.client.force_authenticate(self.coach)
        first = self.client.post(
            self._url(),
            self._payload(),
            format='json',
            HTTP_IDEMPOTENCY_KEY='attendance-request-0002',
            HTTP_IF_MATCH='0',
        )
        stale = self.client.post(
            self._url(),
            {'records': [{'playerId': str(self.p1.id), 'status': 'EXCUSED'}]},
            format='json',
            HTTP_IDEMPOTENCY_KEY='attendance-request-0003',
            HTTP_IF_MATCH='0',
        )

        self.assertEqual(first.status_code, 200)
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(stale.data['code'], 'ATTENDANCE_REVISION_CONFLICT')
        self.assertEqual(str(stale.data['currentRevision']), '1')
        self.assertEqual(Attendance.objects.get(player=self.p1).status, 'PRESENT')
        self.assertEqual(AttendanceSubmission.objects.count(), 1)

    def test_idempotency_key_cannot_be_reused_for_different_marks(self):
        self.client.force_authenticate(self.coach)
        headers = {
            'HTTP_IDEMPOTENCY_KEY': 'attendance-request-0004',
            'HTTP_IF_MATCH': '0',
        }
        self.client.post(self._url(), self._payload(), format='json', **headers)
        reused = self.client.post(
            self._url(),
            {'records': [{'playerId': str(self.p1.id), 'status': 'EXCUSED'}]},
            format='json',
            **headers,
        )

        self.assertEqual(reused.status_code, 409)
        self.assertEqual(reused.data['code'], 'ATTENDANCE_REQUEST_KEY_REUSED')

    def test_get_exposes_the_current_attendance_revision(self):
        self.client.force_authenticate(self.coach)
        response = self.client.get(self._url())
        self.assertEqual(response['ETag'], '"0"')
        self.assertEqual(response['X-Attendance-Revision'], '0')

    def test_non_coach_post_denied(self):
        for role in (Roles.PLAYER, Roles.GUARDIAN, Roles.ADMIN):
            self.client.force_authenticate(make_user(role, f'{role}@x.test'))
            resp = self.client.post(self._url(), self._payload(), format='json')
            self.assertEqual(
                resp.status_code,
                403,
                msg=f'{role} should not record attendance',
            )

    def test_admin_can_get_but_others_cannot(self):
        self.client.force_authenticate(make_user(Roles.ADMIN))
        self.assertEqual(self.client.get(self._url()).status_code, 200)
        for role in (Roles.PLAYER, Roles.GUARDIAN):
            self.client.force_authenticate(make_user(role, f'{role}@g.test'))
            self.assertEqual(self.client.get(self._url()).status_code, 403)

    def test_session_attendance_json_matches_flutter_contract(self):
        self.client.force_authenticate(self.coach)
        self.client.post(self._url(), self._payload(), format='json')
        row = self.client.get(self._url()).data[0]
        self.assertEqual(
            set(row.keys()),
            {
                'playerId',
                'sessionId',
                'status',
                'effort',
                'note',
                'performanceScore',
                'updatedAt',
                'sessionName',
                'sessionFocus',
                'sessionDate',
                'coachUid',
            },
        )

    def test_invalid_status_rejected(self):
        self.client.force_authenticate(self.coach)
        resp = self.client.post(
            self._url(),
            {
                'records': [
                    {'playerId': str(self.p1.id), 'status': 'LATE'},
                ]
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 400)

    def test_batch_payload_validation_performs_no_player_queries(self):
        serializer = AttendanceBatchSerializer(data=self._payload())

        with self.assertNumQueries(0):
            self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_out_of_range_effort_rejected(self):
        self.client.force_authenticate(self.coach)
        resp = self.client.post(
            self._url(),
            {
                'records': [
                    {'playerId': str(self.p1.id), 'status': 'PRESENT', 'effort': 101},
                ]
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 400)

    def test_unknown_player_rejected(self):
        self.client.force_authenticate(self.coach)
        resp = self.client.post(
            self._url(),
            {
                'records': [
                    {'playerId': '999999', 'status': 'PRESENT'},
                ]
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 400)

    def test_unknown_session_404(self):
        self.client.force_authenticate(self.coach)
        url = reverse('attendance-session', args=[999999])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, self._payload(), format='json').status_code, 404)

    def _post_to_session_dated(self, when):
        session = TrainingSession.objects.create(
            title=f'session {when}',
            date=when,
            age_tiers=[AgeTier.DEVELOPMENT],
            focus=SessionFocus.TECHNICAL,
            club=self.coach.club,
        )
        url = reverse('attendance-session', args=[session.id])
        return self.client.post(url, self._payload(), format='json')

    def test_attendance_window_is_session_day_through_two_days_after(self):
        # Open: the session day and up to two days after.
        self.client.force_authenticate(self.coach)
        for offset in (0, 1, 2):
            when = date.today() - timedelta(days=offset)
            self.assertEqual(
                self._post_to_session_dated(when).status_code,
                200,
                msg=f'{offset} day(s) after should be open',
            )

    def test_attendance_closed_before_session_and_after_two_days(self):
        self.client.force_authenticate(self.coach)
        self.assertEqual(
            self._post_to_session_dated(date.today() + timedelta(days=1)).status_code,
            400,
        )
        response = self._post_to_session_dated(date.today() - timedelta(days=3))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'ATTENDANCE_LOCKED_48H')


class AssessmentTests(APITestCase):
    def setUp(self):
        self.coach = make_user(Roles.COACH)
        self.player = make_player('p@footpathcebu.test')

    def test_coach_updates_ratings(self):
        self.client.force_authenticate(self.coach)
        url = reverse('player-assessment', args=[self.player.id])
        resp = self.client.put(
            url,
            {
                'ratings': {
                    'pace': 90,
                    'shooting': 91,
                    'passing': 92,
                    'dribbling': 93,
                    'defending': 94,
                    'physical': 95,
                }
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['ratings']['pace'], 90)
        self.player.player_profile.refresh_from_db()
        self.assertEqual(self.player.player_profile.shooting, 91)

    def test_empty_assessment_and_position_updates_are_rejected(self):
        self.client.force_authenticate(self.coach)

        assessment = self.client.put(
            reverse('player-assessment', args=[self.player.id]),
            {},
            format='json',
        )
        position = self.client.put(
            reverse('player-position', args=[self.player.id]),
            {},
            format='json',
        )

        self.assertEqual(assessment.status_code, 400)
        self.assertEqual(position.status_code, 400)
        self.assertFalse(AuditLog.objects.filter(action='position.changed').exists())

    def test_coach_note_is_saved_alongside_ratings(self):
        """Regression guard: the note used to be dropped when the serializer
        flattened the payload down to its `ratings` object."""
        self.client.force_authenticate(self.coach)
        url = reverse('player-assessment', args=[self.player.id])
        resp = self.client.put(
            url,
            {
                'ratings': {
                    'pace': 80,
                    'shooting': 80,
                    'passing': 80,
                    'dribbling': 80,
                    'defending': 80,
                    'physical': 80,
                },
                'coachNotes': 'Reads the game well; needs a weaker foot.',
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['coachNotes'], 'Reads the game well; needs a weaker foot.')
        self.player.player_profile.refresh_from_db()
        self.assertEqual(
            self.player.player_profile.coach_notes,
            'Reads the game well; needs a weaker foot.',
        )

    def test_omitting_the_note_leaves_the_existing_one_intact(self):
        """A client that sends only ratings must not blank a saved note."""
        profile = self.player.player_profile
        profile.coach_notes = 'Existing evaluation.'
        profile.save(update_fields=['coach_notes'])

        self.client.force_authenticate(self.coach)
        resp = self.client.put(
            reverse('player-assessment', args=[self.player.id]),
            {
                'ratings': {
                    'pace': 70,
                    'shooting': 70,
                    'passing': 70,
                    'dribbling': 70,
                    'defending': 70,
                    'physical': 70,
                }
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 200)
        profile.refresh_from_db()
        self.assertEqual(profile.coach_notes, 'Existing evaluation.')

    def test_note_can_be_cleared_explicitly(self):
        """Sending an empty string is how a coach deletes their note — that is
        different from omitting the field entirely."""
        profile = self.player.player_profile
        profile.coach_notes = 'To be removed.'
        profile.save(update_fields=['coach_notes'])

        self.client.force_authenticate(self.coach)
        resp = self.client.put(
            reverse('player-assessment', args=[self.player.id]),
            {
                'ratings': {
                    'pace': 70,
                    'shooting': 70,
                    'passing': 70,
                    'dribbling': 70,
                    'defending': 70,
                    'physical': 70,
                },
                'coachNotes': '',
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 200)
        profile.refresh_from_db()
        self.assertEqual(profile.coach_notes, '')

    def test_gk_ratings_persist_and_round_trip(self):
        """Regression guard (audit F1): the GK six used to be silently dropped
        on write and zero-filled on read — a goalkeeper's assessment vanished
        on the next fetch."""
        self.client.force_authenticate(self.coach)
        resp = self.client.put(
            reverse('player-assessment', args=[self.player.id]),
            {
                'ratings': {
                    'pace': 60,
                    'shooting': 60,
                    'passing': 60,
                    'dribbling': 60,
                    'defending': 60,
                    'physical': 60,
                    'diving': 88,
                    'handling': 85,
                    'kicking': 70,
                    'reflexes': 92,
                    'speed': 62,
                    'positioning': 84,
                }
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['ratings']['diving'], 88)
        self.assertEqual(resp.data['ratings']['positioning'], 84)
        profile = self.player.player_profile
        profile.refresh_from_db()
        self.assertEqual(profile.reflexes, 92)

        # And the read path (squad list → PlayerSerializer) carries them too.
        listed = self.client.get(reverse('players-list'))
        ratings = listed.data[0]['ratings']
        self.assertEqual(ratings['handling'], 85)

    def test_outfield_only_payload_leaves_gk_ratings_intact(self):
        """An older client that posts just the outfield six must not zero a
        goalkeeper's stored GK ratings (partial update semantics)."""
        profile = self.player.player_profile
        profile.diving = 90
        profile.save(update_fields=['diving'])

        self.client.force_authenticate(self.coach)
        resp = self.client.put(
            reverse('player-assessment', args=[self.player.id]),
            {
                'ratings': {
                    'pace': 70,
                    'shooting': 70,
                    'passing': 70,
                    'dribbling': 70,
                    'defending': 70,
                    'physical': 70,
                }
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 200)
        profile.refresh_from_db()
        self.assertEqual(profile.diving, 90)

    def test_non_coach_cannot_assess(self):
        self.client.force_authenticate(make_user(Roles.GUARDIAN))
        url = reverse('player-assessment', args=[self.player.id])
        self.assertEqual(self.client.put(url, {}, format='json').status_code, 403)

    def test_rating_out_of_range_rejected(self):
        self.client.force_authenticate(self.coach)
        url = reverse('player-assessment', args=[self.player.id])
        resp = self.client.put(
            url,
            {
                'ratings': {
                    'pace': 200,
                    'shooting': 0,
                    'passing': 0,
                    'dribbling': 0,
                    'defending': 0,
                    'physical': 0,
                }
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 400)


class AgeTierSettingsTests(APITestCase):
    """GET/PUT /api/age-tiers/ — the Admin-configurable tier bands (audit F5).
    The three rows are seeded by migration 0010."""

    def setUp(self):
        self.admin = make_user(Roles.ADMIN)
        self.coach = make_user(Roles.COACH)
        self.url = reverse('age-tiers')

    def test_any_signed_in_role_reads_the_seeded_bands(self):
        self.client.force_authenticate(self.coach)
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(
            [(b['tier'], b['minAge'], b['maxAge']) for b in resp.data],
            [('FOUNDATION', 10, 12), ('DEVELOPMENT', 13, 15), ('PATHWAY', 16, 18)],
        )

    def test_only_admin_may_update(self):
        self.client.force_authenticate(self.coach)
        resp = self.client.put(self.url, [], format='json')
        self.assertEqual(resp.status_code, 403)

    def test_admin_updates_boundaries(self):
        self.client.force_authenticate(self.admin)
        resp = self.client.put(
            self.url,
            [
                {'tier': 'FOUNDATION', 'minAge': 9, 'maxAge': 12},
                {'tier': 'DEVELOPMENT', 'minAge': 13, 'maxAge': 14},
                {'tier': 'PATHWAY', 'minAge': 15, 'maxAge': 19},
            ],
            format='json',
        )
        self.assertEqual(resp.status_code, 200)
        band = AgeTierSetting.objects.get(tier=AgeTier.PATHWAY)
        self.assertEqual((band.min_age, band.max_age), (15, 19))

    def test_overlapping_bands_are_rejected(self):
        self.client.force_authenticate(self.admin)
        resp = self.client.put(
            self.url,
            [
                {'tier': 'FOUNDATION', 'minAge': 10, 'maxAge': 14},
                {'tier': 'DEVELOPMENT', 'minAge': 13, 'maxAge': 15},
                {'tier': 'PATHWAY', 'minAge': 16, 'maxAge': 18},
            ],
            format='json',
        )
        self.assertEqual(resp.status_code, 400)
        # Nothing changed.
        band = AgeTierSetting.objects.get(tier=AgeTier.FOUNDATION)
        self.assertEqual((band.min_age, band.max_age), (10, 12))

    def test_inverted_band_is_rejected(self):
        self.client.force_authenticate(self.admin)
        resp = self.client.put(
            self.url,
            [{'tier': 'FOUNDATION', 'minAge': 12, 'maxAge': 10}],
            format='json',
        )
        self.assertEqual(resp.status_code, 400)

    def test_partial_update_is_checked_against_stored_bands(self):
        self.client.force_authenticate(self.admin)
        response = self.client.put(
            self.url,
            [{'tier': 'FOUNDATION', 'minAge': 10, 'maxAge': 13}],
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        foundation = AgeTierSetting.objects.get(tier=AgeTier.FOUNDATION)
        self.assertEqual((foundation.min_age, foundation.max_age), (10, 12))

    def test_tier_for_age_clamps_out_of_band_ages(self):
        self.assertEqual(AgeTierSetting.tier_for_age(8), AgeTier.FOUNDATION)
        self.assertEqual(AgeTierSetting.tier_for_age(14), AgeTier.DEVELOPMENT)
        self.assertEqual(AgeTierSetting.tier_for_age(19), AgeTier.PATHWAY)


class SquadProgressTests(APITestCase):
    """GET /api/progress/squad/ — the aggregates behind the coach Progress
    tab: attendance counts and average effort per player, one query."""

    def setUp(self):
        self.coach = make_user(Roles.COACH)
        self.player = make_player('prog@footpathcebu.test')
        s1 = TrainingSession.objects.create(
            title='A',
            date=date.today(),
            age_tiers=['DEVELOPMENT'],
            focus=SessionFocus.TECHNICAL,
            club=self.coach.club,
        )
        s2 = TrainingSession.objects.create(
            title='B',
            date=date.today() - timedelta(days=7),
            age_tiers=['DEVELOPMENT'],
            focus=SessionFocus.TECHNICAL,
            club=self.coach.club,
        )
        Attendance.objects.create(
            player=self.player,
            session=s1,
            status=AttendanceStatus.PRESENT,
            effort=80,
        )
        Attendance.objects.create(
            player=self.player,
            session=s2,
            status=AttendanceStatus.ABSENT,
        )

    def test_coach_reads_squad_aggregates(self):
        self.client.force_authenticate(self.coach)
        resp = self.client.get(reverse('progress-squad'))
        self.assertEqual(resp.status_code, 200)
        row = next(r for r in resp.data if r['id'] == str(self.player.id))
        self.assertEqual(row['present'], 1)
        self.assertEqual(row['absent'], 1)
        self.assertEqual(row['excused'], 0)
        self.assertEqual(row['avgEffort'], 80)

    def test_player_without_attendance_still_appears(self):
        make_player('bench@footpathcebu.test')
        self.client.force_authenticate(self.coach)
        resp = self.client.get(reverse('progress-squad'))
        row = next(r for r in resp.data if r['name'] == 'bench')
        self.assertEqual((row['present'], row['avgEffort']), (0, None))

    def test_inactive_player_does_not_appear(self):
        self.player.is_active = False
        self.player.save(update_fields=['is_active'])
        self.client.force_authenticate(self.coach)

        resp = self.client.get(reverse('progress-squad'))

        self.assertEqual(resp.status_code, 200)
        self.assertNotIn(str(self.player.id), [row['id'] for row in resp.data])

    def test_players_and_guardians_cannot_read(self):
        for role in (Roles.PLAYER, Roles.GUARDIAN):
            self.client.force_authenticate(make_user(role, f'{role}@x.test'))
            self.assertEqual(self.client.get(reverse('progress-squad')).status_code, 403)


class AuditLogTests(APITestCase):
    """The general audit trail (audit F10): sensitive changes each leave one
    append-only row naming the actor."""

    def setUp(self):
        self.coach = make_user(Roles.COACH)
        self.player = make_player('audited@footpathcebu.test')

    def test_assessment_write_is_audited(self):
        self.client.force_authenticate(self.coach)
        self.client.put(
            reverse('player-assessment', args=[self.player.id]),
            {
                'ratings': {
                    'pace': 70,
                    'shooting': 70,
                    'passing': 70,
                    'dribbling': 70,
                    'defending': 70,
                    'physical': 70,
                }
            },
            format='json',
        )
        entry = AuditLog.objects.get(action='assessment.saved')
        self.assertEqual(entry.actor, self.coach)
        self.assertEqual(entry.target, self.player.email)

    @patch('academy.view_training.notify_session_cancelled')
    def test_session_cancellation_is_audited(self, _mock):
        session = TrainingSession.objects.create(
            title='Doomed',
            date=date.today(),
            age_tiers=['DEVELOPMENT'],
            focus=SessionFocus.TECHNICAL,
            club=self.coach.club,
        )
        self.client.force_authenticate(self.coach)
        self.client.delete(reverse('training-session-detail', args=[session.id]))
        entry = AuditLog.objects.get(action='session.cancelled')
        self.assertEqual(entry.target, 'Doomed')

    def test_eligibility_change_is_mirrored_into_the_audit_log(self):
        profile = self.player.player_profile
        profile.eligibility = Eligibility.ACADEMIC_WARNING
        profile._changed_by = self.coach
        profile.save(update_fields=['eligibility'])
        entry = AuditLog.objects.get(action='eligibility.changed')
        self.assertEqual(entry.actor, self.coach)
        self.assertIn('ACADEMIC_WARNING', entry.detail)

    def test_entries_are_hash_chained_and_tampering_is_detected(self):
        first = AuditLog.record(self.coach, 'security.first', target='one')
        second = AuditLog.record(self.coach, 'security.second', target='two')
        self.assertEqual(second.previous_hash, first.entry_hash)
        self.assertEqual(AuditLog.verify_chain(), (True, None))

        with connection.cursor() as cursor:
            cursor.execute(
                'UPDATE academy_auditlog SET detail = %s WHERE id = %s',
                ['tampered', first.pk],
            )
        self.assertEqual(AuditLog.verify_chain(), (False, first.pk))

    def test_normal_update_and_delete_paths_are_blocked(self):
        entry = AuditLog.record(self.coach, 'security.immutable')
        with self.assertRaises(TypeError):
            AuditLog.objects.filter(pk=entry.pk).update(detail='changed')
        with self.assertRaises(TypeError):
            AuditLog.objects.filter(pk=entry.pk).delete()


class PlayerPrivacyPinTests(APITestCase):
    def setUp(self):
        self.player = make_player('pin-player@footpathcebu.test')
        self.guardian = make_user(Roles.GUARDIAN, 'pin-guardian@footpathcebu.test')
        GuardianLink.objects.create(guardian=self.guardian, player=self.player)

    def test_player_sets_changes_and_verifies_a_hashed_pin(self):
        self.client.force_authenticate(self.player)
        response = self.client.put(
            reverse('player-pin', args=[self.player.id]),
            {'pin': '2468'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['hasPin'])
        self.assertIn('unlockToken', response.data)
        stored = PlayerPrivacyPin.objects.get(player=self.player)
        self.assertNotEqual(stored.pin_hash, '2468')

        response = self.client.post(
            reverse('player-pin-verify', args=[self.player.id]),
            {'pin': '2468'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['verified'])
        self.assertIn('unlockToken', response.data)

        response = self.client.put(
            reverse('player-pin', args=[self.player.id]),
            {'pin': '1357'},
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        response = self.client.put(
            reverse('player-pin', args=[self.player.id]),
            {'currentPin': '2468', 'pin': '1357'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)

    def test_failed_verification_temporarily_locks_the_pin(self):
        self.client.force_authenticate(self.player)
        self.client.put(
            reverse('player-pin', args=[self.player.id]),
            {'pin': '2468'},
            format='json',
        )
        for _ in range(4):
            self.assertEqual(
                self.client.post(
                    reverse('player-pin-verify', args=[self.player.id]),
                    {'pin': '0000'},
                    format='json',
                ).status_code,
                400,
            )
        self.assertEqual(
            self.client.post(
                reverse('player-pin-verify', args=[self.player.id]),
                {'pin': '0000'},
                format='json',
            ).status_code,
            423,
        )

    def test_guardian_can_reset_only_a_linked_players_pin(self):
        self.client.force_authenticate(self.player)
        self.client.put(
            reverse('player-pin', args=[self.player.id]),
            {'pin': '2468'},
            format='json',
        )
        self.client.force_authenticate(
            self.guardian, token={'auth_time': timezone.now().timestamp()}
        )
        response = self.client.post(
            reverse('player-pin-reset', args=[self.player.id]),
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data['hasPin'])
        self.assertEqual(PlayerPrivacyPin.objects.get(player=self.player).pin_hash, '')
        other_guardian = make_user(Roles.GUARDIAN, 'other-guardian@footpathcebu.test')
        self.client.force_authenticate(other_guardian)
        self.assertEqual(
            self.client.post(
                reverse('player-pin-reset', args=[self.player.id]),
                format='json',
            ).status_code,
            403,
        )

    def test_guardian_reset_requires_recent_reauthentication(self):
        self.client.force_authenticate(self.player)
        self.client.put(
            reverse('player-pin', args=[self.player.id]),
            {'pin': '2468'},
            format='json',
        )
        self.client.force_authenticate(
            self.guardian,
            token={'auth_time': timezone.now().timestamp() - 301},
        )
        response = self.client.post(
            reverse('player-pin-reset', args=[self.player.id]),
            format='json',
        )
        self.assertEqual(response.status_code, 403)
        self.assertTrue(PlayerPrivacyPin.objects.get(player=self.player).pin_hash)

    def test_linked_guardian_can_set_first_pin_for_managed_player(self):
        self.player.firebase_uid = None
        self.player.email = ''
        self.player.save(update_fields=['firebase_uid', 'email'])
        self.client.force_authenticate(self.guardian)
        response = self.client.put(
            reverse('player-pin', args=[self.player.id]),
            {'pin': '2468'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            PlayerPrivacyPin.objects.get(player=self.player).pin_hash,
            response.data,
        )
        self.assertTrue(response.data['hasPin'])
        response = self.client.post(
            reverse('player-pin-verify', args=[self.player.id]),
            {'pin': '2468'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['verified'])
        self.assertIn('unlockToken', response.data)

    def test_player_cannot_read_or_reset_another_players_pin(self):
        other = make_player('other-pin-player@footpathcebu.test')
        self.client.force_authenticate(self.player)
        self.assertEqual(
            self.client.get(reverse('player-pin', args=[other.id])).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse('player-pin-reset', args=[other.id]),
                format='json',
            ).status_code,
            403,
        )


class TrainingSessionTests(APITestCase):
    def setUp(self):
        self.coach = make_user(Roles.COACH)

    def _payload(self):
        return {
            'title': 'Evening Training',
            'date': str(date.today() + timedelta(days=1)),
            'startTime': '04:30 PM',
            'endTime': '06:00 PM',
            'location': 'Cebu City Sports Complex',
            'focus': 'TECHNICAL',
            'ageTiers': ['DEVELOPMENT', 'PATHWAY'],
        }

    @patch('academy.view_training.notify_session_scheduled')
    def test_coach_creates_session(self, _mock_notify):
        self.client.force_authenticate(self.coach)
        resp = self.client.post(reverse('training-sessions'), self._payload(), format='json')
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data['ageTiers'], ['DEVELOPMENT', 'PATHWAY'])
        self.assertEqual(resp.data['attendeeCount'], 0)

    def test_non_coach_cannot_create(self):
        self.client.force_authenticate(make_user(Roles.PLAYER))
        resp = self.client.post(reverse('training-sessions'), self._payload(), format='json')
        self.assertEqual(resp.status_code, 403)

    @patch('academy.view_training.notify_session_updated')
    def test_coach_edits_a_session(self, mock_notify):
        session = TrainingSession.objects.create(
            title='X',
            date=date.today(),
            age_tiers=['DEVELOPMENT'],
            focus=SessionFocus.TECHNICAL,
            club=self.coach.club,
        )
        self.client.force_authenticate(self.coach)
        # The push is deferred to on_commit, which a wrapped test transaction
        # never reaches — capture and execute the callbacks explicitly.
        with self.captureOnCommitCallbacks(execute=True):
            resp = self.client.put(
                reverse('training-session-detail', args=[session.id]),
                {'title': 'Moved to the annex', 'location': 'Annex Pitch'},
                format='json',
            )
        self.assertEqual(resp.status_code, 200)
        session.refresh_from_db()
        self.assertEqual(session.title, 'Moved to the annex')
        self.assertEqual(session.location, 'Annex Pitch')
        mock_notify.assert_called_once()

    @patch('academy.view_training.notify_session_updated')
    def test_empty_and_no_op_updates_create_no_audit_or_notification(self, mock_notify):
        session = TrainingSession.objects.create(
            title='No-op Training',
            date=date.today() + timedelta(days=1),
            age_tiers=['DEVELOPMENT'],
            focus=SessionFocus.TECHNICAL,
            club=self.coach.club,
        )
        url = reverse('training-session-detail', args=[session.id])
        self.client.force_authenticate(self.coach)

        empty = self.client.put(url, {}, format='json')
        unchanged = self.client.put(url, {'title': session.title}, format='json')

        self.assertEqual(empty.status_code, 400)
        self.assertEqual(unchanged.status_code, 200)
        self.assertFalse(AuditLog.objects.filter(action='session.updated').exists())
        mock_notify.assert_not_called()

    @patch('academy.view_training.notify_session_cancelled')
    def test_coach_cancels_a_session_and_attendance_survives(self, mock_notify):
        player = make_player('att@footpathcebu.test')
        session = TrainingSession.objects.create(
            title='X',
            date=date.today(),
            age_tiers=['DEVELOPMENT'],
            focus=SessionFocus.TECHNICAL,
            club=self.coach.club,
        )
        record = Attendance.objects.create(
            player=player,
            session=session,
            status=AttendanceStatus.PRESENT,
        )
        original_session_id = session.id
        self.client.force_authenticate(self.coach)
        with self.captureOnCommitCallbacks(execute=True):
            resp = self.client.delete(reverse('training-session-detail', args=[session.id]))
        self.assertEqual(resp.status_code, 204)
        session.refresh_from_db()
        self.assertEqual(session.status, TrainingSessionStatus.CANCELLED)
        self.assertEqual(session.cancellation_reason, 'Cancelled by the Coach.')
        # Recorded history remains linked to the retained cancelled session.
        record.refresh_from_db()
        self.assertEqual(record.session_id, session.id)
        mock_notify.assert_called_once()
        self.assertEqual(
            mock_notify.call_args.kwargs['session_id'],
            original_session_id,
        )

    def test_non_coach_cannot_edit_or_cancel(self):
        session = TrainingSession.objects.create(
            title='X',
            date=date.today(),
            age_tiers=['DEVELOPMENT'],
            focus=SessionFocus.TECHNICAL,
            club=self.coach.club,
        )
        url = reverse('training-session-detail', args=[session.id])
        self.client.force_authenticate(make_user(Roles.PLAYER))
        self.assertEqual(self.client.put(url, {'title': 'H'}, format='json').status_code, 403)
        self.assertEqual(self.client.delete(url).status_code, 403)

    def test_session_is_read_only_after_48_hour_window(self):
        session = TrainingSession.objects.create(
            title='Historical session',
            date=date.today() - timedelta(days=3),
            start_time='04:30 PM',
            end_time='06:00 PM',
            age_tiers=['DEVELOPMENT'],
            focus=SessionFocus.TECHNICAL,
            club=self.coach.club,
        )
        url = reverse('training-session-detail', args=[session.id])
        self.client.force_authenticate(self.coach)

        update = self.client.put(url, {'title': 'Changed'}, format='json')
        cancel = self.client.delete(url)

        self.assertEqual(update.status_code, 409)
        self.assertEqual(update.data['code'], 'SESSION_LOCKED_48H')
        self.assertEqual(cancel.status_code, 409)
        self.assertEqual(cancel.data['code'], 'SESSION_LOCKED_48H')

    @patch('academy.view_training.notify_session_updated')
    def test_coach_cannot_touch_another_clubs_session(self, _mock):
        other_club = Club.objects.create(name='Rival FC', slug='rival-fc')
        session = TrainingSession.objects.create(
            title='X',
            date=date.today(),
            age_tiers=['DEVELOPMENT'],
            focus=SessionFocus.TECHNICAL,
            club=other_club,
        )
        url = reverse('training-session-detail', args=[session.id])
        self.client.force_authenticate(self.coach)
        self.assertEqual(self.client.put(url, {'title': 'H'}, format='json').status_code, 403)
        self.assertEqual(self.client.delete(url).status_code, 403)

    def test_session_without_tier_rejected(self):
        self.client.force_authenticate(self.coach)
        payload = self._payload()
        payload['ageTiers'] = []
        resp = self.client.post(reverse('training-sessions'), payload, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_any_authenticated_user_can_list(self):
        TrainingSession.objects.create(
            title='X',
            date=date.today(),
            age_tiers=['DEVELOPMENT'],
            focus=SessionFocus.TECHNICAL,
            club=default_test_club(),
        )
        self.client.force_authenticate(make_user(Roles.GUARDIAN))
        resp = self.client.get(reverse('training-sessions'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.data), 1)

    def test_list_filters_and_pages_upcoming_sessions(self):
        earlier = TrainingSession.objects.create(
            title='Earlier',
            date=date.today() + timedelta(days=1),
            age_tiers=['DEVELOPMENT'],
            focus=SessionFocus.TECHNICAL,
            club=self.coach.club,
        )
        later = TrainingSession.objects.create(
            title='Later',
            date=date.today() + timedelta(days=2),
            age_tiers=['DEVELOPMENT'],
            focus=SessionFocus.TECHNICAL,
            club=self.coach.club,
        )
        TrainingSession.objects.create(
            title='Past',
            date=date.today() - timedelta(days=1),
            age_tiers=['DEVELOPMENT'],
            focus=SessionFocus.TECHNICAL,
            club=self.coach.club,
        )
        self.client.force_authenticate(self.coach)

        first = self.client.get(
            reverse('training-sessions'),
            {'period': 'UPCOMING', 'limit': 1},
        )
        self.assertEqual([row['id'] for row in first.data], [str(earlier.id)])
        self.assertEqual(first.headers['X-Next-Offset'], '1')
        second = self.client.get(
            reverse('training-sessions'),
            {'period': 'UPCOMING', 'limit': 1, 'offset': 1},
        )
        self.assertEqual([row['id'] for row in second.data], [str(later.id)])
        self.assertNotIn('X-Next-Offset', second.headers)

    def test_list_rejects_an_unknown_period(self):
        self.client.force_authenticate(self.coach)
        response = self.client.get(
            reverse('training-sessions'),
            {'period': 'ARCHIVED'},
        )
        self.assertEqual(response.status_code, 400)


class DisputeTests(APITestCase):
    """The dispute foundation — Coach flags, Coordinator/Admin participate,
    players/guardians have no access, and the response thread is the
    append-only audit trail."""

    def setUp(self):
        self.coach = make_user(Roles.COACH)
        self.coordinator = make_user(Roles.COORDINATOR)
        self.admin = make_user(Roles.ADMIN)
        self.player = make_player('p1@footpathcebu.test')
        self.dispute = Dispute.objects.create(
            raised_by=self.coach,
            subject_player=self.player,
            category=DisputeCategory.ATTENDANCE,
            summary='Attendance mark disputed',
            detail='Player claims they were present on July 10.',
        )

    def _payload(self):
        return {
            'subjectPlayerId': str(self.player.id),
            'category': 'ASSESSMENT',
            'summary': 'Rating query',
            'detail': 'Guardian questioned the last assessment.',
        }

    def test_coach_creates_dispute(self):
        self.client.force_authenticate(self.coach)
        resp = self.client.post(reverse('disputes'), self._payload(), format='json')
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data['status'], 'OPEN')
        self.assertEqual(resp.data['subjectPlayerId'], str(self.player.id))
        # raised_by is the request user, never client-supplied.
        dispute = Dispute.objects.get(pk=resp.data['id'])
        self.assertEqual(dispute.raised_by, self.coach)

    def test_dispute_without_subject_player_allowed(self):
        self.client.force_authenticate(self.coach)
        payload = self._payload()
        del payload['subjectPlayerId']
        resp = self.client.post(reverse('disputes'), payload, format='json')
        self.assertEqual(resp.status_code, 201)
        self.assertIsNone(resp.data['subjectPlayerId'])

    def test_player_and_guardian_denied(self):
        guardian = make_user(Roles.GUARDIAN)
        GuardianLink.objects.create(guardian=guardian, player=self.player)
        for user in (self.player, guardian):
            self.client.force_authenticate(user)
            self.assertEqual(self.client.get(reverse('disputes')).status_code, 403)
            self.assertEqual(
                self.client.get(reverse('dispute-detail', args=[self.dispute.id])).status_code,
                403,
            )
            self.assertEqual(
                self.client.post(reverse('disputes'), self._payload(), format='json').status_code,
                403,
            )
            self.assertEqual(
                self.client.post(
                    reverse('dispute-responses', args=[self.dispute.id]),
                    {'body': 'hi'},
                    format='json',
                ).status_code,
                403,
            )

    def test_coordinator_and_admin_list_but_cannot_create(self):
        for user in (self.coordinator, self.admin):
            self.client.force_authenticate(user)
            resp = self.client.get(reverse('disputes'))
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(len(resp.data), 1)
            self.assertEqual(
                self.client.post(reverse('disputes'), self._payload(), format='json').status_code,
                403,
                msg=f'{user.role} must not raise disputes',
            )

    def test_response_with_status_change_moves_the_dispute(self):
        self.client.force_authenticate(self.coordinator)
        resp = self.client.post(
            reverse('dispute-responses', args=[self.dispute.id]),
            {
                'body': 'Reviewed the sign-in sheet; correcting the record.',
                'statusChangeTo': 'RESOLVED',
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data['status'], 'RESOLVED')
        self.dispute.refresh_from_db()
        self.assertEqual(self.dispute.status, DisputeStatus.RESOLVED)
        response = self.dispute.responses.get()
        self.assertEqual(response.author, self.coordinator)
        self.assertEqual(response.status_change_to, DisputeStatus.RESOLVED)

    def test_response_without_status_change_leaves_status(self):
        self.client.force_authenticate(self.coach)
        resp = self.client.post(
            reverse('dispute-responses', args=[self.dispute.id]),
            {'body': 'Adding context: the drill list from that day.'},
            format='json',
        )
        self.assertEqual(resp.status_code, 201)
        self.dispute.refresh_from_db()
        self.assertEqual(self.dispute.status, DisputeStatus.OPEN)

    def test_coach_cannot_change_status_when_replying(self):
        self.client.force_authenticate(self.coach)
        response = self.client.post(
            reverse('dispute-responses', args=[self.dispute.id]),
            {
                'body': 'Closing my own dispute.',
                'statusChangeTo': DisputeStatus.DISMISSED,
            },
            format='json',
        )

        self.assertEqual(response.status_code, 403)
        self.dispute.refresh_from_db()
        self.assertEqual(self.dispute.status, DisputeStatus.OPEN)
        self.assertFalse(self.dispute.responses.exists())

    def test_service_rejects_coach_status_change(self):
        with self.assertRaises(PermissionDenied):
            append_dispute_response(
                actor=self.coach,
                dispute_id=self.dispute.pk,
                body='Attempting to bypass the API view.',
                status_change_to=DisputeStatus.RESOLVED,
            )

        self.dispute.refresh_from_db()
        self.assertEqual(self.dispute.status, DisputeStatus.OPEN)
        self.assertFalse(self.dispute.responses.exists())

    def test_admin_can_change_dispute_status(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            reverse('dispute-responses', args=[self.dispute.id]),
            {
                'body': 'Administrative review completed.',
                'statusChangeTo': DisputeStatus.DISMISSED,
            },
            format='json',
        )

        self.assertEqual(response.status_code, 201)
        self.dispute.refresh_from_db()
        self.assertEqual(self.dispute.status, DisputeStatus.DISMISSED)

    def test_invalid_category_and_status_rejected(self):
        self.client.force_authenticate(self.coach)
        payload = self._payload() | {'category': 'VIBES'}
        self.assertEqual(
            self.client.post(reverse('disputes'), payload, format='json').status_code,
            400,
        )
        self.client.force_authenticate(self.coordinator)
        self.assertEqual(
            self.client.post(
                reverse('dispute-responses', args=[self.dispute.id]),
                {'body': 'x', 'statusChangeTo': 'MAYBE'},
                format='json',
            ).status_code,
            400,
        )

    def test_dispute_json_matches_flutter_contract(self):
        DisputeResponse.objects.create(
            dispute=self.dispute,
            author=self.coordinator,
            body='Looking into it.',
            status_change_to=DisputeStatus.UNDER_REVIEW,
        )
        self.client.force_authenticate(self.coach)
        row = self.client.get(reverse('disputes')).data[0]
        self.assertEqual(
            set(row.keys()),
            {
                'id',
                'raisedByName',
                'subjectPlayerId',
                'subjectPlayerName',
                'category',
                'status',
                'summary',
                'detail',
                'createdAt',
                'updatedAt',
                'responses',
            },
        )
        self.assertEqual(
            set(row['responses'][0].keys()),
            {'id', 'authorName', 'authorRole', 'body', 'statusChangeTo', 'createdAt'},
        )
        self.assertIsInstance(row['id'], str)


class InjuryRecordTests(APITestCase):
    """Regression coverage for the Coordinator-confirmed injury workflow."""

    def setUp(self):
        self.player = make_player('p1@footpathcebu.test')
        self.other_player = make_player('p2@footpathcebu.test')
        self.coach = make_user(Roles.COACH)
        self.guardian = make_user(Roles.GUARDIAN)
        GuardianLink.objects.create(guardian=self.guardian, player=self.player)
        self.record = InjuryRecord.objects.create(
            player=self.player,
            description='Sprained ankle',
            body_part='Left ankle',
            status=InjuryStatus.RECOVERING,
            occurred_on=date(2026, 7, 1),
            notes='Twisted landing from a header.',
            reported_by=self.player,
            review_status='CONFIRMED',
        )

    def _detail(self, pk=None):
        return reverse('injury-detail', args=[pk or self.record.id])

    def _payload(self):
        return {
            'description': 'Hamstring strain',
            'injuryType': 'MUSCLE',
            'severity': 'MODERATE',
            'bodyPart': 'Right hamstring',
            'status': 'ACTIVE',
            'occurredOn': '2026-07-10',
            'notes': 'Felt a pull during sprints.',
        }

    def test_player_creates_own_record(self):
        self.client.force_authenticate(self.player)
        resp = self.client.post(reverse('injuries'), self._payload(), format='json')
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data['playerId'], str(self.player.id))
        self.assertEqual(resp.data['injuryType'], 'MUSCLE')
        self.assertEqual(resp.data['severity'], 'MODERATE')
        self.assertEqual(InjuryRecord.objects.filter(player=self.player).count(), 2)

    def test_player_lists_own_records_only(self):
        InjuryRecord.objects.create(
            player=self.other_player,
            description='Bruised knee',
            occurred_on=date(2026, 7, 5),
        )
        self.client.force_authenticate(self.player)
        resp = self.client.get(reverse('injuries'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.data), 1)
        self.assertEqual(resp.data[0]['playerId'], str(self.player.id))

    def test_player_cannot_update_or_delete_confirmed_record(self):
        self.client.force_authenticate(self.player)
        resp = self.client.put(
            self._detail(),
            {'status': 'RECOVERED', 'resolvedOn': '2026-07-15'},
            format='json',
        )
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(self.client.delete(self._detail()).status_code, 403)
        self.assertTrue(InjuryRecord.objects.filter(pk=self.record.pk).exists())

    def test_player_cannot_touch_another_players_record(self):
        self.client.force_authenticate(self.other_player)
        self.assertEqual(self.client.get(self._detail()).status_code, 403)
        self.assertEqual(self.client.put(self._detail(), {}, format='json').status_code, 403)
        self.assertEqual(self.client.delete(self._detail()).status_code, 403)

    def test_coach_reads_and_can_submit_but_cannot_edit_confirmed(self):
        self.client.force_authenticate(self.coach)
        resp = self.client.get(reverse('injuries'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.data), 1)
        self.assertEqual(self.client.get(self._detail()).status_code, 200)

        # Narrowing to one player works for the coach's profile view.
        resp = self.client.get(f'{reverse("injuries")}?player={self.player.id}')
        self.assertEqual(len(resp.data), 1)

        self.assertEqual(
            self.client.post(
                reverse('injuries'),
                self._payload() | {'playerId': str(self.player.id)},
                format='json',
            ).status_code,
            201,
        )
        self.assertEqual(
            self.client.put(self._detail(), {'status': 'RECOVERED'}, format='json').status_code,
            403,
        )
        self.assertEqual(self.client.delete(self._detail()).status_code, 403)

    def test_guardian_reads_and_reports_for_linked_child_only(self):
        self.client.force_authenticate(self.guardian)
        # Must name a linked child — no blanket listing, no unlinked child.
        self.assertEqual(self.client.get(reverse('injuries')).status_code, 403)
        self.assertEqual(
            self.client.get(f'{reverse("injuries")}?player={self.other_player.id}').status_code,
            403,
        )
        resp = self.client.get(
            f'{reverse("injuries")}?player={self.player.id}',
            HTTP_X_PLAYER_UNLOCK=issue_player_unlock(self.guardian.id, self.player.id),
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.data), 1)
        self.assertEqual(resp.data[0]['playerId'], str(self.player.id))
        # Detail read of the linked child's record works too.
        self.assertEqual(
            self.client.get(
                self._detail(),
                HTTP_X_PLAYER_UNLOCK=issue_player_unlock(self.guardian.id, self.player.id),
            ).status_code,
            200,
        )
        # A linked Guardian may submit a new Pending report.
        self.assertEqual(
            self.client.post(
                reverse('injuries'),
                self._payload() | {'playerId': str(self.player.id)},
                format='json',
            ).status_code,
            201,
        )
        # Confirmed records remain Coordinator-owned.
        self.assertEqual(
            self.client.put(self._detail(), {'status': 'RECOVERED'}, format='json').status_code,
            403,
        )
        self.assertEqual(self.client.delete(self._detail()).status_code, 403)

    def test_injury_json_matches_flutter_contract(self):
        self.client.force_authenticate(self.player)
        row = self.client.get(reverse('injuries')).data[0]
        self.assertEqual(
            set(row.keys()),
            {
                'id',
                'playerId',
                'playerName',
                'description',
                'injuryType',
                'severity',
                'bodyPart',
                'status',
                'occurredOn',
                'resolvedOn',
                'notes',
                'reviewStatus',
                'reporterName',
                'reporterRole',
                'rejectionReason',
                'reviewedAt',
                'archivedAt',
                'pendingStatusUpdate',
                'attachmentType',
                'canManageAttachment',
                'canEditPending',
                'canReview',
                'canEditConfirmed',
                'canArchive',
                'canRequestStatusUpdate',
                'createdAt',
                'updatedAt',
            },
        )
        self.assertIsInstance(row['id'], str)

    def test_new_report_status_is_forced_active(self):
        self.client.force_authenticate(self.player)
        payload = self._payload() | {'status': 'BROKEN'}
        resp = self.client.post(reverse('injuries'), payload, format='json')
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data['status'], 'ACTIVE')


class DeviceRegistrationTests(APITestCase):
    def test_upsert_by_token(self):
        user = make_user(Roles.PLAYER)
        self.client.force_authenticate(user)
        for _ in range(2):  # idempotent
            resp = self.client.post(
                reverse('devices'),
                {'token': 'abc', 'platform': 'android'},
                format='json',
            )
            self.assertEqual(resp.status_code, 204)
        self.assertEqual(DeviceToken.objects.filter(token='abc').count(), 1)

    def test_token_required(self):
        self.client.force_authenticate(make_user(Roles.PLAYER))
        resp = self.client.post(reverse('devices'), {}, format='json')
        self.assertEqual(resp.status_code, 400)


class PhotoUploadTests(APITestCase):
    def setUp(self):
        self.admin = make_user(Roles.ADMIN)
        self.player = make_player('p@footpathcebu.test')

    def _upload(self):
        return {'photo': SimpleUploadedFile('player.jpg', jpeg_bytes(), content_type='image/jpeg')}

    def test_non_coach_non_admin_cannot_upload(self):
        self.client.force_authenticate(make_user(Roles.GUARDIAN))
        url = reverse('player-photo-upload', args=[self.player.id])
        resp = self.client.post(url, self._upload(), format='multipart')
        self.assertEqual(resp.status_code, 403)

    @patch('academy.view_administration.upload_photo')
    def test_admin_upload_stores_path(self, mock_upload):
        mock_upload.return_value = f'player-photos/{self.player.id}.jpg'
        self.client.force_authenticate(self.admin)
        url = reverse('player-photo-upload', args=[self.player.id])
        resp = self.client.post(url, self._upload(), format='multipart')
        self.assertEqual(resp.status_code, 200)
        self.player.player_profile.refresh_from_db()
        self.assertEqual(
            self.player.player_profile.photo_path,
            f'player-photos/{self.player.id}.jpg',
        )

    def test_missing_file_rejected(self):
        self.client.force_authenticate(self.admin)
        url = reverse('player-photo-upload', args=[self.player.id])
        resp = self.client.post(url, {}, format='multipart')
        self.assertEqual(resp.status_code, 400)


class PushTriggerTests(APITestCase):
    """The assessment-saved and eligibility-changed pushes target the player +
    linked guardians (and nobody else), fire only on real transitions, and
    only after commit."""

    def setUp(self):
        self.coach = make_user(Roles.COACH)
        self.player = make_player('p@footpathcebu.test')
        self.guardian = make_user(Roles.GUARDIAN)
        other_player = make_player('other@footpathcebu.test')  # not notified
        GuardianLink.objects.create(guardian=self.guardian, player=self.player)
        for i, u in enumerate((self.player, self.guardian, other_player)):
            DeviceToken.objects.create(user=u, token=f't{i}', platform='android')

    def _mock_send(self, mock_messaging):
        def _fake_send(msg):
            class _R:
                success_count = len(msg.tokens)
                responses = [
                    type('x', (), {'success': True, 'exception': None})() for _ in msg.tokens
                ]

            return _R()

        mock_messaging.send_each_for_multicast.side_effect = _fake_send
        mock_messaging.MulticastMessage.side_effect = lambda **kw: type('M', (), kw)()
        mock_messaging.Notification.side_effect = lambda **kw: kw

    @patch('academy.push_delivery.ensure_initialized')
    @patch('academy.push_delivery.messaging')
    def test_assessment_put_notifies_player_and_guardian(self, mock_messaging, _mock_init):
        self._mock_send(mock_messaging)
        self.client.force_authenticate(self.coach)
        url = reverse('player-assessment', args=[self.player.id])
        with self.captureOnCommitCallbacks(execute=True):
            resp = self.client.put(
                url,
                {
                    'ratings': {
                        'pace': 90,
                        'shooting': 91,
                        'passing': 92,
                        'dribbling': 93,
                        'defending': 94,
                        'physical': 95,
                    }
                },
                format='json',
            )
        self.assertEqual(resp.status_code, 200)
        from academy.push_delivery import deliver_pending

        deliver_pending()
        self.assertEqual(mock_messaging.send_each_for_multicast.call_count, 1)
        sent = mock_messaging.send_each_for_multicast.call_args[0][0]
        self.assertEqual(set(sent.tokens), {'t0', 't1'})
        self.assertEqual(sent.data['type'], 'assessment_saved')

    @patch('academy.push_delivery.ensure_initialized')
    @patch('academy.push_delivery.messaging')
    def test_orm_eligibility_change_fires_regardless_of_write_path(
        self, mock_messaging, _mock_init
    ):
        self._mock_send(mock_messaging)
        profile = self.player.player_profile
        with self.captureOnCommitCallbacks(execute=True):
            profile.eligibility = Eligibility.ACADEMIC_WARNING
            profile.save()

        from academy.push_delivery import deliver_pending

        deliver_pending()
        self.assertEqual(mock_messaging.send_each_for_multicast.call_count, 1)
        sent = mock_messaging.send_each_for_multicast.call_args[0][0]
        self.assertEqual(set(sent.tokens), {'t0', 't1'})
        self.assertEqual(sent.data['type'], 'eligibility_changed')
        self.assertNotIn('previous', sent.data)
        self.assertNotIn('eligibility', sent.data)

    @patch('academy.push_delivery.ensure_initialized')
    @patch('academy.push_delivery.messaging')
    def test_unchanged_eligibility_save_does_not_fire(self, mock_messaging, _mock_init):
        self._mock_send(mock_messaging)
        profile = self.player.player_profile
        with self.captureOnCommitCallbacks(execute=True):
            profile.age = 16  # a save that leaves eligibility untouched
            profile.save()
        mock_messaging.send_each_for_multicast.assert_not_called()


class EligibilityHistorySignalTests(APITestCase):
    """Every eligibility transition writes exactly one append-only history row;
    non-transitions write none. Independent of the push — no device tokens, and
    the on_commit push never runs inside the test transaction."""

    def setUp(self):
        # make_player provisions the profile at ELIGIBLE (a create, not a
        # transition — so it records no history).
        self.player = make_player('hist@footpathcebu.test')
        self.coordinator = make_user(Roles.COORDINATOR)

    def test_change_records_a_history_row(self):
        self.assertFalse(EligibilityHistory.objects.exists())  # created ≠ change
        profile = self.player.player_profile
        profile._changed_by = self.coordinator
        profile.eligibility = Eligibility.ACADEMIC_WARNING
        profile.save()

        rows = EligibilityHistory.objects.filter(player=self.player)
        self.assertEqual(rows.count(), 1)
        row = rows.get()
        self.assertEqual(row.old_status, Eligibility.ELIGIBLE)
        self.assertEqual(row.new_status, Eligibility.ACADEMIC_WARNING)
        self.assertEqual(row.changed_by, self.coordinator)

    def test_unchanged_save_records_no_history(self):
        profile = self.player.player_profile
        profile.age = 16  # a save that leaves eligibility untouched
        profile.save()
        self.assertFalse(EligibilityHistory.objects.exists())

    def test_history_is_append_only_across_changes(self):
        profile = self.player.player_profile
        for status in (Eligibility.PENDING, Eligibility.NOT_ELIGIBLE, Eligibility.ELIGIBLE):
            profile.eligibility = status
            profile.save()
        rows = EligibilityHistory.objects.filter(player=self.player)
        self.assertEqual(rows.count(), 3)
        # Ordering is newest-first; the last transition lands on top.
        self.assertEqual(rows.first().new_status, Eligibility.ELIGIBLE)
        self.assertEqual(rows.first().old_status, Eligibility.NOT_ELIGIBLE)


class EligibilityHistoryEndpointTests(APITestCase):
    """GET /api/players/<id>/eligibility-history/ — object-scoped reads and the
    privacy-aware changedBy field."""

    def setUp(self):
        self.player = make_player('elig@footpathcebu.test')
        self.other_player = make_player('elig-other@footpathcebu.test')
        self.guardian = make_user(Roles.GUARDIAN)
        GuardianLink.objects.create(guardian=self.guardian, player=self.player)
        self.coordinator = make_user(Roles.COORDINATOR)
        self.coordinator.first_name, self.coordinator.last_name = 'Maria', 'Santos'
        self.coordinator.save()

        # One attributed transition + one system (actor unknown) transition.
        profile = self.player.player_profile
        profile._changed_by = self.coordinator
        profile.eligibility = Eligibility.ACADEMIC_WARNING
        profile.save()
        profile._changed_by = None
        profile.eligibility = Eligibility.ELIGIBLE
        profile.save()

    def _url(self, player_id=None):
        return reverse('eligibility-history', args=[player_id or self.player.id])

    def test_player_reads_own_history_newest_first(self):
        self.client.force_authenticate(self.player)
        resp = self.client.get(self._url())
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.data), 2)
        self.assertEqual(resp.data[0]['newStatus'], Eligibility.ELIGIBLE)
        self.assertEqual(resp.data[1]['newStatus'], Eligibility.ACADEMIC_WARNING)
        self.assertEqual(
            set(resp.data[0].keys()),
            {'id', 'oldStatus', 'newStatus', 'changedAt', 'changedBy'},
        )

    def test_changed_by_is_role_only_for_families_full_name_for_coordinator(self):
        # Player (and guardian) see the role, never the coordinator's name.
        self.client.force_authenticate(self.player)
        rows = self.client.get(self._url()).data
        self.assertEqual(rows[1]['changedBy'], 'Club Coordinator')
        self.assertEqual(rows[0]['changedBy'], 'System')

        # Coordinators see who actually made the change.
        self.client.force_authenticate(self.coordinator)
        rows = self.client.get(self._url()).data
        self.assertEqual(rows[1]['changedBy'], 'Maria Santos')

    def test_guardian_reads_linked_child_but_not_others(self):
        self.client.force_authenticate(self.guardian)
        self.assertEqual(
            self.client.get(
                self._url(),
                HTTP_X_PLAYER_UNLOCK=issue_player_unlock(self.guardian.id, self.player.id),
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(self._url(self.other_player.id)).status_code,
            403,
        )

    def test_player_cannot_read_another_players_history(self):
        self.client.force_authenticate(self.other_player)
        self.assertEqual(self.client.get(self._url()).status_code, 403)

    def test_reviewers_read_own_club_history_coach_denied(self):
        for user, expected in (
            (self.coordinator, 200),
            (make_user(Roles.ADMIN), 200),
            (make_user(Roles.COACH), 403),
        ):
            self.client.force_authenticate(user)
            self.assertEqual(
                self.client.get(self._url()).status_code,
                expected,
                user.role,
            )

    def test_unknown_player_404(self):
        self.client.force_authenticate(self.coordinator)
        self.assertEqual(self.client.get(self._url(999999)).status_code, 404)


class CoordinatorEligibilityUpdateTests(APITestCase):
    def setUp(self):
        self.player = make_player('coordinator-eligibility@footpathcebu.test')
        self.coordinator = make_user(Roles.COORDINATOR)

    def _url(self):
        return reverse('eligibility-update', args=[self.player.id])

    def test_school_coordinator_can_update_an_own_club_player(self):
        self.client.force_authenticate(self.coordinator)
        response = self.client.put(
            self._url(),
            {'eligibility': Eligibility.ACADEMIC_WARNING},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.player.player_profile.refresh_from_db()
        self.assertEqual(
            self.player.player_profile.eligibility,
            Eligibility.ACADEMIC_WARNING,
        )
        self.assertTrue(
            EligibilityHistory.objects.filter(
                player=self.player,
                changed_by=self.coordinator,
                new_status=Eligibility.ACADEMIC_WARNING,
            ).exists()
        )

    def test_independent_club_coordinator_is_denied(self):
        club = Club.objects.create(name='Independent Club', slug='independent-club')
        coordinator = User.objects.create(
            username='independent-coordinator',
            email='independent-coordinator@footpathcebu.test',
            firebase_uid='independent-coordinator',
            role=Roles.COORDINATOR,
            club=club,
        )
        player = User.objects.create(
            username='independent-player',
            email='independent-player@footpathcebu.test',
            firebase_uid='independent-player',
            role=Roles.PLAYER,
            club=club,
        )
        PlayerProfile.objects.create(
            user=player,
            age=15,
            class_year='Class of 2027',
            age_tier=AgeTier.DEVELOPMENT,
            position='CM',
        )
        self.client.force_authenticate(coordinator)
        response = self.client.put(
            reverse('eligibility-update', args=[player.id]),
            {'eligibility': Eligibility.ELIGIBLE},
            format='json',
        )
        self.assertEqual(response.status_code, 403)


class NotificationFanOutTests(APITestCase):
    """The session-scheduled push targets players in the session's tiers plus
    their linked guardians — and nobody else."""

    @patch('academy.push_delivery.ensure_initialized')
    @patch('academy.push_delivery.messaging')
    def test_recipients_are_targeted_players_and_their_guardians(self, mock_messaging, _mock_init):
        from academy.notifications import notify_session_scheduled

        dev_player = make_player('dev@x.test', tier=AgeTier.DEVELOPMENT)
        found_player = make_player('found@x.test', tier=AgeTier.FOUNDATION)
        guardian = make_user(Roles.GUARDIAN)
        GuardianLink.objects.create(guardian=guardian, player=dev_player)

        # Everyone has a device token registered.
        for i, u in enumerate((dev_player, found_player, guardian)):
            DeviceToken.objects.create(user=u, token=f't{i}', platform='android')

        # A multicast "success" response for however many tokens are sent.
        def _fake_send(msg):
            class _R:
                success_count = len(msg.tokens)
                responses = [
                    type('x', (), {'success': True, 'exception': None})() for _ in msg.tokens
                ]

            return _R()

        mock_messaging.send_each_for_multicast.side_effect = _fake_send
        mock_messaging.MulticastMessage.side_effect = lambda **kw: type('M', (), kw)()
        mock_messaging.Notification.side_effect = lambda **kw: kw

        session = TrainingSession.objects.create(
            title='Dev only',
            date=date.today(),
            age_tiers=[AgeTier.DEVELOPMENT],
            focus=SessionFocus.TECHNICAL,
            club=dev_player.club,
        )
        notify_session_scheduled(session)
        from academy.push_delivery import deliver_pending

        sent = deliver_pending()

        # dev_player + its guardian = 2 tokens. Foundation player excluded.
        self.assertEqual(sent, 2)
        sent_tokens = set(mock_messaging.send_each_for_multicast.call_args[0][0].tokens)
        self.assertEqual(sent_tokens, {'t0', 't2'})


def _fake_provision_player(
    *,
    first_name,
    last_name,
    middle_initial,
    date_of_birth,
    club,
    guardian,
):
    """Stand-in for the aggregate player service that skips Firebase."""
    user = User.objects.create(
        username=f'managed-{first_name}-{User.objects.count()}',
        email='',
        first_name=first_name,
        last_name=last_name,
        role=Roles.PLAYER,
        club=club,
    )
    user.set_unusable_password()
    user.save(update_fields=['password'])
    age, tier = AgeTierSetting.profile_defaults_for(date_of_birth)
    profile = PlayerProfile.objects.create(
        user=user,
        middle_initial=middle_initial,
        date_of_birth=date_of_birth,
        age=age,
        age_tier=tier,
    )
    GuardianLink.objects.create(guardian=guardian, player=user)
    return user, profile, None, 'Managed player profile created.'


class AdminCreatePlayerViewTests(APITestCase):
    """POST /api/admin/players/ — the console's Add Player flow: creates the
    User + PlayerProfile together, and always creates the GuardianLink."""

    def setUp(self):
        self.admin = make_user(Roles.ADMIN)
        self.coach = make_user(Roles.COACH)
        self.guardian = make_user(Roles.GUARDIAN, email='g@footpathcebu.test')
        self.club = Club.objects.create(
            name='Admin Player Club',
            slug='admin-player-club',
            is_school_affiliated=True,
            school_name='Admin Player School',
        )
        self.guardian.club = self.club
        self.guardian.save(update_fields=['club'])
        self.coach.club = self.club
        self.coach.save(update_fields=['club'])
        self.url = reverse('admin-player-create')

    def _payload(self, **overrides):
        payload = {
            'first_name': 'Juan',
            'last_name': 'Dela Cruz',
            'middle_initial': 'S',
            'date_of_birth': '2012-05-04',
            'guardian_id': self.guardian.id,
        }
        payload.update(overrides)
        return payload

    @patch('academy.view_administration.provision_player', side_effect=_fake_provision_player)
    def test_admin_creates_player_with_profile_and_guardian(self, _mock):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            self.url,
            self._payload(guardian_id=self.guardian.id),
            format='json',
        )

        self.assertEqual(response.status_code, 201)
        user = User.objects.get(first_name='Juan')
        self.assertEqual(user.role, Roles.PLAYER)
        profile = PlayerProfile.objects.get(user=user)
        self.assertEqual(profile.middle_initial, 'S')
        self.assertEqual(str(profile.date_of_birth), '2012-05-04')
        self.assertTrue(GuardianLink.objects.filter(guardian=self.guardian, player=user).exists())
        self.assertIsNone(response.data['temporary_password'])

    @patch('academy.view_administration.provision_player', side_effect=_fake_provision_player)
    def test_middle_initial_is_normalized_and_future_birth_date_is_rejected(self, provision):
        self.client.force_authenticate(self.admin)

        normalized = self.client.post(
            self.url,
            self._payload(middle_initial=' q. '),
            format='json',
        )
        future = self.client.post(
            self.url,
            self._payload(date_of_birth='2999-01-01'),
            format='json',
        )

        self.assertEqual(normalized.status_code, 201, normalized.data)
        self.assertEqual(PlayerProfile.objects.get(user__first_name='Juan').middle_initial, 'Q')
        self.assertEqual(future.status_code, 400)
        self.assertEqual(provision.call_count, 1)

    @patch('academy.view_administration.provision_player', side_effect=_fake_provision_player)
    def test_age_and_tier_derived_from_dob(self, _mock):
        """New players are placed by the configured bands — not left on the
        model defaults (age 0 / DEVELOPMENT) as they were before audit F5.
        The bands are retuned so an 11-year-old lands in PATHWAY, a result
        neither the stock bands nor the model default could produce."""
        AgeTierSetting.objects.filter(tier=AgeTier.FOUNDATION).update(
            min_age=4,
            max_age=6,
        )
        AgeTierSetting.objects.filter(tier=AgeTier.DEVELOPMENT).update(
            min_age=7,
            max_age=9,
        )
        AgeTierSetting.objects.filter(tier=AgeTier.PATHWAY).update(
            min_age=10,
            max_age=18,
        )
        today = date.today()
        try:
            dob = today.replace(year=today.year - 11)
        except ValueError:  # born Feb 29
            dob = today.replace(year=today.year - 11, day=28)

        self.client.force_authenticate(self.admin)
        response = self.client.post(self.url, self._payload(date_of_birth=str(dob)), format='json')

        self.assertEqual(response.status_code, 201)
        profile = PlayerProfile.objects.get(user__first_name='Juan')
        self.assertEqual(profile.age, 11)
        self.assertEqual(profile.age_tier, AgeTier.PATHWAY)

    @patch('academy.view_administration.provision_player', side_effect=_fake_provision_player)
    def test_guardian_is_required(self, _mock):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            self.url,
            {key: value for key, value in self._payload().items() if key != 'guardian_id'},
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(GuardianLink.objects.count(), 0)

    def test_player_email_is_rejected(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            self.url,
            self._payload(email='player@example.com'),
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(PlayerProfile.objects.exists())

    @patch('academy.view_administration.provision_player', side_effect=_fake_provision_player)
    def test_missing_required_field_creates_nothing(self, _mock):
        self.client.force_authenticate(self.admin)
        payload = self._payload()
        del payload['date_of_birth']
        response = self.client.post(self.url, payload, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(first_name='Juan', role=Roles.PLAYER).exists())
        self.assertFalse(PlayerProfile.objects.exists())

    @patch('academy.view_administration.provision_player', side_effect=_fake_provision_player)
    def test_blank_name_is_rejected(self, _mock):
        self.client.force_authenticate(self.admin)
        response = self.client.post(self.url, self._payload(first_name=''), format='json')
        self.assertEqual(response.status_code, 400)

    def test_non_admin_denied(self):
        self.client.force_authenticate(self.coach)
        response = self.client.post(self.url, self._payload(), format='json')
        self.assertEqual(response.status_code, 403)

    def test_real_service_creates_no_firebase_player_identity(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(self.url, self._payload(), format='json')

        self.assertEqual(response.status_code, 201, response.data)
        player = User.objects.get(first_name='Juan', role=Roles.PLAYER)
        self.assertEqual(player.email, '')
        self.assertIsNone(player.firebase_uid)
        self.assertFalse(player.has_usable_password())


class AdminSiteRegistrationTests(APITestCase):
    """The Academy admin index is trimmed to Academic Eligibility, Disputes,
    and Injury records only — Attendances/Device tokens/Training
    sessions/the full Player profiles admin are hidden (players are created
    via the console's Add Player flow, not admin)."""

    def test_only_the_intended_models_are_registered(self):
        from django.contrib import admin as django_admin

        registered = set(django_admin.site._registry.keys())
        self.assertIn(PlayerEligibility, registered)
        self.assertIn(EligibilityHistory, registered)
        self.assertIn(Dispute, registered)
        self.assertIn(InjuryRecord, registered)
        self.assertNotIn(Attendance, registered)
        self.assertNotIn(DeviceToken, registered)
        self.assertNotIn(TrainingSession, registered)
        self.assertNotIn(PlayerProfile, registered)


class SessionConfirmationTests(APITestCase):
    """Player RSVPs: the player POSTs their own confirmation, it persists and is
    upserted on (player, session), and reads are object-scoped like attendance.
    This is the persistence the in-memory mock never gave — a confirmation now
    survives logout/restart and is readable by the coach.
    """

    def setUp(self):
        self.player = make_player('rsvp@footpathcebu.test')
        self.guardian = make_user(Roles.GUARDIAN)
        GuardianLink.objects.create(guardian=self.guardian, player=self.player)
        self.other = make_player('other-rsvp@footpathcebu.test')
        self.session = TrainingSession.objects.create(
            title='Evening Training',
            date=date.today(),
            age_tiers=[AgeTier.DEVELOPMENT],
            focus=SessionFocus.TECHNICAL,
            club=self.player.club,
        )

    def _url(self, player_id=None):
        base = reverse('session-confirmations')
        return f'{base}?player={player_id}' if player_id else base

    def test_player_confirms_and_it_persists(self):
        self.client.force_authenticate(self.player)
        resp = self.client.post(
            self._url(),
            {'sessionId': str(self.session.id), 'status': 'CONFIRMED'},
            format='json',
        )
        self.assertEqual(resp.status_code, 201)
        # Persisted server-side, and readable back on a fresh request.
        self.assertEqual(SessionConfirmation.objects.count(), 1)
        rows = self.client.get(self._url(self.player.id)).data
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['status'], 'CONFIRMED')

    def test_reconfirming_upserts_the_same_row(self):
        self.client.force_authenticate(self.player)
        body = {'sessionId': str(self.session.id), 'status': 'CONFIRMED'}
        self.client.post(self._url(), body, format='json')
        # Flip to declined — the same (player, session) row updates in place.
        updated = self.client.post(
            self._url(),
            {'sessionId': str(self.session.id), 'status': 'DECLINED'},
            format='json',
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(SessionConfirmation.objects.count(), 1)
        row = SessionConfirmation.objects.get()
        self.assertEqual(row.status, ConfirmationStatus.DECLINED)

    def test_player_cannot_confirm_a_future_session(self):
        future = TrainingSession.objects.create(
            title='Future Training',
            date=date.today() + timedelta(days=1),
            age_tiers=[AgeTier.DEVELOPMENT],
            focus=SessionFocus.TECHNICAL,
            club=self.player.club,
        )
        self.client.force_authenticate(self.player)
        resp = self.client.post(
            self._url(),
            {'sessionId': str(future.id), 'status': 'CONFIRMED'},
            format='json',
        )
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(SessionConfirmation.objects.filter(session=future).exists())

    def test_json_matches_flutter_contract(self):
        SessionConfirmation.objects.create(
            player=self.player,
            session=self.session,
            status=ConfirmationStatus.CONFIRMED,
        )
        self.client.force_authenticate(self.player)
        row = self.client.get(self._url(self.player.id)).data[0]
        self.assertEqual(
            set(row.keys()),
            {'sessionId', 'playerId', 'status', 'respondedAt'},
        )
        self.assertEqual(row['playerId'], str(self.player.id))
        self.assertEqual(row['sessionId'], str(self.session.id))

    def test_only_players_can_confirm(self):
        body = {'sessionId': str(self.session.id), 'status': 'CONFIRMED'}
        for role in (Roles.COACH, Roles.GUARDIAN):
            self.client.force_authenticate(make_user(role, f'{role}@rsvp.test'))
            resp = self.client.post(self._url(), body, format='json')
            self.assertEqual(resp.status_code, 403, role)
        self.assertFalse(SessionConfirmation.objects.exists())

    def test_guardian_reads_linked_child_but_not_others(self):
        SessionConfirmation.objects.create(
            player=self.player,
            session=self.session,
            status=ConfirmationStatus.CONFIRMED,
        )
        self.client.force_authenticate(self.guardian)
        self.assertEqual(
            self.client.get(self._url(self.player.id)).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(self._url(self.other.id)).status_code,
            403,
        )

    def test_coach_can_read_any_player(self):
        self.client.force_authenticate(make_user(Roles.COACH))
        self.assertEqual(
            self.client.get(self._url(self.player.id)).status_code,
            200,
        )

    def test_unknown_status_is_rejected(self):
        self.client.force_authenticate(self.player)
        resp = self.client.post(
            self._url(),
            {'sessionId': str(self.session.id), 'status': 'MAYBE'},
            format='json',
        )
        self.assertEqual(resp.status_code, 400)


def _club_user(club, role, email):
    user = make_user(role, email)
    user.club = club
    user.save(update_fields=['club'])
    return user


def _club_player(club, email, tier=AgeTier.DEVELOPMENT):
    user = make_player(email, tier=tier)
    user.club = club
    user.save(update_fields=['club'])
    return user


class SessionTenancyTests(APITestCase):
    """Training sessions are partitioned by club: a coach only sees and creates
    within their own club, players only RSVP to their club's sessions, and a new
    session's push never reaches another club's players."""

    def setUp(self):
        self.club_a = Club.objects.create(name='Club A', slug='club-a')
        self.club_b = Club.objects.create(name='Club B', slug='club-b')
        self.coach_a = _club_user(self.club_a, Roles.COACH, 'coach-a@t.test')
        self.session_a = TrainingSession.objects.create(
            title='A Session',
            date=date.today(),
            age_tiers=[AgeTier.DEVELOPMENT],
            focus=SessionFocus.TECHNICAL,
            club=self.club_a,
        )
        self.session_b = TrainingSession.objects.create(
            title='B Session',
            date=date.today(),
            age_tiers=[AgeTier.DEVELOPMENT],
            focus=SessionFocus.TECHNICAL,
            club=self.club_b,
        )

    def test_coach_lists_only_own_club_sessions(self):
        self.client.force_authenticate(self.coach_a)
        data = self.client.get(reverse('training-sessions')).data
        self.assertEqual({s['title'] for s in data}, {'A Session'})

    def test_admin_lists_every_clubs_sessions(self):
        self.client.force_authenticate(make_user(Roles.ADMIN, 'admin@t.test'))
        data = self.client.get(reverse('training-sessions')).data
        self.assertEqual(len(data), 2)

    @patch('academy.view_training.notify_session_scheduled')
    def test_created_session_is_stamped_with_coach_club(self, _mock_notify):
        self.client.force_authenticate(self.coach_a)
        resp = self.client.post(
            reverse('training-sessions'),
            {
                'title': 'Fresh',
                'date': str(date.today() + timedelta(days=1)),
                'ageTiers': ['DEVELOPMENT'],
                'focus': 'TECHNICAL',
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(TrainingSession.objects.get(title='Fresh').club, self.club_a)

    def test_coach_cannot_view_other_club_rollcall(self):
        self.client.force_authenticate(self.coach_a)
        url = reverse('attendance-session', args=[self.session_b.id])
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_coach_cannot_record_attendance_for_other_club_session(self):
        self.client.force_authenticate(self.coach_a)
        url = reverse('attendance-session', args=[self.session_b.id])
        resp = self.client.post(url, {'records': []}, format='json')
        self.assertEqual(resp.status_code, 403)

    def test_player_cannot_rsvp_to_other_club_session(self):
        player_a = _club_player(self.club_a, 'pa@t.test')
        self.client.force_authenticate(player_a)
        resp = self.client.post(
            reverse('session-confirmations'),
            {'sessionId': str(self.session_b.id), 'status': 'CONFIRMED'},
            format='json',
        )
        self.assertEqual(resp.status_code, 403)
        self.assertFalse(SessionConfirmation.objects.exists())

    def test_session_push_targets_only_its_own_club(self):
        player_a = _club_player(self.club_a, 'push-a@t.test')
        player_b = _club_player(self.club_b, 'push-b@t.test')
        recipients = _recipients_for_session(self.session_a)
        self.assertIn(player_a.id, recipients)
        self.assertNotIn(player_b.id, recipients)
        self.assertFalse(SessionConfirmation.objects.exists())
