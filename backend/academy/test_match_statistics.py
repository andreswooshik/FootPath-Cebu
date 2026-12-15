"""Match performance API contract, calculations, and tenant security tests."""

from datetime import date, timedelta
from unittest.mock import patch

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import Club, GuardianLink, Roles, User

from .models import (
    AgeTier,
    Eligibility,
    FootballMatch,
    PlayerMatchPerformance,
    PlayerProfile,
    TournamentFixture,
    TournamentSchedule,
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
    user = _user(email, Roles.PLAYER, club)
    PlayerProfile.objects.create(
        user=user,
        age=15,
        class_year='Class of 2028',
        age_tier=AgeTier.DEVELOPMENT,
        position='CM',
        eligibility=Eligibility.ELIGIBLE,
    )
    return user


class MatchPerformanceApiTests(APITestCase):
    def setUp(self):
        self.club_a = _club('Match Club A')
        self.club_b = _club('Match Club B')
        self.coordinator_a = _user('coordinator-a@match.test', Roles.COORDINATOR, self.club_a)
        self.coordinator_b = _user('coordinator-b@match.test', Roles.COORDINATOR, self.club_b)
        self.coach_a = _user('coach-a@match.test', Roles.COACH, self.club_a)
        self.coach_b = _user('coach-b@match.test', Roles.COACH, self.club_b)
        self.admin = _user('admin@match.test', Roles.ADMIN, None)
        self.player_a = _player('player-a@match.test', self.club_a)
        self.player_b = _player('player-b@match.test', self.club_b)
        self.match_a = FootballMatch.objects.create(
            club=self.club_a,
            opponent='Cebu United',
            competition='Youth League',
            played_on=date.today() - timedelta(days=2),
            venue='HOME',
            our_score=3,
            opponent_score=1,
            created_by=self.coordinator_a,
        )

    def _match_payload(self, **overrides):
        payload = {
            'opponent': 'Mandaue FC',
            'competition': 'Youth League',
            'playedOn': str(date.today()),
            'venue': 'AWAY',
            'ourScore': 2,
            'opponentScore': 2,
        }
        payload.update(overrides)
        return payload

    def _performance_payload(self, **overrides):
        payload = {
            'position': 'CM',
            'starter': True,
            'minutesPlayed': 80,
            'goals': 1,
            'assists': 2,
            'shots': 4,
            'shotsOnTarget': 3,
            'passesAttempted': 40,
            'passesCompleted': 32,
            'tackles': 3,
            'interceptions': 2,
            'yellowCards': 1,
            'redCards': 0,
            'saves': 0,
            'goalsConceded': 0,
            'cleanSheet': False,
        }
        payload.update(overrides)
        return payload

    def _performance_url(self, match=None, player=None):
        return reverse(
            'match-performance-detail',
            args=[
                (match or self.match_a).id,
                (player or self.player_a).id,
            ],
        )

    def test_audit_failure_rolls_back_match_and_statistics(self):
        self.client.force_authenticate(self.coordinator_a)
        with patch('academy.view_matches.AuditLog.record', side_effect=RuntimeError('audit')):
            with self.assertRaises(RuntimeError):
                self.client.post(reverse('football-matches'), self._match_payload(), format='json')
            with self.assertRaises(RuntimeError):
                self.client.put(self._performance_url(), self._performance_payload(), format='json')
        self.assertEqual(FootballMatch.objects.count(), 1)
        self.assertFalse(PlayerMatchPerformance.objects.exists())

    def test_score_edits_respect_recorded_statistics_and_removal(self):
        self.client.force_authenticate(self.coordinator_a)
        detail = reverse('football-match-detail', args=[self.match_a.pk])
        self.assertEqual(self.client.get(detail).status_code, 200)
        response = self.client.put(
            self._performance_url(), self._performance_payload(), format='json'
        )
        self.assertEqual(response.status_code, 201)
        rows = self.client.get(reverse('match-performances', args=[self.match_a.pk]))
        self.assertEqual(rows.data[0]['playerId'], str(self.player_a.pk))
        self.assertEqual(self.client.put(detail, {'ourScore': 0}, format='json').status_code, 400)
        self.match_a.refresh_from_db()
        self.assertEqual(self.match_a.our_score, 3)
        self.client.force_authenticate(self.coach_a)
        rating = reverse('match-performance-rating', args=[self.match_a.pk, self.player_a.pk])
        self.assertEqual(
            self.client.put(rating, {'coachRating': 8}, format='json').status_code, 200
        )
        self.assertEqual(self.client.delete(rating).status_code, 204)
        self.client.force_authenticate(self.coordinator_a)
        self.assertEqual(self.client.delete(self._performance_url()).status_code, 204)
        self.assertEqual(self.client.put(detail, {'ourScore': 0}, format='json').status_code, 200)

    def test_coordinator_creates_match_stamped_to_own_club(self):
        self.client.force_authenticate(self.coordinator_a)
        response = self.client.post(
            reverse('football-matches'),
            self._match_payload(),
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        created = FootballMatch.objects.get(pk=response.data['id'])
        self.assertEqual(created.club, self.club_a)
        self.assertEqual(created.created_by, self.coordinator_a)

    def test_match_list_and_detail_are_club_scoped(self):
        FootballMatch.objects.create(
            club=self.club_b,
            opponent='Hidden Rival',
            played_on=date.today(),
            our_score=1,
            opponent_score=0,
            created_by=self.coordinator_b,
        )
        self.client.force_authenticate(self.coordinator_a)
        response = self.client.get(reverse('football-matches'))
        self.assertEqual(
            {row['opponent'] for row in response.data},
            {'Cebu United'},
        )

    def test_non_coordinator_cannot_create_match(self):
        self.client.force_authenticate(self.coach_a)
        response = self.client.post(
            reverse('football-matches'),
            self._match_payload(),
            format='json',
        )
        self.assertEqual(response.status_code, 403)

    def test_admin_reads_all_matches_but_does_not_create_them(self):
        FootballMatch.objects.create(
            club=self.club_b,
            opponent='Club B Rival',
            played_on=date.today(),
            our_score=2,
            opponent_score=0,
            created_by=self.coordinator_b,
        )
        self.client.force_authenticate(self.admin)
        self.assertEqual(len(self.client.get(reverse('football-matches')).data), 2)
        response = self.client.post(
            reverse('football-matches'),
            self._match_payload(),
            format='json',
        )
        self.assertEqual(response.status_code, 403)

    def test_future_match_is_rejected(self):
        self.client.force_authenticate(self.coordinator_a)
        response = self.client.post(
            reverse('football-matches'),
            self._match_payload(
                playedOn=str(date.today() + timedelta(days=1)),
            ),
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_coordinator_records_statistics_then_coach_rates(self):
        self.client.force_authenticate(self.coordinator_a)
        first = self.client.put(self._performance_url(), self._performance_payload(), format='json')
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.data['ratingStatus'], 'AWAITING_RATING')
        self.assertIsNone(first.data['coachRating'])

        second = self.client.put(
            self._performance_url(),
            self._performance_payload(goals=2),
            format='json',
        )
        self.assertEqual(second.status_code, 200)
        self.assertEqual(PlayerMatchPerformance.objects.count(), 1)
        self.assertEqual(PlayerMatchPerformance.objects.get().goals, 2)

        self.client.force_authenticate(self.coach_a)
        rated = self.client.put(
            reverse(
                'match-performance-rating',
                args=[self.match_a.id, self.player_a.id],
            ),
            {'coachRating': 9.0, 'notes': 'Controlled midfield.'},
            format='json',
        )
        self.assertEqual(rated.status_code, 200)
        self.assertEqual(rated.data['coachRating'], 9.0)
        performance = PlayerMatchPerformance.objects.get()
        self.assertEqual(performance.rated_by, self.coach_a)
        self.assertIsNotNone(performance.rated_at)

    def test_coordinator_cannot_record_other_clubs_player_or_match(self):
        self.client.force_authenticate(self.coordinator_a)
        other_player = self.client.put(
            self._performance_url(player=self.player_b),
            self._performance_payload(),
            format='json',
        )
        self.assertEqual(other_player.status_code, 404)

        self.client.force_authenticate(self.coordinator_b)
        other_match = self.client.put(
            self._performance_url(), self._performance_payload(), format='json'
        )
        self.assertEqual(other_match.status_code, 404)

    def test_impossible_statistics_are_rejected(self):
        self.client.force_authenticate(self.coordinator_a)
        response = self.client.put(
            self._performance_url(),
            self._performance_payload(
                shots=2,
                shotsOnTarget=3,
                passesAttempted=10,
                passesCompleted=11,
            ),
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(PlayerMatchPerformance.objects.exists())

    def test_player_goal_totals_cannot_exceed_team_score(self):
        teammate = _player('teammate@match.test', self.club_a)
        self.client.force_authenticate(self.coordinator_a)
        first = self.client.put(
            self._performance_url(),
            self._performance_payload(goals=2, shots=3, shotsOnTarget=2),
            format='json',
        )
        self.assertEqual(first.status_code, 201)
        second = self.client.put(
            self._performance_url(player=teammate),
            self._performance_payload(goals=2, shots=3, shotsOnTarget=2),
            format='json',
        )
        self.assertEqual(second.status_code, 400)
        self.assertEqual(PlayerMatchPerformance.objects.count(), 1)

    def test_goalkeeper_fields_require_goalkeeper_position(self):
        self.client.force_authenticate(self.coordinator_a)
        response = self.client.put(
            self._performance_url(),
            self._performance_payload(position='CM', saves=3),
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_scheduled_fixture_rejects_the_non_atomic_match_endpoint(self):
        schedule = TournamentSchedule.objects.create(
            club=self.club_a,
            title='One Day Cup',
            document_path='local/cup.pdf',
            uploaded_by=self.coordinator_a,
        )
        fixture = TournamentFixture.objects.create(
            schedule=schedule,
            stage='Semi-final',
            opponent='TBD',
            kickoff_at=timezone.now() - timedelta(hours=2),
            venue='NEUTRAL',
        )
        self.client.force_authenticate(self.coordinator_a)
        response = self.client.post(
            reverse('football-matches'),
            {'fixtureId': fixture.id, 'ourScore': 2, 'opponentScore': 1},
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        fixture.refresh_from_db()
        self.assertIsNone(fixture.completed_match_id)
        self.assertEqual(fixture.status, 'SCHEDULED')
        self.assertEqual(FootballMatch.objects.count(), 1)

    def test_coach_cannot_rate_before_coordinator_statistics_exist(self):
        self.client.force_authenticate(self.coach_a)
        response = self.client.put(
            reverse(
                'match-performance-rating',
                args=[self.match_a.id, self.player_a.id],
            ),
            {'coachRating': 8.0, 'notes': ''},
            format='json',
        )
        self.assertEqual(response.status_code, 404)

    def test_coordinator_roster_exposes_complete_same_club_performance(self):
        PlayerMatchPerformance.objects.create(
            match=self.match_a,
            player=self.player_a,
            position='CM',
            minutes_played=80,
            shots=1,
            shots_on_target=1,
            coach_rating=8.5,
            notes='Private Coach evaluation.',
            recorded_by=self.coordinator_a,
            rated_by=self.coach_a,
            rated_at=timezone.now(),
        )
        url = reverse('match-roster', args=[self.match_a.id])
        self.client.force_authenticate(self.coordinator_a)
        coordinator_row = self.client.get(url).data[0]
        self.assertEqual(coordinator_row['ratingStatus'], 'RATED')
        self.assertEqual(coordinator_row['performance']['coachRating'], 8.5)
        self.assertEqual(
            coordinator_row['performance']['notes'],
            'Private Coach evaluation.',
        )

        self.client.force_authenticate(self.coach_a)
        coach_row = self.client.get(url).data[0]
        self.assertEqual(coach_row['performance']['coachRating'], 8.5)
        self.assertEqual(coach_row['performance']['notes'], 'Private Coach evaluation.')

    def test_history_query_count_is_independent_of_appearance_count(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        self.client.force_authenticate(self.player_a)
        url = reverse('player-match-statistics', args=[self.player_a.id])
        counts = []
        for index in range(5):
            if index:
                self.match_a.pk = None
                self.match_a.played_on -= timedelta(days=1)
                self.match_a.save()
            PlayerMatchPerformance.objects.create(
                match=self.match_a,
                player=self.player_a,
                position='CM',
                minutes_played=25,
                recorded_by=self.coordinator_a,
            )
            if index in (0, 4):
                with CaptureQueriesContext(connection) as queries:
                    result = self.client.get(url)
                self.assertEqual(len(result.data['performances']), index + 1)
                counts.append(len(queries))
        self.assertEqual(*counts)

    def test_unrated_appearance_counts_but_average_ignores_it(self):
        PlayerMatchPerformance.objects.create(
            match=self.match_a,
            player=self.player_a,
            position='CM',
            minutes_played=25,
            recorded_by=self.coordinator_a,
        )
        self.client.force_authenticate(self.player_a)
        response = self.client.get(reverse('player-match-statistics', args=[self.player_a.id]))
        self.assertEqual(response.data['summary']['matchesPlayed'], 1)
        self.assertIsNone(response.data['summary']['averageRating'])
        self.assertIsNone(response.data['performances'][0]['coachRating'])

    def test_player_reads_own_summary_and_history(self):
        PlayerMatchPerformance.objects.create(
            match=self.match_a,
            player=self.player_a,
            position='CM',
            starter=True,
            minutes_played=80,
            goals=1,
            assists=2,
            shots=4,
            shots_on_target=3,
            passes_attempted=40,
            passes_completed=32,
            tackles=3,
            interceptions=2,
            coach_rating=8.5,
            recorded_by=self.coach_a,
        )
        self.client.force_authenticate(self.player_a)
        response = self.client.get(reverse('player-match-statistics', args=[self.player_a.id]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['summary']['matchesPlayed'], 1)
        self.assertEqual(response.data['summary']['goals'], 1)
        self.assertEqual(response.data['summary']['assists'], 2)
        self.assertEqual(response.data['summary']['passCompletionRate'], 80.0)
        self.assertEqual(response.data['summary']['averageRating'], 8.5)
        self.assertEqual(response.data['performances'][0]['match']['id'], str(self.match_a.id))

    def test_player_cannot_read_another_players_statistics(self):
        self.client.force_authenticate(self.player_b)
        response = self.client.get(reverse('player-match-statistics', args=[self.player_a.id]))
        self.assertEqual(response.status_code, 403)

    def test_coach_statistics_read_is_club_scoped(self):
        url = reverse('player-match-statistics', args=[self.player_a.id])
        self.client.force_authenticate(self.coach_a)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.force_authenticate(self.coach_b)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_coordinator_statistics_read_is_club_scoped(self):
        url = reverse('player-match-statistics', args=[self.player_a.id])
        self.client.force_authenticate(self.coordinator_a)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.force_authenticate(self.coordinator_b)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_linked_guardian_reads_statistics_when_no_pin_exists(self):
        guardian = _user('guardian@match.test', Roles.GUARDIAN, self.club_a)
        GuardianLink.objects.create(guardian=guardian, player=self.player_a)
        url = reverse('player-match-statistics', args=[self.player_a.id])
        self.client.force_authenticate(guardian)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_linked_guardian_requires_player_unlock_when_pin_exists(self):
        guardian = _user('guardian@match.test', Roles.GUARDIAN, self.club_a)
        GuardianLink.objects.create(guardian=guardian, player=self.player_a)
        set_pin(self.player_a, '1234')
        url = reverse('player-match-statistics', args=[self.player_a.id])
        self.client.force_authenticate(guardian)

        self.assertEqual(self.client.get(url).status_code, 403)
        token = issue_player_unlock(guardian.id, self.player_a.id)
        response = self.client.get(url, HTTP_X_PLAYER_UNLOCK=token)
        self.assertEqual(response.status_code, 200)

    def test_unlinked_guardian_cannot_use_a_player_unlock(self):
        guardian = _user('guardian@match.test', Roles.GUARDIAN, self.club_a)
        url = reverse('player-match-statistics', args=[self.player_a.id])
        token = issue_player_unlock(guardian.id, self.player_a.id)
        self.client.force_authenticate(guardian)
        response = self.client.get(url, HTTP_X_PLAYER_UNLOCK=token)
        self.assertEqual(response.status_code, 403)
