from unittest.mock import patch

from django.db import OperationalError
from django.urls import reverse
from rest_framework.test import APITestCase

from .models import Roles
from .tests import make_user


class DatabaseAvailabilityTests(APITestCase):
    def test_connection_failure_is_retryable_without_exposing_driver_details(self):
        self.client.force_authenticate(make_user(Roles.ADMIN))
        with patch(
            'academy.view_injuries._injury_records',
            side_effect=OperationalError('internal host details'),
        ):
            response = self.client.get(reverse('injuries'))
        self.assertEqual(response.status_code, 503)
        self.assertIn('detail', response.data)
        self.assertNotIn('internal host details', str(response.data))
