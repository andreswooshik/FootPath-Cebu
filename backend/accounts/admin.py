import json
import logging
from typing import Any, Protocol, cast

from django import forms
from django.contrib import admin, messages
from django.contrib.admin.options import IS_POPUP_VAR
from django.contrib.admin.utils import unquote
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import (
    AdminPasswordChangeForm,
    ReadOnlyPasswordHashWidget,
    UserChangeForm,
    UserCreationForm,
)
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import (
    get_default_password_validators,
    validate_password,
)
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import Http404, HttpResponseNotAllowed, HttpResponseRedirect, JsonResponse
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.html import escape, format_html

from .models import (
    Club,
    ClubRegistrationEmailRecipient,
    GuardianLink,
    Roles,
    User,
)
from .services import (
    link_or_create_firebase_user,
    provision_club_coordinator,
    provision_coordinator_firebase_identity,
    set_coordinator_firebase_disabled,
    set_firebase_password,
)
from .validators import sanitized_coach_license, validate_coach_license_upload

logger = logging.getLogger(__name__)


class _ActionChoicesSuper(Protocol):
    """The admin method supplied by the next class in the admin MRO."""

    def get_action_choices(self, request: Any, default_choices: Any = None) -> Any: ...


class _FormCleanSuper(Protocol):
    """The form clean method supplied by the next class in the form MRO."""

    def clean(self) -> dict[str, Any] | None: ...


class _UserValidationForm(Protocol):
    """ModelForm members used by the shared user validation mixin."""

    cleaned_data: dict[str, Any]
    instance: User

    def add_error(self, field: str | None, error: Any) -> None: ...


# This project authorizes by the custom User.role field (see accounts.permissions),
# not Django's Groups/Permissions. Hide Groups so the admin isn't cluttered with an
# unused system.
admin.site.unregister(Group)
admin.site.index_template = 'accounts/admin/index.html'

# Solid pill colour per role so the registry can be scanned at a glance. White text
# on a saturated background stays legible in both light and dark theme.
_ROLE_COLORS = {
    Roles.ADMIN: '#7C3AED',  # violet
    Roles.COORDINATOR: '#DB2777',  # rose
    Roles.COACH: '#EA580C',  # orange
    Roles.PLAYER: '#2563EB',  # blue
    Roles.GUARDIAN: '#059669',  # emerald
}

_PILL = (
    'display:inline-block;padding:2px 10px;border-radius:999px;'
    'font-size:11px;font-weight:600;letter-spacing:.02em;{extra}'
)


def uses_firebase_only_password(user):
    """Whether an account's sole password credential lives in Firebase."""
    return bool(user.firebase_uid) and (
        not user.is_staff and not user.is_superuser and user.role != Roles.COORDINATOR
    )


class BulkActionLabelMixin:
    """Replace the bulk-action dropdown's default '---------' with 'Bulk Actions'.

    Done server-side so the label is correct in the HTML from the start, rather
    than relying on JS to rewrite it after select2 has already rendered.
    """

    def get_action_choices(self, request, default_choices=None):
        """Labels the empty admin action option as Bulk Actions."""
        base = cast(_ActionChoicesSuper, super())
        return base.get_action_choices(request, default_choices=[('', 'Bulk Actions')])


class FootPathUserValidationMixin:
    """Keep manual Django-admin edits inside the approved hierarchy."""

    def clean(self):
        """Checks cross-field and relationship rules for the foot path user validation mixin

        before accepting it.
        """
        form = cast(_UserValidationForm, self)
        base = cast(_FormCleanSuper, super())
        cleaned = base.clean() or form.cleaned_data
        role = cleaned.get('role')
        club = cleaned.get('club')
        if role == Roles.PLAYER:
            raise forms.ValidationError(
                'Create Players through the dedicated player flow so their '
                'profile is created atomically.'
            )
        if role != Roles.ADMIN and club is None:
            form.add_error('club', 'Every club-member account needs a club.')
        if role == Roles.COORDINATOR and club:
            existing = User.objects.filter(club=club, role=Roles.COORDINATOR)
            if form.instance.pk:
                existing = existing.exclude(pk=form.instance.pk)
            if existing.exists():
                form.add_error('club', 'This club already has a coordinator.')
        return cleaned


class FootPathUserCreationForm(FootPathUserValidationMixin, UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'email', 'role', 'club')


class FirebasePasswordHashWidget(ReadOnlyPasswordHashWidget):
    """Describe Firebase credentials accurately in the Django admin detail UI."""

    def get_context(self, name, value, attrs):
        """Builds widget context for the Firebase-managed password display."""
        context = super().get_context(name, value, attrs)
        context['summary'] = [{'label': 'Password is managed by Firebase Authentication.'}]
        context['button_label'] = 'Set Firebase password'
        return context


class FootPathUserChangeForm(FootPathUserValidationMixin, UserChangeForm):
    def __init__(self, *args, **kwargs):
        """Initializes the foot path user change form fields and request-specific choices."""
        super().__init__(*args, **kwargs)
        if uses_firebase_only_password(self.instance):
            self.fields['password'].widget = FirebasePasswordHashWidget()

    class Meta(UserChangeForm.Meta):
        model = User


class FirebaseAdminPasswordChangeForm(AdminPasswordChangeForm):
    """Password form whose labels make the identity provider unambiguous."""

    def __init__(self, user, *args, **kwargs):
        """Initializes the firebase admin password change form fields and request-specific

        choices.
        """
        super().__init__(user, *args, **kwargs)
        # Firebase-only users must always set a Firebase password here. The
        # Django-only "disable password authentication" switch is irrelevant
        # and could otherwise result in an empty Firebase password update.
        self.fields.pop('usable_password', None)
        self.fields['password1'].required = True
        self.fields['password2'].required = True
        self.fields['password1'].label = 'New Firebase password'
        self.fields['password2'].label = 'Confirm Firebase password'


_COORDINATOR_PASSWORD_HELP = format_html(
    '<ul id="coordinator-password-requirements" '
    'class="fp-password-requirements" aria-live="polite">'
    '<li data-password-rule="similarity" class="is-unmet">'
    '{}</li>'
    '<li data-password-rule="minimum_length" class="is-unmet">'
    '{}</li>'
    '<li data-password-rule="common" class="is-unmet">'
    '{}</li>'
    '<li data-password-rule="numeric" class="is-unmet">'
    '{}</li>'
    '</ul>',
    'Not too similar to the coordinator name or email.',
    'Contains at least 8 characters.',
    'Not a commonly used password.',
    'Not entirely numeric.',
)


class ClubAdminForm(forms.ModelForm):
    """Create the club and its required Coordinator in one admin form."""

    coordinator_name = forms.CharField(
        max_length=150,
        label='Coordinator name',
        help_text='The person who will manage this club.',
    )
    coordinator_email = forms.EmailField(
        label='Coordinator email',
        help_text='This email will also be the Coordinator username.',
    )
    coordinator_password1 = forms.CharField(
        label='Coordinator password',
        strip=False,
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
        help_text=_COORDINATOR_PASSWORD_HELP,
    )
    coordinator_password2 = forms.CharField(
        label='Confirm coordinator password',
        strip=False,
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
        help_text=format_html(
            '<span id="coordinator-password-match" '
            'class="fp-password-match is-pending" aria-live="polite">'
            '{}</span>',
            'Enter the same password again.',
        ),
    )

    class Meta:
        model = Club
        fields = '__all__'

    def __init__(self, *args, **kwargs):
        """Initializes the club admin form fields and request-specific choices."""
        super().__init__(*args, **kwargs)
        self.needs_coordinator = not self.instance.pk or self.instance.coordinator is None
        for field_name in (
            'coordinator_name',
            'coordinator_email',
            'coordinator_password1',
            'coordinator_password2',
        ):
            self.fields[field_name].required = self.needs_coordinator
        if self.needs_coordinator:
            self.fields['coordinator_password1'].widget.attrs['data-password-check-url'] = reverse(
                'admin:accounts_club_password_check'
            )

    def clean_coach_license(self):
        upload = self.cleaned_data.get('coach_license')
        if not upload or getattr(upload, '_committed', False):
            return upload
        validate_coach_license_upload(upload)
        return sanitized_coach_license(upload)

    def clean_coordinator_email(self):
        """Checks and normalizes coordinator email for club admin."""
        email = self.cleaned_data.get('coordinator_email', '').strip().lower()
        if not self.needs_coordinator or not email:
            return email
        if User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email)).exists():
            raise forms.ValidationError('An account already uses this Coordinator email.')
        return email

    def clean(self):
        """Checks cross-field and relationship rules for the club admin form before accepting it."""
        cleaned = super().clean()
        if not self.needs_coordinator:
            return cleaned

        password1 = cleaned.get('coordinator_password1')
        password2 = cleaned.get('coordinator_password2')
        if password1 and password2 and password1 != password2:
            self.add_error(
                'coordinator_password2',
                'The two coordinator passwords do not match.',
            )

        if password1:
            name_parts = cleaned.get('coordinator_name', '').strip().split(None, 1)
            coordinator = User(
                username=cleaned.get('coordinator_email', ''),
                email=cleaned.get('coordinator_email', ''),
                first_name=name_parts[0] if name_parts else '',
                last_name=name_parts[1] if len(name_parts) > 1 else '',
                role=Roles.COORDINATOR,
            )
            try:
                validate_password(password1, user=coordinator)
            except ValidationError as exc:
                self.add_error('coordinator_password1', exc)
        return cleaned


@admin.register(User)
class CustomUserAdmin(BulkActionLabelMixin, UserAdmin):
    add_form = FootPathUserCreationForm
    form = FootPathUserChangeForm
    list_display = ('email', 'full_name', 'role_badge', 'club', 'status_chip', 'access_chip')
    list_display_links = ('email',)
    list_filter = ('role', 'club', 'is_active', 'is_staff')
    ordering = ('email',)
    search_fields = ('username', 'email', 'firebase_uid')
    autocomplete_fields = ('club',)
    actions = ['approve_coordinators']

    # Rebuilt from scratch (rather than appending to UserAdmin.fieldsets) to drop
    # the groups / user_permissions dual-listbox widgets this project never uses.
    fieldsets = (
        ('Account', {'fields': ('username', 'password')}),
        ('Personal info', {'fields': ('first_name', 'last_name', 'email')}),
        ('Role & Club', {'fields': ('role', 'club', 'firebase_uid')}),
        # Account activation is controlled by the explicit approval actions.
        # Hiding the raw checkbox prevents accidental lockouts/deactivations.
        ('Access', {'fields': ('is_staff', 'is_superuser')}),
        ('Important dates', {'fields': ('last_login', 'date_joined')}),
    )
    add_fieldsets = (
        (
            None,
            {
                'classes': ('wide',),
                'fields': ('username', 'email', 'password1', 'password2', 'role', 'club'),
            },
        ),
    )

    def user_change_password(self, request, id, form_url=''):
        """Route Firebase-only admin password changes to Firebase Auth.

        ``UserAdmin`` normally saves to the local ``password`` column. For
        app accounts that would create a second, unusable login credential.
        Keep Django's normal view for portal/admin accounts and provide an
        equivalent, explicitly labelled view for Firebase-only accounts.
        """
        user = self.get_object(request, unquote(id))
        if user is None:
            raise Http404('User does not exist.')
        if not uses_firebase_only_password(user):
            return super().user_change_password(request, id, form_url)
        if not self.has_change_permission(request, user):
            raise PermissionDenied

        if request.method == 'POST':
            form = FirebaseAdminPasswordChangeForm(user, request.POST)
            if form.is_valid():
                try:
                    set_firebase_password(user, password=form.cleaned_data['password1'])
                except Exception:
                    form.add_error(
                        None,
                        'The Firebase password could not be updated. No password was changed.',
                    )
                else:
                    change_message = self.construct_change_message(request, form, ())
                    self.log_change(request, user, change_message)
                    self.message_user(
                        request,
                        'Firebase password updated successfully.',
                        level=messages.SUCCESS,
                    )
                    return HttpResponseRedirect(
                        reverse(
                            f'{self.admin_site.name}:{user._meta.app_label}_'
                            f'{user._meta.model_name}_change',
                            args=(user.pk,),
                        )
                    )
        else:
            form = FirebaseAdminPasswordChangeForm(user)

        fieldsets = [(None, {'fields': list(form.fields)})]
        context = {
            'title': f'Set Firebase password: {escape(user.get_username())}',
            'adminForm': admin.helpers.AdminForm(form, fieldsets, {}),
            'form_url': form_url,
            'form': form,
            'is_popup': IS_POPUP_VAR in request.POST or IS_POPUP_VAR in request.GET,
            'is_popup_var': IS_POPUP_VAR,
            'add': True,
            'change': False,
            'has_delete_permission': False,
            'has_change_permission': True,
            'has_absolute_url': False,
            'opts': self.opts,
            'original': user,
            'save_as': False,
            'show_save': True,
            **self.admin_site.each_context(request),
        }
        request.current_app = self.admin_site.name
        return TemplateResponse(
            request,
            self.change_user_password_template or 'admin/auth/user/change_password.html',
            context,
        )

    @admin.action(description='Approve selected coordinators (activate login)')
    def approve_coordinators(self, request, queryset):
        """Super Admin activation gate for coordinator accounts.

        A coordinator signs up with both credentials disabled. Firebase is
        enabled before the database account, so a failed remote update leaves
        the application safely pending.
        """
        pending = list(queryset.filter(role=Roles.COORDINATOR, is_active=False))
        approved = 0
        for coordinator in pending:
            try:
                set_coordinator_firebase_disabled(coordinator, disabled=False)
            except Exception as exc:
                self.message_user(
                    request,
                    f'{coordinator.email}: mobile identity could not be enabled: {exc}',
                    level=messages.ERROR,
                )
                continue
            with transaction.atomic():
                if coordinator.club_id and not coordinator.club.is_active:
                    coordinator.club.is_active = True
                    coordinator.club.save(update_fields=['is_active'])
                coordinator.is_active = True
                coordinator.save(update_fields=['is_active'])
            approved += 1
        if approved:
            self.message_user(
                request,
                f'Approved and activated {approved} coordinator account(s).',
                level=messages.SUCCESS,
            )
        else:
            self.message_user(
                request,
                'No pending coordinator accounts were in the selection.',
                level=messages.WARNING,
            )

    def save_model(self, request, obj, form, change):
        """Auto-sync a Firebase identity when an Admin creates an app account.

        Creating a User here normally writes only a DB row, so the account has
        no Firebase identity and can't log into the app (that is how a
        firebase_uid ends up NULL). For a NEW, non-Django-admin account with an
        email, we create/link a Firebase account and stamp firebase_uid — the
        same provisioning the /api/admin/users/ endpoint does. The password
        typed in the add form becomes the Firebase password, so the account
        works in the app immediately.
        """
        if not change and obj.role == Roles.PLAYER:
            raise forms.ValidationError('Create Players through the dedicated player flow.')
        if obj.role != Roles.ADMIN and obj.club_id is None:
            raise forms.ValidationError('Every club-member account needs a club.')
        super().save_model(request, obj, form, change)

        # Only newly-created app accounts. Coordinators keep both their Django
        # portal password and a Firebase mobile identity.
        if change or obj.firebase_uid or obj.is_staff or obj.is_superuser:
            return
        if not obj.email:
            self.message_user(
                request,
                f'{obj.username}: no email set, so it was NOT synced to Firebase '
                'and cannot log into the app. Add an email and re-save to sync.',
                level=messages.WARNING,
            )
            return

        try:
            if obj.role == Roles.COORDINATOR:
                temp_password = None
                firebase_created = provision_coordinator_firebase_identity(
                    obj,
                    password=form.cleaned_data.get('password1'),
                    disabled=not obj.is_active,
                )
            else:
                firebase_created = False
                temp_password = link_or_create_firebase_user(
                    obj, password=form.cleaned_data.get('password1')
                )
                obj.save(update_fields=['firebase_uid', 'password'])
        except Exception as exc:  # keep the admin resilient to Firebase errors
            self.message_user(
                request,
                f'Saved locally, but Firebase sync failed: {exc}. The user '
                'cannot log into the app until this is resolved.',
                level=messages.ERROR,
            )
            return

        if firebase_created or temp_password is not None:
            self.message_user(
                request,
                f'Synced to Firebase. App login → {obj.email} / the password you set.',
                level=messages.SUCCESS,
            )
        else:
            self.message_user(
                request,
                f'Linked to the existing Firebase account for {obj.email} '
                '(its password was left unchanged).',
                level=messages.SUCCESS,
            )

    @admin.display(description='Name')
    def full_name(self, obj):
        """Displays the account full name in the admin member list."""
        return f'{obj.first_name} {obj.last_name}'.strip() or '—'

    @admin.display(description='Role', ordering='role')
    def role_badge(self, obj):
        """Renders the account role as a colored admin badge."""
        color = _ROLE_COLORS.get(obj.role, '#475569')
        return format_html(
            '<span style="{}">{}</span>',
            _PILL.format(extra=f'color:#fff;background:{color};'),
            obj.get_role_display(),
        )

    @admin.display(description='Status', ordering='is_active')
    def status_chip(self, obj):
        """Renders account activity status in the admin member list."""
        if obj.is_active:
            style = _PILL.format(extra='color:#10B981;background:rgba(16,185,129,.15);')
            label = '● Active'
        else:
            style = _PILL.format(extra='color:#94A3B8;background:rgba(148,163,184,.18);')
            label = '○ Inactive'
        return format_html('<span style="{}">{}</span>', style, label)

    @admin.display(description='Access', ordering='is_staff')
    def access_chip(self, obj):
        """Renders account access status in the admin member list."""
        if obj.is_superuser:
            style = _PILL.format(extra='color:#7C3AED;background:rgba(124,58,237,.15);')
            label = 'Superuser'
        elif obj.is_staff:
            style = _PILL.format(extra='color:#0EA5E9;background:rgba(14,165,233,.15);')
            label = 'Staff'
        else:
            return format_html('<span style="color:#64748B;">—</span>')
        return format_html('<span style="{}">{}</span>', style, label)


@admin.register(GuardianLink)
class GuardianLinkAdmin(BulkActionLabelMixin, admin.ModelAdmin):
    list_display = ('guardian', 'player', 'created_at')
    search_fields = (
        'guardian__email',
        'player__email',
        'guardian__username',
        'player__username',
    )
    autocomplete_fields = ('guardian', 'player')
    readonly_fields = ('created_at',)


class ClubRegistrationStatusFilter(admin.SimpleListFilter):
    """Filter the existing registry by its derived application state."""

    title = 'Application status'
    parameter_name = 'registration_state'

    def lookups(self, request, model_admin):
        """Offer the existing derived application states as registry filters."""
        return (
            ('PENDING', 'Pending'),
            ('APPROVED', 'Approved'),
            ('NOT_APPROVED', 'Not approved'),
            ('INCOMPLETE', 'Incomplete'),
        )

    def queryset(self, request, queryset):
        """Read the selected state through the club and Coordinator active flags."""
        state = self.value()
        if state == 'INCOMPLETE':
            return queryset.exclude(members__role=Roles.COORDINATOR)
        if state == 'NOT_APPROVED':
            return queryset.filter(is_active=False, members__role=Roles.COORDINATOR)
        if state in ('PENDING', 'APPROVED'):
            return queryset.filter(
                is_active=True,
                members__role=Roles.COORDINATOR,
                members__is_active=state == 'APPROVED',
            )
        return queryset


@admin.register(Club)
class ClubAdmin(BulkActionLabelMixin, admin.ModelAdmin):
    form = ClubAdminForm
    change_form_template = 'admin/accounts/club/change_form.html'
    list_display = (
        'name',
        'coordinator_email',
        'registration_status',
        'member_count',
        'school_chip',
        'active_chip',
        'created_at',
    )
    list_filter = (ClubRegistrationStatusFilter, 'is_active', 'is_school_affiliated')
    search_fields = ('name', 'slug', 'head_coach_name', 'cvfa_membership')
    prepopulated_fields = {'slug': ('name',)}
    readonly_fields = ('created_at',)
    # Approval/deactivation is performed with the named bulk actions below;
    # do not expose Django's ambiguous raw "Is active" checkbox.
    exclude = ('is_active',)
    actions = ('approve_registrations', 'disapprove_registrations')

    class Media:
        js = ('footpath/club_review.js',)

    def has_review_permission(self, request, obj=None):
        """Require the existing Super Admin role and Django change permission."""
        user = request.user
        return (
            user.is_authenticated
            and user.is_active
            and user.is_staff
            and user.role == Roles.ADMIN
            and self.has_change_permission(request, obj)
        )

    def get_actions(self, request):
        """Expose the existing club lifecycle actions only to authorized reviewers."""
        actions = super().get_actions(request)
        if not self.has_review_permission(request):
            actions.pop('approve_registrations', None)
            actions.pop('disapprove_registrations', None)
        return actions

    @staticmethod
    def _registration_state(club):
        """Return the review state represented by the existing account flags."""
        if club is None:
            return 'INCOMPLETE'
        coordinator = club.coordinator
        if coordinator is None:
            return 'INCOMPLETE'
        if not club.is_active:
            return 'NOT_APPROVED'
        if not coordinator.is_active:
            return 'PENDING'
        return 'APPROVED'

    def get_readonly_fields(self, request, obj=None):
        """Keep an applicant's submitted evidence immutable during review."""
        if self._registration_state(obj) == 'PENDING':
            return (
                'name',
                'slug',
                'is_school_affiliated',
                'school_name',
                'head_coach_name',
                'coach_license',
                'cvfa_membership',
                'created_at',
            )
        return self.readonly_fields

    def get_prepopulated_fields(self, request, obj=None):
        # A prepopulation script cannot target the read-only slug shown while
        # reviewing a pending application.
        """Selects automatic field population appropriate to the club registration state."""
        if self._registration_state(obj) == 'PENDING':
            return {}
        return super().get_prepopulated_fields(request, obj)

    def changeform_view(self, request, object_id=None, form_url='', extra_context=None):
        """Handles club registration decisions submitted from the admin change form."""
        club = self.get_object(request, object_id) if object_id else None
        decision = None
        if request.method == 'POST':
            if '_approve_application' in request.POST:
                decision = 'approve'
            elif '_not_approve_application' in request.POST:
                decision = 'not_approve'

        if club is not None and decision is not None:
            if not self.has_review_permission(request, club):
                raise PermissionDenied
            if self._registration_state(club) != 'PENDING':
                self.message_user(
                    request,
                    'This club application has already been reviewed.',
                    level=messages.WARNING,
                )
            elif request.POST.get('_confirm_application') != '1':
                # Progressive enhancement: even without JavaScript the first
                # button press only renders confirmation and performs no writes.
                approving = decision == 'approve'
                return TemplateResponse(
                    request,
                    'admin/accounts/club/review_confirmation.html',
                    {
                        **self.admin_site.each_context(request),
                        'opts': self.model._meta,
                        'original': club,
                        'title': 'Approve Club Application?'
                        if approving
                        else 'Reject Club Application?',
                        'decision_field': (
                            '_approve_application' if approving else '_not_approve_application'
                        ),
                        'approving': approving,
                        'media': self.media,
                    },
                )
            elif decision == 'approve':
                self.approve_registrations(
                    request, Club.objects.filter(pk=club.pk), pending_only=True
                )
            else:
                self.disapprove_registrations(
                    request, Club.objects.filter(pk=club.pk), pending_only=True
                )
            return HttpResponseRedirect(request.path)

        context = {
            'is_pending_application': self._registration_state(club) == 'PENDING',
            'registration_state': self._registration_state(club),
            'has_review_permission': self.has_review_permission(request, club),
            **(extra_context or {}),
        }
        return super().changeform_view(
            request,
            object_id=object_id,
            form_url=form_url,
            extra_context=context,
        )

    def get_urls(self):
        """Registers the additional club management routes on the admin site."""
        custom_urls = [
            path(
                'password-check/',
                self.admin_site.admin_view(self.password_check_view),
                name='accounts_club_password_check',
            ),
        ]
        return custom_urls + super().get_urls()

    def get_fieldsets(self, request, obj=None) -> Any:
        """Arranges the club fields shown by the admin change form."""
        club_fields = (
            'name',
            'slug',
            'is_school_affiliated',
            'school_name',
            'head_coach_name',
            'coach_license',
            'cvfa_membership',
        )
        needs_coordinator = obj is None or obj.coordinator is None
        if not needs_coordinator:
            return (('Club details', {'fields': club_fields + ('created_at',)}),)
        fieldsets = [
            (
                'Club details',
                {'fields': club_fields + (('created_at',) if obj else ())},
            ),
            (
                'Coordinator account',
                {
                    'fields': (
                        'coordinator_name',
                        'coordinator_email',
                        'coordinator_password1',
                        'coordinator_password2',
                    ),
                    'description': (
                        'This account will be created as the Club Coordinator '
                        'and assigned to the new club automatically.'
                    ),
                },
            ),
        ]
        return tuple(fieldsets)

    def password_check_view(self, request):
        """Return exact Django password-validator states for live feedback."""
        if request.method != 'POST':
            return HttpResponseNotAllowed(['POST'])
        try:
            payload = json.loads(request.body or b'{}')
        except (json.JSONDecodeError, UnicodeDecodeError):
            return JsonResponse({'error': 'Invalid request.'}, status=400)

        password = str(payload.get('password', ''))
        email = str(payload.get('email', '')).strip().lower()
        name_parts = str(payload.get('name', '')).strip().split(None, 1)
        coordinator = User(
            username=email,
            email=email,
            first_name=name_parts[0] if name_parts else '',
            last_name=name_parts[1] if len(name_parts) > 1 else '',
            role=Roles.COORDINATOR,
        )
        rule_names = {
            'UserAttributeSimilarityValidator': 'similarity',
            'MinimumLengthValidator': 'minimum_length',
            'CommonPasswordValidator': 'common',
            'NumericPasswordValidator': 'numeric',
        }
        rules = {rule_name: False for rule_name in rule_names.values()}
        if password:
            for validator in get_default_password_validators():
                rule_name = rule_names.get(type(validator).__name__)
                if rule_name is None:
                    continue
                try:
                    cast(Any, validator).validate(password, user=coordinator)
                except ValidationError:
                    rules[rule_name] = False
                else:
                    rules[rule_name] = True
        return JsonResponse({'rules': rules})

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        """Saves the club and provisions its coordinator when supplied by the admin form."""
        needs_coordinator = not change or obj.coordinator is None
        super().save_model(request, obj, form, change)
        if not needs_coordinator:
            return

        name_parts = form.cleaned_data['coordinator_name'].strip().split(None, 1)
        provision_club_coordinator(
            email=form.cleaned_data['coordinator_email'],
            first_name=name_parts[0],
            last_name=name_parts[1] if len(name_parts) > 1 else '',
            club=obj,
            password=form.cleaned_data['coordinator_password1'],
            is_active=True,
        )
        self.message_user(
            request,
            'The Club Coordinator account was created and linked to this club.',
            level=messages.SUCCESS,
        )

    def has_delete_permission(self, request, obj=None):
        """Clubs are durable tenant boundaries; deactivate them instead."""
        return False

    @admin.action(description='Activate selected clubs and coordinators')
    def approve_registrations(self, request, queryset, *, pending_only=False):
        """Approve clubs and activate their pending coordinator logins."""
        if not self.has_review_permission(request):
            raise PermissionDenied
        approved = 0
        for club_id in queryset.values_list('pk', flat=True):
            identity_updated = False
            coordinator: User | None = None
            was_disabled = False
            try:
                with transaction.atomic():
                    club = Club.objects.select_for_update().get(pk=club_id)
                    coordinator = (
                        User.objects.select_for_update()
                        .filter(club=club, role=Roles.COORDINATOR)
                        .first()
                    )
                    if coordinator is None:
                        continue
                    # Recheck after acquiring the locks, including requests from
                    # another tab or another administrator that were already in flight.
                    if pending_only and (not club.is_active or coordinator.is_active):
                        self.message_user(
                            request,
                            'This club application has already been reviewed.',
                            level=messages.WARNING,
                        )
                        continue
                    if club.is_active and coordinator.is_active:
                        continue
                    was_disabled = not coordinator.is_active
                    set_coordinator_firebase_disabled(coordinator, disabled=False)
                    identity_updated = True
                    club.is_active = True
                    club.save(update_fields=['is_active'])
                    coordinator.is_active = True
                    coordinator.save(update_fields=['is_active'])
            except Exception:
                logger.exception('Club application approval failed for club %s', club_id)
                if identity_updated and coordinator is not None:
                    self._restore_coordinator_identity(coordinator, disabled=was_disabled)
                self.message_user(
                    request,
                    'Club application approval failed. No approval was saved. Please try again.',
                    level=messages.ERROR,
                )
                continue
            approved += 1
        if approved:
            self.message_user(
                request,
                'Club application approved successfully.'
                if pending_only
                else f'Approved and activated {approved} club application(s).',
                level=messages.SUCCESS,
            )
        return approved

    @admin.action(description='Deactivate selected clubs and coordinators')
    def disapprove_registrations(self, request, queryset, *, pending_only=False):
        """Deactivate clubs and prevent their coordinators from logging in."""
        if not self.has_review_permission(request):
            raise PermissionDenied
        disapproved = 0
        for club_id in queryset.values_list('pk', flat=True):
            identity_updated = False
            coordinator: User | None = None
            was_disabled = False
            try:
                with transaction.atomic():
                    club = Club.objects.select_for_update().get(pk=club_id)
                    coordinator = (
                        User.objects.select_for_update()
                        .filter(club=club, role=Roles.COORDINATOR)
                        .first()
                    )
                    if coordinator is None:
                        continue
                    if pending_only and (not club.is_active or coordinator.is_active):
                        self.message_user(
                            request,
                            'This club application has already been reviewed.',
                            level=messages.WARNING,
                        )
                        continue
                    if not club.is_active and not coordinator.is_active:
                        continue
                    was_disabled = not coordinator.is_active
                    set_coordinator_firebase_disabled(coordinator, disabled=True)
                    identity_updated = True
                    club.is_active = False
                    club.save(update_fields=['is_active'])
                    coordinator.is_active = False
                    coordinator.save(update_fields=['is_active'])
            except Exception:
                logger.exception('Club application rejection failed for club %s', club_id)
                if identity_updated and coordinator is not None:
                    self._restore_coordinator_identity(coordinator, disabled=was_disabled)
                self.message_user(
                    request,
                    'Club application rejection failed. No rejection was saved. Please try again.',
                    level=messages.ERROR,
                )
                continue
            disapproved += 1
        if disapproved:
            self.message_user(
                request,
                'Club application rejected successfully.'
                if pending_only
                else f'Marked {disapproved} club application(s) as not approved.',
                level=messages.SUCCESS,
            )
        return disapproved

    @staticmethod
    def _restore_coordinator_identity(coordinator, *, disabled):
        """Compensate a Firebase change if the local transaction failed."""
        try:
            set_coordinator_firebase_disabled(coordinator, disabled=disabled)
        except Exception:
            # Firebase and Django cannot share a transaction. Local inactive
            # user/club checks still deny access if compensation is unavailable.
            logger.exception('Could not restore Firebase state for coordinator %s', coordinator.pk)

    @admin.display(description='Coordinator')
    def coordinator_email(self, obj):
        """Displays the coordinator contact address in the club admin list."""
        coordinator = obj.coordinator
        return coordinator.email if coordinator else '—'

    @admin.display(description='Status')
    def registration_status(self, obj):
        """Renders the club registration review status as an admin badge."""
        coordinator = obj.coordinator
        if coordinator is None:
            label, color = 'Incomplete', '#64748B'
        elif not obj.is_active:
            label, color = 'Not approved', '#DC2626'
        elif not coordinator.is_active:
            label, color = 'Pending', '#D97706'
        else:
            label, color = 'Approved', '#059669'
        style = _PILL.format(extra=f'color:{color};background:{color}1A;')
        return format_html('<span style="{}">{}</span>', style, label)

    @admin.display(description='Club type', ordering='is_school_affiliated')
    def school_chip(self, obj):
        """Displays whether the club is school-affiliated."""
        if obj.is_school_affiliated:
            style = _PILL.format(extra='color:#0D9488;background:rgba(13,148,136,.15);')
            return format_html(
                '<span style="{}">{}</span>', style, obj.school_name or 'School Club'
            )
        return format_html('<span style="color:#64748B;">Independent Club</span>')

    @admin.display(description='Members')
    def member_count(self, obj):
        """Counts club members for the admin club list."""
        return obj.members.count()

    @admin.display(description='Status', ordering='is_active')
    def active_chip(self, obj):
        """Displays whether the club is active."""
        if obj.is_active:
            style = _PILL.format(extra='color:#10B981;background:rgba(16,185,129,.15);')
            label = '● Active'
        else:
            style = _PILL.format(extra='color:#94A3B8;background:rgba(148,163,184,.18);')
            label = '○ Inactive'
        return format_html('<span style="{}">{}</span>', style, label)


@admin.register(ClubRegistrationEmailRecipient)
class ClubRegistrationEmailRecipientAdmin(admin.ModelAdmin):
    list_display = ('email', 'is_active', 'created_at', 'created_by')
    list_filter = ('is_active',)
    search_fields = ('email',)
    readonly_fields = ('created_at', 'created_by')

    @staticmethod
    def _is_super_admin(request):
        user = request.user
        return (
            user.is_authenticated and user.is_active and user.is_staff and user.role == Roles.ADMIN
        )

    def has_module_permission(self, request):
        return self._is_super_admin(request)

    def has_view_permission(self, request, obj=None):
        return self._is_super_admin(request)

    def has_add_permission(self, request):
        return self._is_super_admin(request)

    def has_change_permission(self, request, obj=None):
        return self._is_super_admin(request)

    def has_delete_permission(self, request, obj=None):
        return self._is_super_admin(request)

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
