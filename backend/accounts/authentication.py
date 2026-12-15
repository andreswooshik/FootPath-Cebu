from typing import Any

from firebase_admin import auth as firebase_auth
from firebase_admin.exceptions import FirebaseError
from rest_framework import authentication, exceptions

from .firebase import ensure_initialized
from .models import Roles, User


class AuthenticationUnavailable(exceptions.APIException):
    status_code = 503
    default_detail = 'Sign-in verification is temporarily unavailable. Try again later.'
    default_code = 'authentication_unavailable'


class FirebaseAuthentication(authentication.BaseAuthentication):
    """Authenticate requests bearing a Firebase ID token.

    Expects `Authorization: Bearer <ID token>`. The token is verified with
    the Firebase Admin SDK, then mapped to a local provisioned user. A valid
    Firebase account with no local row is rejected — account creation is
    Admin-only, so an unknown UID means the user was never provisioned.
    """

    def authenticate(self, request) -> tuple[User, dict[str, Any]] | None:  # pyright: ignore[reportIncompatibleMethodOverride]
        """Verifies the Firebase bearer token, including revocation, and resolves an active local

        club account.
        """
        header = request.META.get('HTTP_AUTHORIZATION', '')
        if not header.startswith('Bearer '):
            # No bearer token: fall through so session auth (Django admin)
            # and anonymous handling still work.
            return None
        token = header.split(' ', 1)[1].strip()

        try:
            ensure_initialized()
        except Exception as exc:
            raise AuthenticationUnavailable() from exc

        # Revocation matters on reads too, including medical and academic records.
        try:
            decoded = firebase_auth.verify_id_token(
                token, clock_skew_seconds=10, check_revoked=True
            )
        except firebase_auth.ExpiredIdTokenError:
            raise exceptions.AuthenticationFailed('Token expired.')
        except firebase_auth.RevokedIdTokenError:
            raise exceptions.AuthenticationFailed('Session revoked. Sign in again.')
        except (firebase_auth.UserDisabledError, firebase_auth.UserNotFoundError) as exc:
            raise exceptions.AuthenticationFailed('This account is no longer available.') from exc
        except (firebase_auth.InvalidIdTokenError, ValueError) as exc:
            raise exceptions.AuthenticationFailed('Invalid Firebase ID token.') from exc
        except (FirebaseError, TimeoutError, ConnectionError) as exc:
            raise AuthenticationUnavailable() from exc

        try:
            user = User.objects.select_related('club').get(
                firebase_uid=decoded['uid'],
                is_active=True,
            )
        except User.DoesNotExist:
            raise exceptions.AuthenticationFailed(
                'No account for this login. Contact an administrator.'
            )
        if user.role != Roles.ADMIN:
            if user.club_id is None:
                raise exceptions.AuthenticationFailed(
                    'This account is not assigned to an academy club.'
                )
            club = user.club
            if club is None:
                raise exceptions.AuthenticationFailed(
                    'This account is not assigned to an academy club.'
                )
            if not club.is_active:
                raise exceptions.AuthenticationFailed(
                    'This club is inactive. Contact the platform administrator.'
                )
        return (user, decoded)

    def authenticate_header(self, request) -> str:  # pyright: ignore[reportIncompatibleMethodOverride]
        # Present a WWW-Authenticate challenge so unauthenticated requests
        # get 401 rather than 403.
        """Provides the Bearer challenge so unauthenticated API requests receive HTTP 401."""
        return 'Bearer realm="api"'
