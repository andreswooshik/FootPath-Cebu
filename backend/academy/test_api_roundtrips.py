"""Successful read-after-write checks for the mobile and admin contracts."""

from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import Roles

from .test_injury_workflow import _club, _player, _user


class ApiRoundTripTests(APITestCase):
    def setUp(self):
        self.club = _club('Round Trip')
        self.player = _player('player@workflow.test', self.club)
        self.coach = _user('coach@workflow.test', Roles.COACH, self.club)
        self.admin = _user('admin@workflow.test', Roles.ADMIN, None)

    def test_club_updates_and_guardian_link_lifecycle(self):
        self.client.force_authenticate(self.admin)
        url = reverse('admin-club-detail', args=[self.club.pk])
        self.assertEqual(self.client.get(reverse('admin-clubs')).status_code, 200)
        self.assertEqual(self.client.get(url).data['name'], self.club.name)
        data = {'name': 'New Club', 'club_type': 'SCHOOL', 'school_name': 'School A'}
        full = self.client.put(url, data, format='json')
        self.assertEqual(full.status_code, 200, full.data)
        self.assertEqual(full.data['school_name'], 'School A')
        partial = self.client.patch(url, {'club_type': 'INDEPENDENT'}, format='json')
        self.assertEqual(partial.data['school_name'], '')
        guardian = _user('guardian@workflow.test', Roles.GUARDIAN, self.club)
        create = reverse('admin-guardian-links')
        payload = {'guardian_id': guardian.pk, 'player_id': self.player.pk}
        linked = self.client.post(create, payload, format='json')
        self.assertEqual(linked.status_code, 201, linked.data)
        self.assertEqual(self.client.post(create, payload, format='json').status_code, 400)
        remove = reverse('admin-guardian-link-detail', args=[linked.data['id']])
        self.assertEqual(self.client.delete(remove).status_code, 204)
        self.assertEqual(self.client.get(create).data, [])

    def test_pin_position_stats_and_dispute(self):
        self.client.force_authenticate(self.player)
        args = [self.player.pk]
        self.assertEqual(self.client.get(reverse('player-pin', args=args)).status_code, 200)
        self.client.force_authenticate(self.coach)
        position = self.client.put(
            reverse('player-position', args=args), {'position': 'CM'}, format='json'
        )
        self.assertEqual(position.status_code, 200, position.data)
        stats = reverse('player-stats', args=args)
        catalog = self.client.get(stats).data['catalog']
        scores = {key.lower(): 77 for key in catalog['attributes']}
        created = self.client.post(
            stats,
            {
                'catalogVersion': catalog['version'],
                'scores': scores,
                'reason': 'Baseline',
                'coachNotes': 'Good movement',
            },
            format='json',
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(self.client.get(stats).data['history'][0]['scores'], scores)
        raised = self.client.post(
            reverse('disputes'),
            {
                'subjectPlayerId': str(self.player.pk),
                'category': 'ASSESSMENT',
                'summary': 'Rating query',
                'detail': 'Review the first assessment.',
            },
            format='json',
        )
        self.assertEqual(raised.status_code, 201, raised.data)
        detail = self.client.get(reverse('dispute-detail', args=[raised.data['id']]))
        self.assertEqual(detail.data['summary'], 'Rating query')
