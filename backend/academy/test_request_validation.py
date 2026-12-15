from rest_framework.test import APITestCase

from accounts.models import Roles

from .test_injury_workflow import _club, _player, _user


class RequestValidationTests(APITestCase):
    def setUp(self):
        club = _club('Validation FC')
        self.player = _player('player@validation.test', club)
        self.coach = _user('coach@validation.test', Roles.COACH, club)
        self.staff = _user('staff@validation.test', Roles.COORDINATOR, club)

    def test_player_and_session_ids_are_validated_before_lookups(self):
        self.client.force_authenticate(self.coach)
        for path in ('attendance', 'session-confirmations', 'injuries'):
            for bad in ('abc', '0', '-3', '999999999999999999999'):
                with self.subTest(path=path, bad=bad):
                    response = self.client.get(f'/api/{path}/', {'player': bad})
                    self.assertEqual(response.status_code, 400)
        result = self.client.post('/api/injuries/', {'playerId': 'not-a-number'}, format='json')
        self.assertEqual(result.status_code, 400)
        self.client.force_authenticate(self.player)
        result = self.client.post(
            '/api/session-confirmations/',
            {'sessionId': 'not-a-number', 'status': 'CONFIRMED'},
            format='json',
        )
        self.assertEqual(result.status_code, 400)

    def test_wrong_json_shape_is_a_client_error(self):
        for actor, endpoint in [
            (self.player, 'injuries'),
            (self.player, 'session-confirmations'),
            (self.staff, 'matches'),
        ]:
            self.client.force_authenticate(actor)
            for value in ([1], 42):
                with self.subTest(endpoint=endpoint, value=value):
                    response = self.client.post(f'/api/{endpoint}/', value, format='json')
                    self.assertEqual(response.status_code, 400)

    def test_dates_must_exist_in_both_history_filters(self):
        self.client.force_authenticate(self.player)
        for path in ('growth', 'match-statistics'):
            for key in ('from', 'to'):
                with self.subTest(path=path, key=key):
                    result = self.client.get(
                        f'/api/players/{self.player.pk}/{path}/', {key: '2026-02-30'}
                    )
                    self.assertEqual(result.status_code, 400)
                    self.assertIn(key, result.data)
