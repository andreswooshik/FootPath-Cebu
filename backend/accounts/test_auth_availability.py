from unittest.mock import patch

from django.urls import reverse
from firebase_admin import auth, exceptions
from rest_framework.test import APITestCase


class AuthenticationAvailabilityTests(APITestCase):
    def setUp(self):
        self.client.credentials(HTTP_AUTHORIZATION='Bearer synthetic')

    @patch('accounts.authentication.ensure_initialized')
    @patch('accounts.authentication.firebase_auth.verify_id_token')
    def test_invalid_and_disabled_identities_require_sign_in(self, verify, initialize):
        for error in (
            auth.ExpiredIdTokenError('expired', None),
            auth.RevokedIdTokenError('revoked'),
            auth.UserDisabledError('disabled'),
            auth.UserNotFoundError('missing'),
        ):
            with self.subTest(error=type(error).__name__):
                verify.side_effect = error
                response = self.client.get(reverse('auth-me'))
                self.assertEqual(response.status_code, 401)
                self.assertIn('Bearer', response['WWW-Authenticate'])

    @patch('accounts.authentication.ensure_initialized')
    @patch('accounts.authentication.firebase_auth.verify_id_token')
    def test_provider_outages_do_not_invalidate_the_client_session(self, verify, initialize):
        for error in (
            exceptions.UnavailableError('private provider detail'),
            auth.CertificateFetchError('private provider detail', None),
            TimeoutError('private provider detail'),
        ):
            with self.subTest(error=type(error).__name__):
                verify.side_effect = error
                response = self.client.get(reverse('auth-me'))
                self.assertEqual(response.status_code, 503)
                self.assertNotIn('private provider detail', str(response.data))
        initialize.side_effect = RuntimeError('private configuration detail')
        self.assertEqual(self.client.get(reverse('auth-me')).status_code, 503)
