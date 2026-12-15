"""Academy serializers extracted from the legacy serializer module."""

from django.utils import timezone
from rest_framework import serializers

from academy.model_notifications import NotificationRecord
from academy.model_operations import (
    Dispute,
    DisputeCategory,
    DisputeResponse,
    DisputeStatus,
    InjuryAttachment,
    InjuryRecord,
    InjuryReportStatus,
    InjuryStatus,
    InjuryStatusUpdateRequest,
    InjuryUpdateReviewStatus,
)
from academy.model_players import (
    AgeTier,
    AgeTierSetting,
    AttendanceStatus,
)
from academy.serializer_players import _display_name
from accounts.models import (
    Roles,
    User,
)
from accounts.registration_serializers import normalize_middle_initial
from config.upload_security import read_limited_upload, sanitize_document

INJURY_ATTACHMENT_TYPES = {'application/pdf': 'pdf', 'image/jpeg': 'jpg', 'image/png': 'png'}


class InjuryStatusUpdateRequestSerializer(serializers.ModelSerializer):
    id = serializers.CharField(read_only=True)
    proposedStatus = serializers.CharField(source='proposed_status')
    proposedResolvedOn = serializers.DateField(
        source='proposed_resolved_on',
        required=False,
        allow_null=True,
    )
    reviewStatus = serializers.CharField(source='review_status', read_only=True)
    submittedByName = serializers.SerializerMethodField()
    submittedByRole = serializers.CharField(
        source='submitted_by.role',
        read_only=True,
        allow_null=True,
    )
    rejectionReason = serializers.CharField(
        source='rejection_reason',
        read_only=True,
    )
    createdAt = serializers.DateTimeField(source='created_at', read_only=True)

    class Meta:
        model = InjuryStatusUpdateRequest
        fields = [
            'id',
            'proposedStatus',
            'proposedResolvedOn',
            'notes',
            'reviewStatus',
            'submittedByName',
            'submittedByRole',
            'rejectionReason',
            'createdAt',
        ]
        extra_kwargs = {
            'notes': {'required': False, 'allow_blank': True, 'max_length': 500},
        }

    def get_submittedByName(self, obj):
        """Computes the submitted by name field for the injury status update request response."""
        return _display_name(obj.submitted_by)

    def validate_proposedStatus(self, value):
        """Checks and normalizes proposed status for injury status update request."""
        cleaned = str(value).upper()
        if cleaned not in (InjuryStatus.RECOVERING, InjuryStatus.RECOVERED):
            raise serializers.ValidationError('Choose Recovering or Recovered.')
        return cleaned

    def validate(self, attrs):
        """Validates the combined request fields for injury status update request."""
        attrs = super().validate(attrs)
        proposed = attrs.get('proposed_status')
        resolved = attrs.get('proposed_resolved_on')
        if proposed == InjuryStatus.RECOVERED and resolved is None:
            raise serializers.ValidationError(
                {'proposedResolvedOn': 'A recovery date is required.'}
            )
        if proposed != InjuryStatus.RECOVERED and resolved is not None:
            raise serializers.ValidationError(
                {'proposedResolvedOn': ('Only a Recovered update can include a recovery date.')}
            )
        if resolved and resolved > timezone.localdate():
            raise serializers.ValidationError(
                {'proposedResolvedOn': 'The recovery date cannot be in the future.'}
            )
        return attrs


class InjuryRecordSerializer(serializers.ModelSerializer):
    """Private injury report plus server-derived workflow capabilities."""

    id = serializers.CharField(read_only=True)
    # Read-only in serializer writes; the view validates a requested target
    # before assigning the subject player from the authenticated role.
    playerId = serializers.CharField(source='player.id', read_only=True)
    playerName = serializers.SerializerMethodField()
    injuryType = serializers.ChoiceField(
        source='injury_type',
        choices=InjuryRecord._meta.get_field('injury_type').choices,
        required=False,
    )
    severity = serializers.ChoiceField(
        choices=InjuryRecord._meta.get_field('severity').choices,
        required=False,
    )
    bodyPart = serializers.CharField(
        source='body_part',
        required=False,
        allow_blank=True,
        max_length=80,
    )
    occurredOn = serializers.DateField(source='occurred_on')
    resolvedOn = serializers.DateField(
        source='resolved_on',
        required=False,
        allow_null=True,
    )
    notes = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=1000,
    )
    createdAt = serializers.DateTimeField(source='created_at', read_only=True)
    updatedAt = serializers.DateTimeField(source='updated_at', read_only=True)
    reviewStatus = serializers.CharField(source='review_status', read_only=True)
    reporterName = serializers.SerializerMethodField()
    reporterRole = serializers.CharField(
        source='reported_by.role',
        read_only=True,
        allow_null=True,
    )
    rejectionReason = serializers.CharField(
        source='rejection_reason',
        read_only=True,
    )
    reviewedAt = serializers.DateTimeField(source='reviewed_at', read_only=True)
    archivedAt = serializers.DateTimeField(source='archived_at', read_only=True)
    pendingStatusUpdate = serializers.SerializerMethodField()
    attachment = serializers.FileField(write_only=True, required=False)
    removeAttachment = serializers.BooleanField(write_only=True, required=False)
    attachmentType = serializers.CharField(
        source='attachment.content_type', read_only=True, allow_null=True
    )
    canManageAttachment = serializers.SerializerMethodField()
    canEditPending = serializers.SerializerMethodField()
    canReview = serializers.SerializerMethodField()
    canEditConfirmed = serializers.SerializerMethodField()
    canArchive = serializers.SerializerMethodField()
    canRequestStatusUpdate = serializers.SerializerMethodField()

    class Meta:
        model = InjuryRecord
        fields = [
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
            'attachment',
            'removeAttachment',
            'attachmentType',
            'canManageAttachment',
            'canEditPending',
            'canReview',
            'canEditConfirmed',
            'canArchive',
            'canRequestStatusUpdate',
            'createdAt',
            'updatedAt',
        ]

    def get_playerName(self, obj):
        """Computes the player name field for the injury record response."""
        return _display_name(obj.player)

    def get_reporterName(self, obj):
        """Computes the reporter name field for the injury record response."""
        return _display_name(obj.reported_by)

    def _viewer(self):
        """Returns the current request user for injury workflow permissions."""
        return getattr(self.context.get('request'), 'user', None)

    def _is_coordinator(self, obj):
        """Checks whether the serializer viewer is the player club coordinator."""
        viewer = self._viewer()
        return bool(
            viewer
            and viewer.role == Roles.COORDINATOR
            and viewer.club_id is not None
            and viewer.club_id == obj.player.club_id
        )

    def get_pendingStatusUpdate(self, obj):
        """Computes the pending status update field for the injury record response."""
        pending = next(
            (
                item
                for item in obj.status_update_requests.all()
                if item.review_status == InjuryUpdateReviewStatus.PENDING
            ),
            None,
        )
        return InjuryStatusUpdateRequestSerializer(pending).data if pending else None

    def get_canManageAttachment(self, obj):
        viewer = self._viewer()
        return bool(
            viewer
            and obj.review_status == InjuryReportStatus.PENDING
            and obj.reported_by_id == viewer.id
        )

    def _save_attachment(self, record, attachment, remove):
        if remove:
            InjuryAttachment.objects.filter(report=record).delete()
            record.attachment = None
        elif attachment:
            content_type, content = attachment
            InjuryAttachment(report=record, content_type=content_type, content=content).save()
        return record

    def create(self, validated_data):
        attachment = validated_data.pop('attachment', None)
        validated_data.pop('removeAttachment', None)
        return self._save_attachment(super().create(validated_data), attachment, False)

    def update(self, instance, validated_data):
        attachment = validated_data.pop('attachment', None)
        remove = validated_data.pop('removeAttachment', False)
        return self._save_attachment(super().update(instance, validated_data), attachment, remove)

    def get_canEditPending(self, obj):
        """Computes the can edit pending field for the injury record response."""
        viewer = self._viewer()
        return bool(
            obj.review_status == InjuryReportStatus.PENDING
            and viewer
            and (obj.reported_by_id == viewer.id or self._is_coordinator(obj))
        )

    def get_canReview(self, obj):
        """Computes the can review field for the injury record response."""
        return bool(obj.review_status == InjuryReportStatus.PENDING and self._is_coordinator(obj))

    def get_canEditConfirmed(self, obj):
        """Computes the can edit confirmed field for the injury record response."""
        return bool(obj.review_status == InjuryReportStatus.CONFIRMED and self._is_coordinator(obj))

    def get_canArchive(self, obj):
        """Computes the can archive field for the injury record response."""
        return bool(
            obj.review_status == InjuryReportStatus.CONFIRMED
            and obj.status == InjuryStatus.RECOVERED
            and self._is_coordinator(obj)
        )

    def get_canRequestStatusUpdate(self, obj):
        """Computes the can request status update field for the injury record response."""
        viewer = self._viewer()
        return bool(
            viewer
            and viewer.role in (Roles.PLAYER, Roles.GUARDIAN, Roles.COACH)
            and obj.review_status == InjuryReportStatus.CONFIRMED
            and obj.status in (InjuryStatus.ACTIVE, InjuryStatus.RECOVERING)
            and self.get_pendingStatusUpdate(obj) is None
        )

    def validate_status(self, value):
        """Checks and normalizes status for injury record."""
        v = str(value).upper()
        if v not in set(InjuryStatus.values):
            raise serializers.ValidationError(f'Unknown status: {value}')
        return v

    def validate(self, attrs):
        """Validates the combined request fields for injury record."""
        attrs = super().validate(attrs)
        occurred = attrs.get(
            'occurred_on',
            self.instance.occurred_on if self.instance else None,
        )
        resolved = attrs.get(
            'resolved_on',
            self.instance.resolved_on if self.instance else None,
        )
        injury_status = attrs.get(
            'status',
            self.instance.status if self.instance else InjuryStatus.ACTIVE,
        )
        if occurred and occurred > timezone.localdate():
            raise serializers.ValidationError(
                {'occurredOn': 'The injury date cannot be in the future.'}
            )
        if resolved and occurred and resolved < occurred:
            raise serializers.ValidationError(
                {'resolvedOn': 'The recovery date cannot precede the injury.'}
            )
        if injury_status == InjuryStatus.RECOVERED and resolved is None:
            raise serializers.ValidationError(
                {'resolvedOn': 'A recovered injury needs a recovery date.'}
            )
        if injury_status != InjuryStatus.RECOVERED and resolved is not None:
            raise serializers.ValidationError(
                {'resolvedOn': 'Only a recovered injury can have a recovery date.'}
            )
        upload = attrs.get('attachment')
        remove = attrs.get('removeAttachment')
        if (upload or remove) and self.instance and not self.get_canManageAttachment(self.instance):
            raise serializers.ValidationError(
                {'attachment': 'Only the reporter can change a pending report attachment.'}
            )
        if remove and (upload or not self.instance):
            raise serializers.ValidationError(
                {'attachment': 'Choose either replacement or removal.'}
            )
        if upload:
            content_type = upload.content_type
            if content_type not in INJURY_ATTACHMENT_TYPES:
                raise serializers.ValidationError({'attachment': 'Choose a PDF, JPG or PNG file.'})
            try:
                raw = read_limited_upload(upload)
                clean = sanitize_document(raw, content_type)
            except ValueError as exc:
                raise serializers.ValidationError({'attachment': str(exc)}) from exc
            attrs['attachment'] = (content_type, clean)
        return attrs


class DisputeResponseSerializer(serializers.ModelSerializer):
    """Read shape for one thread entry. Matches DisputeResponse.fromJson:
    id, authorName, authorRole, body, statusChangeTo, createdAt."""

    id = serializers.CharField(read_only=True)
    authorName = serializers.SerializerMethodField()
    authorRole = serializers.SerializerMethodField()
    statusChangeTo = serializers.CharField(
        source='status_change_to',
        read_only=True,
    )
    createdAt = serializers.DateTimeField(source='created_at', read_only=True)

    class Meta:
        model = DisputeResponse
        fields = ['id', 'authorName', 'authorRole', 'body', 'statusChangeTo', 'createdAt']

    def get_authorName(self, obj):
        """Computes the author name field for the dispute response response."""
        return _display_name(obj.author)

    def get_authorRole(self, obj):
        """Computes the author role field for the dispute response response."""
        return obj.author.role if obj.author_id else None


class DisputeSerializer(serializers.ModelSerializer):
    """Read shape for a dispute + its full thread. Matches Dispute.fromJson:
    id, raisedByName, subjectPlayerId, subjectPlayerName, category, status,
    summary, detail, createdAt, updatedAt, responses."""

    id = serializers.CharField(read_only=True)
    raisedByName = serializers.SerializerMethodField()
    subjectPlayerId = serializers.SerializerMethodField()
    subjectPlayerName = serializers.SerializerMethodField()
    createdAt = serializers.DateTimeField(source='created_at', read_only=True)
    updatedAt = serializers.DateTimeField(source='updated_at', read_only=True)
    responses = serializers.SerializerMethodField()

    def get_responses(self, obj):
        """Computes the responses field for the dispute response."""
        responses = (
            reversed(obj.list_responses) if hasattr(obj, 'list_responses') else obj.responses.all()
        )
        return DisputeResponseSerializer(responses, many=True).data

    class Meta:
        model = Dispute
        fields = [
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
        ]

    def get_raisedByName(self, obj):
        """Computes the raised by name field for the dispute response."""
        return _display_name(obj.raised_by)

    def get_subjectPlayerId(self, obj):
        """Computes the subject player id field for the dispute response."""
        return str(obj.subject_player_id) if obj.subject_player_id else None

    def get_subjectPlayerName(self, obj):
        """Computes the subject player name field for the dispute response."""
        return _display_name(obj.subject_player)


class DisputeCreateSerializer(serializers.Serializer):
    """Write side of POST /api/disputes/ — the coach's flag. `raised_by` is
    the request user, never client-supplied."""

    subjectPlayerId = serializers.IntegerField(required=False, allow_null=True)
    category = serializers.CharField()
    summary = serializers.CharField(max_length=200)
    detail = serializers.CharField(
        max_length=2000,
        required=False,
        allow_blank=True,
    )

    def validate_category(self, value):
        """Checks and normalizes category for dispute create."""
        v = str(value).upper()
        if v not in set(DisputeCategory.values):
            raise serializers.ValidationError(f'Unknown category: {value}')
        return v

    def validate_subjectPlayerId(self, value):
        """Checks and normalizes subject player id for dispute create."""
        if value is None:
            return None
        if not User.objects.filter(pk=value, role=Roles.PLAYER).exists():
            raise serializers.ValidationError(f'Unknown player id: {value}')
        return value


class DisputeResponseCreateSerializer(serializers.Serializer):
    """Write side of POST /api/disputes/<pk>/responses/. `author` is the
    request user; `statusChangeTo`, when present, moves the parent dispute."""

    body = serializers.CharField(max_length=2000)
    statusChangeTo = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
    )

    def validate_statusChangeTo(self, value):
        """Checks and normalizes status change to for dispute response create."""
        if not value:
            return None
        v = str(value).upper()
        if v not in set(DisputeStatus.values):
            raise serializers.ValidationError(f'Unknown status: {value}')
        return v


class SessionAttendanceRecordSerializer(serializers.Serializer):
    """Write side of POST /api/attendance/session/<id>/ — one record in the
    `records` array the coach's roll-call screen submits."""

    # Existence, role, and club membership are validated for the complete
    # batch by attendance_service.replace_attendance() in one database query.
    playerId = serializers.IntegerField(min_value=1)
    status = serializers.CharField()
    effort = serializers.IntegerField(
        min_value=0,
        max_value=100,
        required=False,
        allow_null=True,
    )
    performanceScore = serializers.DecimalField(
        max_digits=3,
        decimal_places=1,
        min_value=0,
        max_value=10,
        required=False,
        allow_null=True,
    )
    note = serializers.CharField(
        max_length=1000,
        required=False,
        allow_blank=True,
    )

    def validate_status(self, value):
        """Checks and normalizes status for session attendance record."""
        v = str(value).upper()
        if v not in set(AttendanceStatus.values):
            raise serializers.ValidationError(f'Unknown status: {value}')
        return v

    def validate(self, attrs):
        """Validates the combined request fields for session attendance record."""
        attrs = super().validate(attrs)
        if attrs['status'] != AttendanceStatus.PRESENT:
            attrs['effort'] = None
            attrs['performanceScore'] = None
        return attrs


class NotificationRecordSerializer(serializers.ModelSerializer):
    """Neutral, current-user-only inbox contract consumed by Flutter."""

    type = serializers.CharField(source='event_type', read_only=True)
    isRead = serializers.SerializerMethodField()
    createdAt = serializers.DateTimeField(source='created_at', read_only=True)

    class Meta:
        model = NotificationRecord
        fields = ['id', 'type', 'title', 'body', 'data', 'isRead', 'createdAt']

    def get_isRead(self, obj):
        """Computes the is read field for the notification record response."""
        return obj.read_at is not None


class AdminCreatePlayerSerializer(serializers.Serializer):
    """Write side of POST /api/admin/players/ — the console's dedicated Add
    Player flow. Unlike accounts.AdminCreateUserSerializer, name fields here
    are genuinely required (no allow_blank): this is the only path that
    creates both the User and its PlayerProfile together. A guardian is required;
    players are always guardian-managed and have no login email."""

    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    middle_initial = serializers.CharField(max_length=5)
    date_of_birth = serializers.DateField()
    guardian_id = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=Roles.GUARDIAN),
        required=True,
    )

    def validate_date_of_birth(self, value):
        """Checks and normalizes date of birth for admin create player."""
        if value > timezone.localdate():
            raise serializers.ValidationError('Date of birth cannot be in the future.')
        return value

    def validate_middle_initial(self, value):
        """Checks and normalizes middle initial for admin create player."""
        return normalize_middle_initial(value)

    def to_internal_value(self, data):
        """Converts incoming admin create player data to validated internal values."""
        if 'email' in data:
            raise serializers.ValidationError(
                {'email': 'Player profiles do not have a separate login email.'}
            )
        return super().to_internal_value(data)


class AgeTierSettingSerializer(serializers.ModelSerializer):
    """One tier's age band for GET/PUT /api/age-tiers/. The tier value is the
    row's identity — the PUT view matches rows by it, so it is validated but
    never used to create or rename tiers."""

    tier = serializers.ChoiceField(choices=AgeTier.choices)
    minAge = serializers.IntegerField(source='min_age', min_value=1, max_value=99)
    maxAge = serializers.IntegerField(source='max_age', min_value=1, max_value=99)

    class Meta:
        model = AgeTierSetting
        fields = ['tier', 'minAge', 'maxAge']

    def validate(self, attrs):
        """Validates the combined request fields for age tier setting."""
        if attrs['min_age'] > attrs['max_age']:
            raise serializers.ValidationError('min age must not exceed max age.')
        return attrs


class AttendanceBatchSerializer(serializers.Serializer):
    records = SessionAttendanceRecordSerializer(many=True, max_length=500)
