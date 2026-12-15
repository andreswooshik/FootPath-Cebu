"""Domain-focused API views extracted from the legacy view module."""

from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from academy import dispute_service
from academy._view_support import (
    DISPUTE_ROLES,
    _may_read_eligibility,
)
from academy.eligibility_service import change_eligibility
from academy.model_operations import (
    Dispute,
    DisputeResponse,
)
from academy.model_players import Eligibility, EligibilityHistory, PlayerProfile
from academy.serializer_players import PlayerSerializer
from academy.serializer_training import EligibilityHistorySerializer
from academy.serializer_workflows import (
    DisputeCreateSerializer,
    DisputeResponseCreateSerializer,
    DisputeSerializer,
)
from accounts.models import (
    Roles,
    User,
)

from .pagination import list_response
from .request_validation import object_data
from .view_players import _require_unlock_when_pin_exists


def _dispute_in_user_scope(user, dispute):
    """True if `user` may act on `dispute` under club tenancy.

    Admin sees every club; coach/staff only disputes raised within their own
    club (a dispute's club is its raiser's club).
    """
    if user.role == Roles.ADMIN:
        return True
    return (
        user.club_id is not None
        and dispute.raised_by_id is not None
        and dispute.raised_by.club_id == user.club_id
    )


class DisputeListCreateView(APIView):
    """GET/POST /api/disputes/.

    GET: disputes visible to the caller (own club for club staff, all for
    Admin). POST: coach only — the coach flags, staff/admin respond via the
    thread endpoint.
    """

    def get(self, request):
        """Lists disputes within the requester role and club scope."""
        if request.user.role not in DISPUTE_ROLES:
            raise PermissionDenied('You may not view disputes.')
        disputes = Dispute.objects.select_related('raised_by', 'subject_player').prefetch_related(
            Prefetch(
                'responses',
                queryset=DisputeResponse.objects.select_related('author').order_by(
                    '-created_at', '-id'
                )[:100],
                to_attr='list_responses',
            )
        )
        # Tenancy: club staff see only their own club's disputes; Admin all.
        if request.user.role != Roles.ADMIN:
            if request.user.club_id is None:
                disputes = disputes.none()
            else:
                disputes = disputes.filter(raised_by__club_id=request.user.club_id)
        return list_response(request, disputes, DisputeSerializer)

    def post(self, request):
        """Validates and creates a dispute for an allowed subject player."""
        if request.user.role != Roles.COACH:
            raise PermissionDenied('Only coaches can raise disputes.')
        if request.user.club_id is None:
            raise PermissionDenied('Coach account must belong to a club.')
        serializer = DisputeCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        # Tenancy: the subject player, if any, must be in the coach's own club.
        subject_id = data.get('subjectPlayerId')
        if (
            subject_id is not None
            and not User.objects.filter(pk=subject_id, club_id=request.user.club_id).exists()
        ):
            raise PermissionDenied('That player is not in your club.')
        dispute = Dispute.objects.create(
            raised_by=request.user,
            subject_player_id=data.get('subjectPlayerId'),
            category=data['category'],
            summary=data['summary'],
            detail=data.get('detail') or '',
        )
        return Response(DisputeSerializer(dispute).data, status=status.HTTP_201_CREATED)


class DisputeDetailView(APIView):
    """GET /api/disputes/<pk>/ — one dispute with its full thread."""

    def get(self, request, pk):
        """Returns an accessible dispute and its response thread."""
        if request.user.role not in DISPUTE_ROLES:
            raise PermissionDenied('You may not view disputes.')
        dispute = get_object_or_404(
            Dispute.objects.select_related('raised_by', 'subject_player').prefetch_related(
                'responses__author'
            ),
            pk=pk,
        )
        if not _dispute_in_user_scope(request.user, dispute):
            raise PermissionDenied('You may not view this dispute.')
        return Response(DisputeSerializer(dispute).data)


class DisputeResponseCreateView(APIView):
    """POST /api/disputes/<pk>/responses/ — append to the thread.

    Append-only by design: no update/delete endpoints exist, so the thread is
    the dispute's audit trail. Coaches may add comments; only Coordinators and
    Admins may include a status transition, which is applied to the parent
    atomically with the entry that documents it.
    """

    def post(self, request, pk):
        """Appends a dispute response and applies an authorized status change."""
        if request.user.role not in DISPUTE_ROLES:
            raise PermissionDenied('You may not respond to disputes.')
        dispute = get_object_or_404(Dispute.objects.select_related('raised_by'), pk=pk)
        if not _dispute_in_user_scope(request.user, dispute):
            raise PermissionDenied('You may not respond to this dispute.')
        requested_status = object_data(request).get('statusChangeTo')
        if (
            requested_status is not None
            and requested_status != ''
            and not dispute_service.can_change_dispute_status(request.user)
        ):
            raise PermissionDenied('Only Coordinators and Admins may change dispute status.')
        serializer = DisputeResponseCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        response = dispute_service.append_dispute_response(
            actor=request.user,
            dispute_id=dispute.pk,
            body=data['body'],
            status_change_to=data.get('statusChangeTo'),
        )
        dispute = response.dispute
        return Response(DisputeSerializer(dispute).data, status=status.HTTP_201_CREATED)


class EligibilityHistoryView(APIView):
    """GET /api/players/<id>/eligibility-history/ — a player's academic
    eligibility transitions, newest first.

    Object-scoped (audit finding F3): the player themselves, their linked
    guardian(s), their club Coordinator, and Admin may read;
    nobody else — notably not the coach, since academic eligibility is not
    the coach's domain. The
    serializer hides the acting staff member's identity from families.
    """

    def get(self, request, player_id):
        """Returns eligibility transitions after checking access and the privacy gate."""
        if not _may_read_eligibility(request.user, player_id):
            # Authorized reviewers who named a player that does not exist get
            # a 404; a real player in another club still falls through to the
            # 403 below (multi-tenant scope). Families and coaches get 403
            # without revealing whether the id exists.
            if request.user.role in (
                Roles.ADMIN,
                Roles.COORDINATOR,
            ):
                get_object_or_404(User, pk=player_id, role=Roles.PLAYER)
            raise PermissionDenied("You may not view this player's eligibility history.")
        player = get_object_or_404(User, pk=player_id, role=Roles.PLAYER)
        _require_unlock_when_pin_exists(request, player_id)
        if player.club_id is not None and not player.club.allows_academic_eligibility:
            return Response({'applicable': False, 'results': []})
        history = EligibilityHistory.objects.filter(player_id=player_id).select_related(
            'changed_by'
        )
        return Response(
            EligibilityHistorySerializer(
                history,
                many=True,
                context={'request': request},
            ).data
        )


class EligibilityUpdateView(APIView):
    """Update a school-club player's academic eligibility.

    The service performs the club, affiliation, role, audit-history, and
    notification checks. This view deliberately accepts only the three
    Coordinator-managed statuses, leaving PENDING as a system/provisioning
    state rather than an operator choice.
    """

    def put(self, request, player_id):
        """Saves an authorized academic eligibility change and returns the player."""
        if request.user.role not in (
            Roles.ADMIN,
            Roles.COORDINATOR,
        ):
            raise PermissionDenied('You may not update academic eligibility.')
        new_status = str(object_data(request).get('eligibility', '')).upper()
        allowed = {
            Eligibility.ELIGIBLE,
            Eligibility.NOT_ELIGIBLE,
            Eligibility.ACADEMIC_WARNING,
        }
        if new_status not in allowed:
            raise ValidationError(
                {'eligibility': 'Choose ELIGIBLE, NOT_ELIGIBLE, or ACADEMIC_WARNING.'}
            )
        try:
            profile = change_eligibility(
                actor=request.user,
                player_id=player_id,
                new_status=new_status,
            )
        except PlayerProfile.DoesNotExist:
            raise ValidationError({'player': 'The player does not exist.'})
        return Response(PlayerSerializer(profile).data)
