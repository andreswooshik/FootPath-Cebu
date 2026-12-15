from datetime import date, timedelta
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import Club, GuardianLink, Roles, User
from test_uploads import jpeg_bytes, pdf_bytes

from .models import (
    AgeTier,
    AuditLog,
    FootballMatch,
    InjuryAttachment,
    InjuryRecord,
    InjuryReportStatus,
    InjuryStatus,
    InjuryStatusUpdateRequest,
    InjuryUpdateReviewStatus,
    PlayerProfile,
)
from .pin_service import set_pin
from .player_unlock import issue_player_unlock


def _club(name):
    return Club.objects.create(
        name=name,
        slug=name.lower().replace(' ', '-'),
        is_school_affiliated=False,
    )


def _user(email, role, club):
    return User.objects.create(
        username=email,
        email=email,
        firebase_uid=f'uid-{email}',
        role=role,
        club=club,
    )


def _player(email, club):
    player = _user(email, Roles.PLAYER, club)
    PlayerProfile.objects.create(
        user=player,
        age=15,
        class_year='Class of 2028',
        age_tier=AgeTier.DEVELOPMENT,
    )
    return player


class InjuryConfirmationWorkflowTests(APITestCase):
    def setUp(self):
        self.club = _club('Care Team FC')
        self.other_club = _club('Other Care FC')
        self.player = _player('player@care.test', self.club)
        self.other_player = _player('other-player@care.test', self.other_club)
        self.guardian = _user('guardian@care.test', Roles.GUARDIAN, self.club)
        GuardianLink.objects.create(
            guardian=self.guardian,
            player=self.player,
        )
        self.coach = _user('coach@care.test', Roles.COACH, self.club)
        self.other_coach = _user('other-coach@care.test', Roles.COACH, self.other_club)
        self.coordinator = _user('coordinator@care.test', Roles.COORDINATOR, self.club)
        self.other_coordinator = _user(
            'other-coordinator@care.test',
            Roles.COORDINATOR,
            self.other_club,
        )

    def _payload(self, **overrides):
        payload = {
            'playerId': str(self.player.id),
            'description': 'Sprained ankle',
            'bodyPart': 'Left ankle',
            'status': 'RECOVERED',
            'occurredOn': str(date.today() - timedelta(days=2)),
            'resolvedOn': str(date.today()),
            'notes': 'Pain after landing.',
        }
        payload.update(overrides)
        return payload

    def _report(self, reporter=None, **overrides):
        reporter = reporter or self.player
        self.client.force_authenticate(reporter)
        response = self.client.post(
            reverse('injuries'),
            self._payload(**overrides),
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.data)
        return InjuryRecord.objects.get(pk=response.data['id'])

    def _confirm(self, record):
        self.client.force_authenticate(self.coordinator)
        response = self.client.post(
            reverse('injury-review', args=[record.id]),
            {'action': 'CONFIRM'},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        record.refresh_from_db()
        return record

    def _attach(self, data=None, kind='application/pdf'):
        upload = SimpleUploadedFile(
            'private-certificate.pdf', data or pdf_bytes(), content_type=kind
        )
        return self.client.post(
            reverse('injuries'), self._payload(attachment=upload), format='multipart'
        )

    def test_private_certificate_is_retrieved_separately_with_report_permissions(self):
        self.client.force_authenticate(self.player)
        response = self._attach()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['attachmentType'], 'application/pdf')
        self.assertTrue(response.data['canManageAttachment'])
        self.assertNotIn('private-certificate', str(response.data))
        self.assertNotIn('attachment', response.data)
        pk = response.data['id']
        url = reverse('injury-attachment', args=[pk])
        self.client.force_authenticate(self.coordinator)
        self.assertFalse(self.client.get(reverse('injuries')).data[0]['canManageAttachment'])
        download = self.client.get(url)
        self.assertEqual(download.status_code, 200)
        self.assertTrue(download.content.startswith(b'%PDF-'))
        self.assertEqual(download['Content-Type'], 'application/pdf')
        self.assertIn('no-store', download['Cache-Control'])
        for outsider in (self.other_coordinator, self.other_coach, self.other_player):
            self.client.force_authenticate(outsider)
            self.assertEqual(self.client.get(url).status_code, 403)
        set_pin(self.player, '5927')
        self.client.force_authenticate(self.guardian)
        self.assertEqual(self.client.get(url).status_code, 403)
        token = issue_player_unlock(self.guardian.id, self.player.id)
        self.assertEqual(self.client.get(url, HTTP_X_PLAYER_UNLOCK=token).status_code, 200)

    def test_image_dimension_error_is_a_field_error(self):
        from PIL import Image

        self.client.force_authenticate(self.player)
        with patch('config.upload_security.Image.open', side_effect=Image.DecompressionBombError):
            response = self._attach(jpeg_bytes(), 'image/jpeg')
        self.assertEqual(response.status_code, 400)
        self.assertIn('attachment', response.data)
        self.assertFalse(InjuryRecord.objects.exists())

    def test_png_survives_failed_certificate_replacement(self):
        from io import BytesIO

        from PIL import Image

        self.client.force_authenticate(self.player)
        output = BytesIO()
        Image.new('RGB', (4, 4)).save(output, format='PNG')
        report = self._attach(output.getvalue(), 'image/png')
        self.assertEqual(report.status_code, 201)
        pk = report.data['id']
        url = reverse('injury-attachment', args=[pk])
        original = self.client.get(url)
        self.assertEqual(original['Content-Type'], 'image/png')
        certificate = SimpleUploadedFile('cert.pdf', pdf_bytes(), 'application/pdf')
        with patch('academy.view_injuries.AuditLog.record', side_effect=RuntimeError('audit')):
            with self.assertRaises(RuntimeError):
                self.client.put(
                    reverse('injury-detail', args=[pk]),
                    {'attachment': certificate},
                    format='multipart',
                )
        self.assertEqual(self.client.get(url).content, original.content)

    def test_only_pending_reporter_changes_attachment_and_edits_preserve_it(self):
        self.client.force_authenticate(self.coach)
        pk = self._attach().data['id']
        url = reverse('injury-detail', args=[pk])
        download = reverse('injury-attachment', args=[pk])
        self.client.force_authenticate(self.coordinator)
        self.assertEqual(
            self.client.put(url, {'removeAttachment': True}, format='json').status_code, 400
        )
        edited = self.client.put(url, {'notes': 'Reviewed'}, format='json')
        self.assertEqual(edited.data['attachmentType'], 'application/pdf')
        self.client.force_authenticate(self.coach)
        image = SimpleUploadedFile('photo.jpg', jpeg_bytes(), content_type='image/jpeg')
        result = self.client.put(url, {'attachment': image}, format='multipart')
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data['attachmentType'], 'image/jpeg')
        self.assertEqual(self.client.get(download)['Content-Type'], 'image/jpeg')
        removed = self.client.put(url, {'removeAttachment': True}, format='json')
        self.assertIsNone(removed.data['attachmentType'])
        self.assertEqual(self.client.get(download).status_code, 404)
        self.assertFalse(InjuryAttachment.objects.exists())

    def test_confirmed_attachment_is_locked_even_for_reporting_coordinator(self):
        self.client.force_authenticate(self.coordinator)
        pk = self._attach().data['id']
        self._confirm(InjuryRecord.objects.get(pk=pk))
        url = reverse('injury-detail', args=[pk])
        self.assertFalse(self.client.get(url).data['canManageAttachment'])
        result = self.client.put(url, {'removeAttachment': True}, format='json')
        self.assertEqual(result.status_code, 400)
        self.assertTrue(InjuryAttachment.objects.exists())

    def test_rejected_attachment_hidden_from_nonreporting_coach(self):
        self.client.force_authenticate(self.player)
        pk = self._attach().data['id']
        InjuryRecord.objects.filter(pk=pk).update(review_status=InjuryReportStatus.REJECTED)
        url = reverse('injury-attachment', args=[pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.force_authenticate(self.coach)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_invalid_or_multiple_uploads_leave_no_report(self):
        self.client.force_authenticate(self.player)
        for data, kind in [(b'not a photo', 'image/png'), (b'invalid', 'text/plain')]:
            result = self._attach(data, kind)
            self.assertEqual(result.status_code, 400)
            self.assertIn('attachment', result.data)
        uploads = [SimpleUploadedFile('file.pdf', pdf_bytes(), 'application/pdf') for _ in range(2)]
        result = self.client.post(
            reverse('injuries'), self._payload(attachment=uploads), format='multipart'
        )
        self.assertEqual(result.status_code, 400)
        self.assertFalse(InjuryRecord.objects.exists())

    def test_large_upload_is_sanitized_and_withdrawing_removes_attachment(self):
        self.client.force_authenticate(self.guardian)
        limit = 50 * 1024 * 1024
        response = self._attach(jpeg_bytes().ljust(limit, b' '), 'image/jpeg')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertLess(len(InjuryAttachment.objects.get().content), 1024)
        url = reverse('injury-detail', args=[response.data['id']])
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertFalse(InjuryAttachment.objects.exists())
        response = self._attach(jpeg_bytes().ljust(limit + 1, b' '), 'image/jpeg')
        self.assertEqual(response.status_code, 400)
        self.assertIn('50 MB', str(response.data))
        self.assertFalse(InjuryRecord.objects.exists())

    def test_review_rolls_back_when_audit_write_fails(self):
        record = self._report()
        self.client.force_authenticate(self.coordinator)
        with patch(
            'academy.injury_service.AuditLog.record', side_effect=RuntimeError('audit unavailable')
        ):
            with self.assertRaises(RuntimeError):
                self.client.post(
                    reverse('injury-review', args=[record.id]), {'action': 'CONFIRM'}, format='json'
                )
        record.refresh_from_db()
        self.assertEqual(record.review_status, InjuryReportStatus.PENDING)
        self.assertIsNone(record.reviewed_at)

    def test_archive_rolls_back_when_audit_write_fails(self):
        record = self._confirm(self._report())
        record.status = InjuryStatus.RECOVERED
        record.save(update_fields=['status'])
        with patch(
            'academy.injury_service.AuditLog.record', side_effect=RuntimeError('audit unavailable')
        ):
            with self.assertRaises(RuntimeError):
                self.client.post(reverse('injury-archive', args=[record.id]), {}, format='json')
        record.refresh_from_db()
        self.assertEqual(record.review_status, InjuryReportStatus.CONFIRMED)
        self.assertIsNone(record.archived_at)

    def test_report_rolls_back_when_audit_write_fails(self):
        self.client.force_authenticate(self.player)
        with patch(
            'academy.view_injuries.AuditLog.record', side_effect=RuntimeError('audit unavailable')
        ):
            with self.assertRaises(RuntimeError):
                self.client.post(reverse('injuries'), self._payload(), format='json')
        self.assertFalse(InjuryRecord.objects.exists())

    def test_status_request_rolls_back_when_audit_write_fails(self):
        record = self._confirm(self._report())
        self.client.force_authenticate(self.player)
        with patch(
            'academy.injury_service.AuditLog.record', side_effect=RuntimeError('audit unavailable')
        ):
            with self.assertRaises(RuntimeError):
                self.client.post(
                    reverse('injury-status-updates', args=[record.id]),
                    {'proposedStatus': 'RECOVERING'},
                    format='json',
                )
        self.assertFalse(record.status_update_requests.exists())

    def test_status_review_rolls_back_both_rows_when_audit_write_fails(self):
        record = self._confirm(self._report())
        update = InjuryStatusUpdateRequest.objects.create(
            injury=record,
            submitted_by=self.player,
            proposed_status=InjuryStatus.RECOVERED,
            proposed_resolved_on=date.today(),
        )
        with patch(
            'academy.injury_service.AuditLog.record', side_effect=RuntimeError('audit unavailable')
        ):
            with self.assertRaises(RuntimeError):
                self.client.post(
                    reverse('injury-status-update-review', args=[record.id, update.id]),
                    {'action': 'APPROVE'},
                    format='json',
                )
        record.refresh_from_db()
        update.refresh_from_db()
        self.assertEqual(record.status, InjuryStatus.ACTIVE)
        self.assertIsNone(record.resolved_on)
        self.assertEqual(update.review_status, InjuryUpdateReviewStatus.PENDING)
        self.assertIsNone(update.reviewed_at)

    def _performance_payload(self, **overrides):
        payload = {
            'position': 'CM',
            'starter': True,
            'minutesPlayed': 70,
            'goals': 0,
            'assists': 1,
            'shots': 1,
            'shotsOnTarget': 0,
            'passesAttempted': 30,
            'passesCompleted': 24,
            'tackles': 2,
            'interceptions': 1,
            'yellowCards': 0,
            'redCards': 0,
            'saves': 0,
            'goalsConceded': 0,
            'cleanSheet': False,
        }
        payload.update(overrides)
        return payload

    def test_care_team_roles_can_report_and_new_reports_are_pending_active(self):
        for reporter in (
            self.player,
            self.guardian,
            self.coach,
            self.coordinator,
        ):
            record = self._report(reporter=reporter)
            self.assertEqual(record.reported_by, reporter)
            self.assertEqual(record.review_status, InjuryReportStatus.PENDING)
            self.assertEqual(record.status, InjuryStatus.ACTIVE)
            self.assertIsNone(record.resolved_on)

    def test_pending_reporter_and_coordinator_manage_but_other_care_member_cannot(self):
        record = self._report(reporter=self.player)
        detail = reverse('injury-detail', args=[record.id])

        self.client.force_authenticate(self.coach)
        self.assertEqual(
            self.client.put(detail, {'description': 'Coach edit'}, format='json').status_code,
            403,
        )

        self.client.force_authenticate(self.player)
        response = self.client.put(
            detail,
            {'description': 'Updated ankle report'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)

        self.client.force_authenticate(self.coordinator)
        response = self.client.delete(detail)
        self.assertEqual(response.status_code, 204)
        self.assertFalse(InjuryRecord.objects.filter(pk=record.pk).exists())

    def test_coordinator_confirms_and_confirmed_report_is_coordinator_owned(self):
        record = self._confirm(self._report())
        self.assertEqual(record.reviewed_by, self.coordinator)
        self.assertIsNotNone(record.reviewed_at)

        detail = reverse('injury-detail', args=[record.id])
        self.client.force_authenticate(self.player)
        self.assertEqual(
            self.client.put(
                detail, {'description': 'Player correction'}, format='json'
            ).status_code,
            403,
        )
        self.assertEqual(self.client.delete(detail).status_code, 403)

        self.client.force_authenticate(self.coordinator)
        response = self.client.put(
            detail,
            {'notes': 'Confirmed care-team restriction.'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['notes'], 'Confirmed care-team restriction.')

    def test_rejection_requires_reason_and_is_visible_only_to_reporter_coordinator(self):
        record = self._report(reporter=self.coach)
        review_url = reverse('injury-review', args=[record.id])
        self.client.force_authenticate(self.coordinator)
        self.assertEqual(
            self.client.post(review_url, {'action': 'REJECT'}, format='json').status_code,
            400,
        )
        response = self.client.post(
            review_url,
            {'action': 'REJECT', 'rejectionReason': 'Duplicate report.'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)

        same_club_coach = _user('second-coach@care.test', Roles.COACH, self.club)
        self.client.force_authenticate(same_club_coach)
        self.assertEqual(len(self.client.get(reverse('injuries')).data), 0)
        self.client.force_authenticate(self.coach)
        self.assertEqual(len(self.client.get(reverse('injuries')).data), 1)
        self.client.force_authenticate(self.coordinator)
        self.assertEqual(len(self.client.get(reverse('injuries')).data), 1)

    def test_care_team_requests_recovery_and_coordinator_approves(self):
        record = self._confirm(self._report())
        self.client.force_authenticate(self.coordinator)
        self.assertFalse(
            self.client.get(reverse('injury-detail', args=[record.id])).data[
                'canRequestStatusUpdate'
            ]
        )
        self.client.force_authenticate(self.guardian)
        self.assertTrue(
            self.client.get(f'{reverse("injuries")}?player={self.player.id}').data[0][
                'canRequestStatusUpdate'
            ]
        )
        response = self.client.post(
            reverse('injury-status-updates', args=[record.id]),
            {
                'proposedStatus': 'RECOVERED',
                'proposedResolvedOn': str(date.today()),
                'notes': 'Full movement restored.',
            },
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.data)
        update = InjuryStatusUpdateRequest.objects.get(pk=response.data['id'])
        self.assertEqual(update.review_status, InjuryUpdateReviewStatus.PENDING)

        self.client.force_authenticate(self.coordinator)
        response = self.client.post(
            reverse(
                'injury-status-update-review',
                args=[record.id, update.id],
            ),
            {'action': 'APPROVE'},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        record.refresh_from_db()
        update.refresh_from_db()
        self.assertEqual(record.status, InjuryStatus.RECOVERED)
        self.assertEqual(record.resolved_on, date.today())
        self.assertEqual(update.review_status, InjuryUpdateReviewStatus.APPROVED)

    def test_only_one_pending_recovery_update_and_rejection_needs_reason(self):
        record = self._confirm(self._report())
        self.client.force_authenticate(self.coach)
        url = reverse('injury-status-updates', args=[record.id])
        first = self.client.post(
            url,
            {'proposedStatus': 'RECOVERING', 'notes': 'Light activity.'},
            format='json',
        )
        self.assertEqual(first.status_code, 201)
        self.assertEqual(
            self.client.post(url, {'proposedStatus': 'RECOVERING'}, format='json').status_code,
            400,
        )

        self.client.force_authenticate(self.coordinator)
        review_url = reverse(
            'injury-status-update-review',
            args=[record.id, first.data['id']],
        )
        self.assertEqual(
            self.client.post(review_url, {'action': 'REJECT'}, format='json').status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                review_url,
                {'action': 'REJECT', 'rejectionReason': 'Needs assessment.'},
                format='json',
            ).status_code,
            200,
        )

    def test_cross_club_accounts_cannot_view_report_or_review_it(self):
        record = self._report()
        self.client.force_authenticate(self.other_coach)
        self.assertEqual(len(self.client.get(reverse('injuries')).data), 0)
        self.assertEqual(
            self.client.get(reverse('injury-detail', args=[record.id])).status_code,
            403,
        )
        self.client.force_authenticate(self.other_coordinator)
        self.assertEqual(
            self.client.post(
                reverse('injury-review', args=[record.id]),
                {'action': 'CONFIRM'},
                format='json',
            ).status_code,
            403,
        )

    def test_confirmed_report_archives_without_deleting_history(self):
        record = self._confirm(self._report())
        archive_url = reverse('injury-archive', args=[record.id])
        self.assertEqual(self.client.post(archive_url).status_code, 400)
        response = self.client.put(
            reverse('injury-detail', args=[record.id]),
            {
                'status': 'RECOVERED',
                'resolvedOn': str(date.today()),
            },
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        response = self.client.post(archive_url)
        self.assertEqual(response.status_code, 200)
        record.refresh_from_db()
        self.assertEqual(record.review_status, InjuryReportStatus.ARCHIVED)
        self.assertIsNotNone(record.archived_at)
        self.assertEqual(len(self.client.get(reverse('injuries')).data), 0)
        self.assertEqual(
            len(self.client.get(f'{reverse("injuries")}?includeArchived=true').data),
            1,
        )

    def test_active_confirmed_injury_requires_audited_match_override(self):
        record = self._confirm(self._report())
        match = FootballMatch.objects.create(
            club=self.club,
            opponent='Cebu United',
            played_on=date.today(),
            venue='HOME',
            our_score=1,
            opponent_score=0,
            created_by=self.coordinator,
        )
        url = reverse(
            'match-performance-detail',
            args=[match.id, self.player.id],
        )
        roster = self.client.get(reverse('match-roster', args=[match.id]))
        self.assertEqual(roster.status_code, 200)
        self.assertEqual(roster.data[0]['activeInjuryStatus'], 'ACTIVE')
        response = self.client.put(url, self._performance_payload(), format='json')
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'ACTIVE_INJURY_WARNING')

        response = self.client.put(
            url,
            self._performance_payload(injuryOverrideAcknowledged=True),
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(
            AuditLog.objects.filter(
                action='match.injury_override',
                target=f'{match.id}:{self.player.id}',
            ).exists()
        )
        self.assertEqual(record.status, InjuryStatus.ACTIVE)

    def test_reportable_player_selector_is_minimal_and_club_scoped(self):
        self.client.force_authenticate(self.coordinator)
        response = self.client.get(reverse('injury-reportable-players'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(set(response.data[0]), {'id', 'name', 'ageTier'})
