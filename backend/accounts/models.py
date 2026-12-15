import os
from typing import TYPE_CHECKING
from uuid import uuid4

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models

from .storage import SupabaseCoachLicenseStorage
from .validators import validate_coach_license_upload

if TYPE_CHECKING:
    from django.db.models.manager import RelatedManager


class Roles(models.TextChoices):
    # The wire/database value remains ADMIN for backward compatibility; the
    # product-facing name is Super Admin in the approved account hierarchy.
    ADMIN = 'ADMIN', 'Super Admin'
    COORDINATOR = 'COORDINATOR', 'Club Coordinator'
    COACH = 'COACH', 'Coach'
    PLAYER = 'PLAYER', 'Player'
    GUARDIAN = 'GUARDIAN', 'Guardian'


class ClubTypes(models.TextChoices):
    """API/UI vocabulary mapped onto the existing affiliation fields.

    This is intentionally not another database column: `is_school_affiliated`
    remains the single source of truth for a club's type.
    """

    SCHOOL = 'SCHOOL', 'School Club'
    INDEPENDENT = 'INDEPENDENT', 'Independent Club'


def coach_license_upload_to(instance, filename):
    """Store an uploaded coach license under a random name, keeping only a safe
    extension. Never trust the client-supplied filename (guards against path
    traversal, overwrites, and executable/content-type spoofing)."""
    ext = os.path.splitext(filename)[1].lower()
    if ext not in {'.jpg', '.jpeg', '.png', '.pdf'}:
        ext = ''
    return f'coach-licenses/{uuid4().hex}{ext}'


class Club(models.Model):
    """A football club/academy — the tenancy boundary.

    Each Club Coordinator owns exactly one club; every player, coach, and
    guardian they provision belongs to it. Isolation is single-sourced
    on `User.club`: a member's club is `user.club`, and a player's club is
    `player.user.club`. ADMIN / Django superusers have no club and are the only
    accounts that see across every club.
    """

    if TYPE_CHECKING:
        # Added dynamically by User.club's related_name at model setup time.
        members: RelatedManager['User']

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True)
    # Toggled by a superadmin; an inactive club's coordinator can be frozen out
    # without deleting any data.
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    # Club details maintained by Super Admin. Academic eligibility applies only
    # to school-affiliated clubs and is managed by the Club Coordinator.
    is_school_affiliated = models.BooleanField(default=False)
    school_name = models.CharField(max_length=150, blank=True)
    head_coach_name = models.CharField(max_length=150, blank=True)
    coach_license = models.FileField(
        upload_to=coach_license_upload_to,
        storage=SupabaseCoachLicenseStorage(),
        validators=[validate_coach_license_upload],
        null=True,
        blank=True,
    )
    cvfa_membership = models.CharField(max_length=80, blank=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        """Returns a readable club label for admin pages and diagnostics."""
        return self.name

    @property
    def coordinator(self):
        """The owning coordinator (a club has exactly one), or None."""
        return self.members.filter(role=Roles.COORDINATOR).first()

    @property
    def allows_academic_eligibility(self):
        """Whether status-only academic eligibility applies to this club."""
        return self.is_school_affiliated

    @property
    def club_type(self):
        """Expose the approved SCHOOL/INDEPENDENT label without new storage."""
        return ClubTypes.SCHOOL if self.is_school_affiliated else ClubTypes.INDEPENDENT


class ClubRegistrationEmailRecipient(models.Model):
    """An email address that receives new club-application alerts."""

    email = models.EmailField(unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='managed_club_registration_recipients',
    )

    class Meta:
        ordering = ['email']
        verbose_name = 'club registration email recipient'
        verbose_name_plural = 'club registration email recipients'

    def clean(self):
        """Normalize addresses before model-form uniqueness validation."""
        super().clean()
        if self.email:
            self.email = self.email.strip().lower()

    def save(self, *args, **kwargs):
        """Keep stored addresses normalized even when saved outside Django Admin."""
        if self.email:
            self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    def __str__(self):
        """Return the notification recipient address."""
        return self.email


class User(AbstractUser):
    # Guardian and Coach names use the same normalized one-letter initial.
    # Blank preserves existing rows and legacy Player accounts.
    if TYPE_CHECKING:
        # Django creates these from the FK and choices declarations at runtime.
        club_id: int | None

        def get_role_display(self) -> str: ...

    middle_initial = models.CharField(
        max_length=1,
        blank=True,
        null=True,
        default='',
    )
    mobile_number = models.CharField(
        max_length=13,
        blank=True,
        null=True,
        default='',
        db_index=True,
    )
    # Nullable so createsuperuser still works for the Django admin site;
    # every API user is provisioned with a Firebase UID.
    firebase_uid = models.CharField(
        max_length=128, unique=True, null=True, blank=True, db_index=True
    )
    role = models.CharField(max_length=20, choices=Roles.choices, default=Roles.PLAYER)
    # The club this account belongs to. Null for ADMIN / superusers (cross-club)
    # and for legacy rows created before multi-club tenancy existed. PROTECT
    # prevents deleting an occupied tenant and silently recreating club-less
    # members; clubs are deactivated instead of removed.
    club = models.ForeignKey(
        Club,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='members',
    )
    # Supabase Storage object path for mobile-account profile photos. Player
    # roster photos remain on PlayerProfile because that model owns the player
    # card; this field supplies the signed-in Coach profile header.
    profile_photo_path = models.CharField(
        max_length=255,
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = 'user'
        verbose_name_plural = 'users'
        constraints = [
            models.UniqueConstraint(
                fields=['club'],
                condition=models.Q(role=Roles.COORDINATOR),
                name='one_coordinator_per_club',
            ),
        ]

    def __str__(self):
        """Returns a readable user label for admin pages and diagnostics."""
        return f'{self.username} ({self.get_role_display()})'


class GuardianLinkManager(models.Manager):
    """Keep role/tenant invariants intact even for bulk service operations."""

    def bulk_create(self, objs, *args, **kwargs):
        """Validates every guardian link before inserting the batch."""
        for link in objs:
            link.full_clean()
        return super().bulk_create(objs, *args, **kwargs)


class PlayerRegistration(models.Model):
    """Receipt for one coordinator command; credentials are never persisted."""

    coordinator = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name='player_registrations'
    )
    request_key = models.UUIDField()
    payload_hash = models.CharField(max_length=64)
    player = models.OneToOneField(User, on_delete=models.PROTECT, related_name='registration')
    guardian = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name='registrations_as_guardian'
    )
    guardian_created = models.BooleanField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['coordinator', 'request_key'], name='unique_player_registration_request'
            ),
        ]


class MemberRegistration(models.Model):
    """Idempotency receipt for Coordinator-created Guardian/Coach accounts."""

    coordinator = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='member_registrations',
    )
    request_key = models.UUIDField()
    payload_hash = models.CharField(max_length=64)
    member = models.OneToOneField(
        User,
        on_delete=models.PROTECT,
        related_name='member_registration',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['coordinator', 'request_key'],
                name='unique_member_registration_request',
            ),
        ]


class FirebaseProvisioningCleanup(models.Model):
    """Failed compensation, retried by retry_provisioning_cleanup."""

    firebase_uid = models.CharField(max_length=128, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)


class GuardianLink(models.Model):
    if TYPE_CHECKING:
        # Django creates these raw FK id attributes from the fields below.
        guardian_id: int
        player_id: int

    guardian = models.ForeignKey(
        User,
        related_name='guardian_links',
        on_delete=models.CASCADE,
        limit_choices_to={'role': Roles.GUARDIAN},
    )
    player = models.ForeignKey(
        User,
        related_name='player_links',
        on_delete=models.CASCADE,
        limit_choices_to={'role': Roles.PLAYER},
    )
    created_at = models.DateTimeField(auto_now_add=True)

    objects = GuardianLinkManager()

    class Meta:
        unique_together = ('guardian', 'player')

    def clean(self):
        """Checks cross-field and relationship rules for the guardian link before accepting it."""
        errors = {}
        if self.guardian_id:
            if self.guardian.role != Roles.GUARDIAN:
                errors['guardian'] = 'The guardian account must have the Guardian role.'
            elif not self.guardian.is_active:
                errors['guardian'] = 'The guardian account must be active.'
            guardian_club = self.guardian.club
            if guardian_club is None:
                errors['guardian'] = 'The guardian must belong to a club.'
            elif not guardian_club.is_active:
                errors['guardian'] = 'The guardian club must be active.'
        if self.player_id:
            if self.player.role != Roles.PLAYER:
                errors['player'] = 'The player account must have the Player role.'
            elif not self.player.is_active:
                errors['player'] = 'The player account must be active.'
            player_club = self.player.club
            if player_club is None:
                errors['player'] = 'The player must belong to a club.'
            elif not player_club.is_active:
                errors['player'] = 'The player club must be active.'
        if self.guardian_id and self.player_id and self.guardian.club_id != self.player.club_id:
            errors['player'] = 'Guardian and player must belong to the same club.'
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        """Validates the guardian link before saving, including writes outside admin forms."""
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        """Returns a readable guardian link label for admin pages and diagnostics."""
        return f'{self.guardian.email} -> {self.player.email}'
