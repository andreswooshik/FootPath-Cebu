"""Domain-focused API views extracted from the legacy view module."""

from django.db import transaction
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import (
    PermissionDenied,
    ValidationError,
)
from rest_framework.response import Response
from rest_framework.views import APIView

from academy._view_support import (
    _guardian_may_read,
    _in_same_club,
    _may_read_match_statistics,
)
from academy.assessment_framework import framework_for
from academy.model_operations import AuditLog
from academy.model_players import (
    AssessmentReason,
    PlayerAssessmentSnapshot,
    PlayerDevelopmentAssessment,
    PlayerProfile,
    PlayerStatsAssessment,
)
from academy.notifications import notify_assessment_saved
from academy.pin_service import (
    InvalidCurrentPin,
    InvalidPin,
    PinLocked,
    PinNotSet,
    has_pin,
    pin_status,
    reset_pin,
    set_pin,
    verify_pin,
)
from academy.player_stats import (
    catalog_for,
    overall,
    role_group_for,
    with_latest_player_stats,
)
from academy.player_unlock import (
    issue_player_unlock,
    require_player_unlock,
)
from academy.serializer_players import (
    AssessmentSerializer,
    DevelopmentAssessmentWriteSerializer,
    PlayerAssessmentSnapshotSerializer,
    PlayerDevelopmentAssessmentSerializer,
    PlayerPositionSerializer,
    PlayerSelectorSerializer,
    PlayerSerializer,
    PlayerStatsAssessmentSerializer,
    PlayerStatsAssessmentWriteSerializer,
)
from accounts.guardian_access import (
    guardian_can_access_player,
    valid_guardian_links,
)
from accounts.models import (
    GuardianLink,
    Roles,
    User,
)

from .pagination import (
    add_list_window_headers,
    list_response,
    list_window,
)
from .request_validation import object_data


class SquadListView(APIView):
    """GET /api/players/ — the roster. Coach (own club only) and Admin (all)."""

    def get(self, request):
        """Lists active player profiles within the requesting staff member club scope."""
        if request.user.role not in (Roles.COACH, Roles.COORDINATOR, Roles.ADMIN):
            raise PermissionDenied('Only coaches and coordinators can view the squad.')
        profiles = with_latest_player_stats(
            PlayerProfile.objects.select_related('user', 'user__club').filter(user__is_active=True)
        )
        # Club staff see only their own roster; Admin sees every club.
        if request.user.role in (Roles.COACH, Roles.COORDINATOR):
            if request.user.club_id is None:
                profiles = profiles.none()
            else:
                profiles = profiles.filter(user__club_id=request.user.club_id)
        return list_response(request, profiles, PlayerSerializer)


class ClubMemberDirectoryView(APIView):
    """Coordinator-only directory for non-player club accounts.

    Player profiles stay on the roster endpoint because they carry football
    data; this intentionally small response exposes only what a coordinator
    needs to find Guardians and Coaches in the People tab.
    """

    def get(self, request):
        """Lists active coaches or guardians for the coordinator People directory."""
        if request.user.role != Roles.COORDINATOR or request.user.club_id is None:
            raise PermissionDenied('Only club coordinators can view the member directory.')
        if not request.user.club.is_active:
            raise PermissionDenied('The club is inactive.')

        requested_role = request.query_params.get('role', '').upper()
        allowed_roles = {Roles.COACH, Roles.GUARDIAN}
        if requested_role not in allowed_roles:
            raise ValidationError({'role': 'Choose COACH or GUARDIAN.'})

        members = User.objects.filter(
            club_id=request.user.club_id,
            role=requested_role,
            is_active=True,
        ).prefetch_related(
            Prefetch(
                'guardian_links',
                queryset=GuardianLink.objects.select_related('player').filter(
                    player__is_active=True
                ),
                to_attr='active_guardian_links',
            )
        )
        limit, offset = list_window(request)
        members = list(
            members.order_by('last_name', 'first_name', 'id')[offset : offset + limit + 1]
        )
        more = len(members) > limit
        rows = []
        for member in members[:limit]:
            name = (
                ' '.join(
                    part
                    for part in (
                        member.first_name,
                        f'{member.middle_initial}.' if member.middle_initial else '',
                        member.last_name,
                    )
                    if part
                )
                or member.email.split('@')[0]
            )
            linked_players = []
            linked_player_ids = []
            if member.role == Roles.GUARDIAN:
                links = member.active_guardian_links
                linked_players = [
                    link.player.get_full_name().strip()
                    or (
                        link.player.email.split('@')[0]
                        if link.player.email
                        else f'Player {link.player_id}'
                    )
                    for link in links
                ]
                linked_player_ids = [str(link.player_id) for link in links]
            rows.append(
                {
                    'id': str(member.id),
                    'name': name,
                    'role': member.role,
                    'roleDisplay': member.get_role_display(),
                    'email': member.email,
                    'mobileNumber': member.mobile_number,
                    'linkedPlayers': linked_players,
                    'linkedPlayerIds': linked_player_ids,
                }
            )
        return add_list_window_headers(
            request,
            Response(rows),
            limit=limit,
            offset=offset,
            more=more,
        )


class MyProfileView(APIView):
    """GET /api/players/me/ — the signed-in player's own profile."""

    def get(self, request):
        """Returns the signed-in player profile."""
        if request.user.role != Roles.PLAYER:
            raise PermissionDenied('Only players have a player profile.')
        profile = get_object_or_404(PlayerProfile.objects.select_related('user'), user=request.user)
        return Response(PlayerSerializer(profile).data)


class LinkedPlayersView(APIView):
    """GET /api/players/linked/ — the guardian's linked children."""

    def get(self, request):
        """Lists players reachable through valid guardian links."""
        if request.user.role != Roles.GUARDIAN:
            raise PermissionDenied('Only guardians have linked players.')
        player_ids = valid_guardian_links(guardian=request.user).values_list('player_id', flat=True)
        profiles = PlayerProfile.objects.select_related('user').filter(user_id__in=player_ids)
        return list_response(request, profiles, PlayerSelectorSerializer)


class PlayerDetailView(APIView):
    """Return one player profile after normal authorization and PIN unlock."""

    def get(self, request, player_id):
        """Returns player details after checking household access and any privacy PIN gate."""
        if not _guardian_may_read(request.user, player_id):
            raise PermissionDenied('You may not view this player.')
        _require_unlock_when_pin_exists(request, player_id)
        profile = get_object_or_404(PlayerProfile.objects.select_related('user'), user_id=player_id)
        return Response(PlayerSerializer(profile).data)


def _pin_profile(player_id):
    """Loads the player profile and related account used by PIN operations."""
    return get_object_or_404(PlayerProfile.objects.select_related('user'), user_id=player_id)


def _require_unlock_when_pin_exists(request, player_id):
    """Apply the privacy gate only after a player has configured a PIN.

    Linked guardians may view a managed player's profile before the household
    PIN is created. Once a PIN exists, the short-lived unlock grant remains
    mandatory for the same profile and its child-scoped records.
    """
    if request.user.role != Roles.GUARDIAN:
        return
    if has_pin(_pin_profile(player_id).user):
        require_player_unlock(request, player_id)


def _may_manage_pin(user, player_id):
    """Checks whether the current account may manage this player privacy PIN."""
    if user.role == Roles.ADMIN:
        return True
    if user.role == Roles.PLAYER:
        return str(user.id) == str(player_id)
    if user.role == Roles.COORDINATOR:
        return _in_same_club(user, player_id)
    if user.role == Roles.GUARDIAN:
        return guardian_can_access_player(user, player_id)
    return False


def _has_recent_firebase_reauthentication(request, max_age_seconds=300):
    """Require a recently reauthenticated Firebase ID token for recovery.

    Firebase puts the time of the last password verification in ``auth_time``.
    The Flutter client reauthenticates first and then forces a fresh token for
    the reset call.  Keeping this check server-side prevents a stolen older
    bearer token from silently clearing a player's PIN.
    """
    claims = request.auth
    if not isinstance(claims, dict):
        return False
    try:
        auth_time = float(claims['auth_time'])
    except (KeyError, TypeError, ValueError):
        return False
    return timezone.now().timestamp() - auth_time <= max_age_seconds


class PlayerPrivacyPinView(APIView):
    """GET status; PUT lets the player create or change their own PIN."""

    throttle_scope = 'pin'

    def get(self, request, player_id):
        """Returns PIN setup and lockout status to an authorized account."""
        if not _may_manage_pin(request.user, player_id):
            raise PermissionDenied('You cannot access that player PIN.')
        return Response(pin_status(_pin_profile(player_id).user))

    def put(self, request, player_id):
        """Sets or changes the player PIN and returns a fresh unlock grant."""
        is_player = request.user.role == Roles.PLAYER and str(request.user.id) == str(player_id)
        is_guardian_initial_setup = (
            request.user.role == Roles.GUARDIAN
            and guardian_can_access_player(request.user, player_id)
            and not has_pin(_pin_profile(player_id).user)
        )
        if not is_player and not is_guardian_initial_setup:
            raise PermissionDenied(
                'Only the player can change an existing PIN. A linked guardian '
                'may set the first PIN for a managed player.'
            )
        player = _pin_profile(player_id).user
        pin = object_data(request).get('pin')
        try:
            set_pin(
                player,
                pin,
                current_pin=object_data(request).get('currentPin'),
            )
        except InvalidCurrentPin as exc:
            raise ValidationError(str(exc))
        except ValueError as exc:
            raise ValidationError(str(exc))
        AuditLog.record(request.user, 'player_pin.changed', target=player.email)
        result = pin_status(player)
        result['unlockToken'] = issue_player_unlock(request.user.id, player.id)
        return Response(result)


class PlayerPrivacyPinVerifyView(APIView):
    """POST verifies the player's PIN without returning any secret material."""

    throttle_scope = 'pin'

    def post(self, request, player_id):
        """Verifies a player PIN and issues an unlock grant, reporting lockout when applicable."""
        is_player = request.user.role == Roles.PLAYER and str(request.user.id) == str(player_id)
        is_linked_guardian = request.user.role == Roles.GUARDIAN and guardian_can_access_player(
            request.user, player_id
        )
        if not is_player and not is_linked_guardian:
            raise PermissionDenied('Only the player or a linked guardian can verify this PIN.')
        player = _pin_profile(player_id).user
        try:
            verify_pin(player, object_data(request).get('pin'))
        except PinLocked as exc:
            return Response(
                {'detail': str(exc), 'lockedUntil': exc.locked_until.isoformat()},
                status=status.HTTP_423_LOCKED,
            )
        except PinNotSet as exc:
            raise ValidationError(str(exc))
        except InvalidPin as exc:
            raise ValidationError(str(exc))
        return Response(
            {
                'verified': True,
                'unlockToken': issue_player_unlock(request.user.id, player.id),
            }
        )


class PlayerPrivacyPinResetView(APIView):
    """POST clears a PIN for a linked guardian or same-club coordinator."""

    throttle_scope = 'pin'

    def post(self, request, player_id):
        """Resets a player PIN after role checks and any required recent reauthentication."""
        if not _may_manage_pin(request.user, player_id):
            raise PermissionDenied('You cannot reset that player PIN.')
        if request.user.role not in (Roles.ADMIN, Roles.COORDINATOR, Roles.GUARDIAN):
            raise PermissionDenied('Only a guardian or coordinator can reset a PIN.')
        if request.user.role == Roles.GUARDIAN and not _has_recent_firebase_reauthentication(
            request
        ):
            raise PermissionDenied(
                'Recent guardian verification is required before resetting a PIN.'
            )
        player = _pin_profile(player_id).user
        reset_pin(player)
        AuditLog.record(
            request.user,
            'player_pin.reset',
            target=player.email,
            detail=request.user.get_role_display(),
        )
        return Response(pin_status(player))


class PlayerAssessmentView(APIView):
    """PUT /api/players/<id>/assessment/ — coach updates the six ratings."""

    @staticmethod
    def _profile_for_coach(user, player_id):
        """Loads the assessment profile after enforcing coach role and club scope."""
        if user.role != Roles.COACH:
            raise PermissionDenied('Only coaches can assess players.')
        profile = get_object_or_404(PlayerProfile.objects.select_related('user'), user_id=player_id)
        if user.club_id is None or profile.user.club_id != user.club_id:
            raise PermissionDenied('That player is not in your club.')
        return profile

    def get(self, request, player_id):
        """Returns the assessment form data for an authorized coach."""
        profile = get_object_or_404(
            PlayerProfile.objects.select_related('user'),
            user_id=player_id,
        )
        if request.user.role == Roles.ADMIN:
            pass
        elif request.user.role in (Roles.COACH, Roles.COORDINATOR):
            if request.user.club_id is None or profile.user.club_id != request.user.club_id:
                raise PermissionDenied('That player is not in your club.')
        else:
            raise PermissionDenied('Only club staff can view the assessment framework.')
        latest = (
            PlayerDevelopmentAssessment.objects.select_related('player', 'assessed_by')
            .filter(player_id=player_id)
            .first()
        )
        return Response(
            {
                'framework': framework_for(profile.age_tier, profile.position),
                'latestAssessment': (
                    PlayerDevelopmentAssessmentSerializer(latest).data if latest else None
                ),
            }
        )

    def put(self, request, player_id):
        """Saves the coach assessment and captures its history for growth tracking."""
        if request.user.role != Roles.COACH:
            raise PermissionDenied('Only coaches can assess players.')
        profile = get_object_or_404(PlayerProfile.objects.select_related('user'), user_id=player_id)
        # Tenancy: a coach may only assess players in their own club.
        if request.user.club_id is None or profile.user.club_id != request.user.club_id:
            raise PermissionDenied('That player is not in your club.')
        if not request.data:
            raise ValidationError('Provide at least one assessment field to update.')
        if 'developmentRatings' in object_data(request):
            return self._put_development(request, profile)
        with transaction.atomic():
            profile = (
                PlayerProfile.objects.select_for_update().select_related('user').get(pk=profile.pk)
            )
            serializer = AssessmentSerializer(profile, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            reason = serializer.validated_data.get(
                'assessmentReason', AssessmentReason.GENERAL_REVIEW
            )
            changed = any(
                getattr(profile, field) != value
                for field, value in serializer.validated_data.items()
                if field != 'assessmentReason'
            )
            if changed:
                profile = serializer.save()
                PlayerAssessmentSnapshot.from_profile(
                    profile,
                    assessed_by=request.user,
                    reason=reason,
                )
                AuditLog.record(
                    request.user,
                    'assessment.saved',
                    target=profile.user.email,
                    detail=reason,
                )
                # Notify only after both the current view and its immutable
                # snapshot are durable. A no-op produces neither duplicate
                # history nor a misleading notification.
                notify_assessment_saved(profile)
        return Response(PlayerSerializer(profile).data)

    def _put_development(self, request, profile):
        """Validates and saves a development assessment and its historical snapshot."""
        legacy_fields = {
            'ratings',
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
        }
        if legacy_fields.intersection(request.data):
            raise ValidationError(
                {
                    'developmentRatings': (
                        'Do not mix legacy 0-99 ratings with a development assessment.'
                    ),
                }
            )
        with transaction.atomic():
            profile = (
                PlayerProfile.objects.select_for_update().select_related('user').get(pk=profile.pk)
            )
            serializer = DevelopmentAssessmentWriteSerializer(
                data=request.data,
                context={'profile': profile},
            )
            serializer.is_valid(raise_exception=True)
            data = serializer.validated_data
            reason = data['assessmentReason']
            new_notes = data.get('coachNotes', profile.coach_notes)
            changed = any(
                (
                    profile.development_framework_version != data['frameworkVersion'],
                    profile.development_scores != data['developmentRatings'],
                    profile.development_strengths != data['strengths'],
                    profile.development_targets != data['developmentTargets'],
                    profile.coach_notes != new_notes,
                )
            )
            if changed:
                profile.development_framework_version = data['frameworkVersion']
                profile.development_scores = data['developmentRatings']
                profile.development_strengths = data['strengths']
                profile.development_targets = data['developmentTargets']
                profile.development_assessed_at = timezone.now()
                profile.coach_notes = new_notes
                profile.save(
                    update_fields=[
                        'development_framework_version',
                        'development_scores',
                        'development_strengths',
                        'development_targets',
                        'development_assessed_at',
                        'coach_notes',
                    ]
                )
                PlayerDevelopmentAssessment.from_profile(
                    profile,
                    assessed_by=request.user,
                    reason=reason,
                )
                AuditLog.record(
                    request.user,
                    'development_assessment.saved',
                    target=profile.user.email,
                    detail=reason,
                )
                notify_assessment_saved(profile)
        return Response(PlayerSerializer(profile).data)


class PlayerAssessmentHistoryView(APIView):
    """Authorized, privacy-gated immutable assessment history."""

    def get(self, request, player_id):
        """Returns the player assessment history within the requester access scope."""
        if not _may_read_match_statistics(request.user, player_id):
            raise PermissionDenied('You may not view this player.')
        _require_unlock_when_pin_exists(request, player_id)
        get_object_or_404(User, pk=player_id, role=Roles.PLAYER)
        rows = PlayerAssessmentSnapshot.objects.select_related('player', 'assessed_by').filter(
            player_id=player_id
        )
        return list_response(request, rows, PlayerAssessmentSnapshotSerializer)


class PlayerStatsView(APIView):
    """Separate, append-only 0–99 Player Stats history and creation API."""

    def _profile(self, player_id):
        """Resolves the player profile used by the statistics endpoint."""
        return get_object_or_404(PlayerProfile.objects.select_related('user'), user_id=player_id)

    def _payload(self, profile, *, limit, offset):
        """Builds the player statistics response from the profile and assessment history."""
        group, attributes = catalog_for(profile.position)
        compatible_query = PlayerStatsAssessment.objects.select_related('assessed_by').filter(
            player=profile.user,
            role_group=group,
            catalog_version=1,
        )
        compatible_page = list(compatible_query[offset : offset + limit + 1])
        latest_pair = compatible_page[:2] if offset == 0 else list(compatible_query[:2])
        latest = latest_pair[0] if latest_pair else None
        comparison = (
            self._comparison(latest_pair[1], latest_pair[0].scores)
            if len(latest_pair) >= 2
            else self._comparison(None, None)
        )
        legacy_query = PlayerAssessmentSnapshot.objects.select_related('assessed_by').filter(
            player=profile.user
        )
        legacy_page = list(legacy_query[offset : offset + limit + 1])
        payload = {
            'catalog': {
                'version': 1,
                'position': profile.position,
                'roleGroup': group,
                'attributes': attributes,
            },
            'latestCompatibleStats': PlayerStatsAssessmentSerializer(latest).data
            if latest
            else None,
            'comparison': comparison,
            'history': PlayerStatsAssessmentSerializer(compatible_page[:limit], many=True).data,
            'legacyStatsHistory': PlayerAssessmentSnapshotSerializer(
                legacy_page[:limit], many=True
            ).data,
            'isBaseline': latest is None,
        }
        return payload, len(compatible_page) > limit or len(legacy_page) > limit

    @staticmethod
    def _comparison(previous, new_scores):
        """Builds the comparison between player statistics assessments."""
        if previous is None:
            return {
                'baseline': True,
                'previousOverall': None,
                'newOverall': overall(new_scores) if new_scores else None,
                'overallDelta': None,
                'attributes': {},
            }
        new_overall = overall(new_scores) if new_scores else previous.overall
        changes = (
            {}
            if new_scores is None
            else {
                key: {
                    'previous': previous.scores[key],
                    'new': value,
                    'delta': value - previous.scores[key],
                }
                for key, value in new_scores.items()
            }
        )
        return {
            'baseline': False,
            'previousOverall': previous.overall,
            'newOverall': new_overall,
            'overallDelta': new_overall - previous.overall,
            'attributes': changes,
        }

    def get(self, request, player_id):
        """Returns current player statistics and comparable assessment history."""
        if not _may_read_match_statistics(request.user, player_id):
            raise PermissionDenied('You may not view this player.')
        _require_unlock_when_pin_exists(request, player_id)
        limit, offset = list_window(request)
        payload, more = self._payload(
            self._profile(player_id),
            limit=limit,
            offset=offset,
        )
        return add_list_window_headers(
            request,
            Response(payload),
            limit=limit,
            offset=offset,
            more=more,
        )

    def post(self, request, player_id):
        """Validates and records a new immutable player statistics assessment."""
        if request.user.role != Roles.COACH:
            raise PermissionDenied('Only coaches can create Player Stats assessments.')
        profile = self._profile(player_id)
        if request.user.club_id is None or profile.user.club_id != request.user.club_id:
            raise PermissionDenied('That player is not in your club.')
        with transaction.atomic():
            profile = (
                PlayerProfile.objects.select_for_update().select_related('user').get(pk=profile.pk)
            )
            serializer = PlayerStatsAssessmentWriteSerializer(
                data=request.data, context={'profile': profile}
            )
            serializer.is_valid(raise_exception=True)
            data = serializer.validated_data
            group = role_group_for(profile.position)
            previous = (
                PlayerStatsAssessment.objects.select_for_update()
                .filter(
                    player=profile.user,
                    role_group=group,
                    catalog_version=data['catalogVersion'],
                )
                .first()
            )
            if previous and previous.scores == data['scores']:
                raise ValidationError(
                    {
                        'scores': 'This is unchanged from the latest compatible Player Stats assessment.'
                    }
                )
            record = PlayerStatsAssessment.objects.create(
                player=profile.user,
                assessed_by=request.user,
                position=profile.position,
                role_group=group,
                catalog_version=data['catalogVersion'],
                scores=data['scores'],
                overall=overall(data['scores']),
                reason=data['reason'],
                coach_notes=data['coachNotes'],
            )
            AuditLog.record(
                request.user, 'player_stats.saved', target=profile.user.email, detail=data['reason']
            )
            notify_assessment_saved(profile)
        return Response(
            {
                'assessment': PlayerStatsAssessmentSerializer(record).data,
                'comparison': self._comparison(previous, record.scores),
            },
            status=status.HTTP_201_CREATED,
        )


class PlayerPositionView(APIView):
    """PUT /api/players/<id>/position/ — coach assigns or changes a player's
    position. Was a client-side stub (ApiPlayerRepository.savePosition threw
    UnimplementedError) with no backend endpoint at all until this view."""

    def put(self, request, player_id):
        """Updates the player position after enforcing coach and club access."""
        if request.user.role != Roles.COACH:
            raise PermissionDenied('Only coaches can assign a position.')
        profile = get_object_or_404(PlayerProfile.objects.select_related('user'), user_id=player_id)
        # Tenancy: a coach may only edit players in their own club — same
        # check as PlayerAssessmentView.
        if request.user.club_id is None or profile.user.club_id != request.user.club_id:
            raise PermissionDenied('That player is not in your club.')
        serializer = PlayerPositionSerializer(profile, data=request.data)
        serializer.is_valid(raise_exception=True)
        if serializer.validated_data['position'] == profile.position:
            return Response(PlayerSerializer(profile).data)
        serializer.save()
        AuditLog.record(
            request.user,
            'position.changed',
            target=profile.user.email,
            detail=profile.position,
        )
        return Response(PlayerSerializer(profile).data)
