"""Portal forms — the input-validation boundary for the web surfaces.

Each account-creation form is scoped to the coordinator's club: the guardian /
player pickers only ever offer members of `club`, and the club is never taken
from form input (it is derived from `request.user.club` server-side).
"""

from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.password_validation import validate_password

from academy.models import (
    AgeTier,
    FixtureStatus,
    TournamentAgeBracket,
    TournamentFixture,
    TournamentSquadStatus,
)
from academy.serializers import TournamentFixtureResultWriteSerializer
from academy.storage import validate_tournament_document
from accounts.models import Club, Roles, User
from accounts.validators import (
    COACH_LICENSE_MAX_BYTES,
    sanitized_coach_license,
    validate_coach_license_upload,
)

# Coach-license upload guardrails (public, unauthenticated form — keep tight).


class PortalAuthenticationForm(AuthenticationForm):
    """Session-login form with browser-friendly identity metadata."""

    def __init__(self, *args, **kwargs):
        """Initializes the portal authentication form fields and request-specific choices."""
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update(
            {
                'autocomplete': 'username',
                'autofocus': True,
                'inputmode': 'email',
                'placeholder': 'name@example.com',
            }
        )
        self.fields['password'].widget.attrs.update(
            {
                'autocomplete': 'current-password',
                'placeholder': 'Enter your password',
            }
        )


class CoordinatorSignupForm(forms.Form):
    """Public club application form for a pending coordinator account."""

    club_name = forms.CharField(max_length=120, label='Club name')
    coordinator_name = forms.CharField(max_length=150, label='Name of the coordinator')
    head_coach_name = forms.CharField(max_length=150, label='Head coach name')
    coach_license = forms.FileField(
        label='Coach license',
        help_text='JPG, PNG or PDF, max 50 MB.',
        validators=[validate_coach_license_upload],
    )
    cvfa_membership = forms.CharField(max_length=80, label='CVFA membership number')
    is_school_affiliated = forms.BooleanField(
        required=False,
        label='This club is affiliated with a school',
    )
    school_name = forms.CharField(
        max_length=150,
        required=False,
        label='School name (if affiliated)',
    )
    email = forms.EmailField(label='Coordinator email')
    password1 = forms.CharField(widget=forms.PasswordInput, label='Password')
    password2 = forms.CharField(widget=forms.PasswordInput, label='Confirm password')

    def __init__(
        self,
        *args,
        coach_license_max_bytes=COACH_LICENSE_MAX_BYTES,
        **kwargs,
    ):
        """Initializes the coordinator signup form fields and request-specific choices."""
        super().__init__(*args, **kwargs)
        self.coach_license_max_bytes = coach_license_max_bytes
        max_mb = coach_license_max_bytes // (1024 * 1024)
        self.fields['coach_license'].help_text = f'JPG, PNG or PDF, max {max_mb} MB.'
        self.fields['coach_license'].validators = [
            lambda upload: validate_coach_license_upload(
                upload,
                max_bytes=coach_license_max_bytes,
            )
        ]
        self.fields['email'].widget.attrs['autocomplete'] = 'email'
        self.fields['coordinator_name'].widget.attrs['autocomplete'] = 'name'
        self.fields['password1'].widget.attrs['autocomplete'] = 'new-password'
        self.fields['password2'].widget.attrs['autocomplete'] = 'new-password'

    def clean_email(self):
        """Checks and normalizes email for coordinator signup."""
        email = self.cleaned_data['email'].strip().lower()
        # Generic wording avoids confirming which emails are registered
        # (OWASP A07 — user enumeration).
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('This email cannot be used.')
        return email

    def clean_coach_license(self):
        """Checks and normalizes coach license for coordinator signup."""
        return sanitized_coach_license(
            self.cleaned_data['coach_license'],
            max_bytes=self.coach_license_max_bytes,
        )

    def clean_club_name(self):
        """Checks and normalizes club name for coordinator signup."""
        name = self.cleaned_data['club_name'].strip()
        if Club.objects.filter(name__iexact=name).exists():
            raise forms.ValidationError('A club with this name already exists.')
        return name

    def clean_password1(self):
        """Checks and normalizes password1 for coordinator signup."""
        password = self.cleaned_data['password1']
        validate_password(password)  # honours AUTH_PASSWORD_VALIDATORS
        return password

    def clean(self):
        """Checks cross-field and relationship rules for the coordinator signup form before

        accepting it.
        """
        cleaned = super().clean()
        p1, p2 = cleaned.get('password1'), cleaned.get('password2')
        if p1 and p2 and p1 != p2:
            self.add_error('password2', 'The two passwords do not match.')
        if cleaned.get('is_school_affiliated') and not cleaned.get('school_name'):
            self.add_error('school_name', 'Enter the school name for an affiliated club.')
        return cleaned


class _BaseCreateAccountForm(forms.Form):
    """Common identity fields for every coordinator-created account.

    Accepts (and ignores, unless a subclass uses it) a `club` kwarg so the view
    can instantiate every form uniformly.
    """

    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField()

    def __init__(self, *args, club=None, **kwargs):
        """Initializes the base create account form fields and request-specific choices."""
        self.club = club
        super().__init__(*args, **kwargs)

    def clean_email(self):
        """Checks and normalizes email for base create account."""
        email = self.cleaned_data['email'].strip().lower()
        if not email:
            return ''
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email


class CreateCoachForm(_BaseCreateAccountForm):
    """Coach = a mobile-app (Firebase) account, no extra profile."""

    middle_initial = forms.RegexField(
        regex=r'^[A-Za-z]\.?$',
        max_length=2,
        required=False,
        error_messages={'invalid': 'Enter one letter for the middle initial.'},
    )


class CreatePlayerForm(_BaseCreateAccountForm):
    email = None
    middle_initial = forms.CharField(max_length=5, required=False)
    date_of_birth = forms.DateField(widget=forms.DateInput(attrs={'type': 'date'}))
    guardian = forms.ModelChoiceField(
        queryset=User.objects.none(),
        required=True,
        help_text='Every player profile must be linked to a Guardian in this club.',
    )

    def __init__(self, *args, **kwargs):
        """Initializes the create player form fields and request-specific choices."""
        super().__init__(*args, **kwargs)
        if self.club is not None:
            self.fields['guardian'].queryset = User.objects.filter(
                role=Roles.GUARDIAN, club=self.club
            ).order_by('last_name', 'first_name')
        self.fields['guardian'].label_from_instance = _user_label

    def clean(self):
        """Checks cross-field and relationship rules for the create player form before accepting

        it.
        """
        cleaned = super().clean()
        supplied_email = self.data.get('email') or self.data.get(self.add_prefix('email'))
        if supplied_email:
            raise forms.ValidationError('Player profiles do not have a separate login email.')
        return cleaned


class CreateGuardianForm(_BaseCreateAccountForm):
    middle_initial = forms.RegexField(
        regex=r'^[A-Za-z]\.?$',
        max_length=2,
        required=False,
        error_messages={'invalid': 'Enter one letter for the middle initial.'},
    )
    player = forms.ModelChoiceField(
        queryset=User.objects.none(),
        required=False,
        help_text='Optionally link an existing player in your club.',
    )

    def __init__(self, *args, **kwargs):
        """Initializes the create guardian form fields and request-specific choices."""
        super().__init__(*args, **kwargs)
        if self.club is not None:
            self.fields['player'].queryset = User.objects.filter(
                role=Roles.PLAYER, club=self.club
            ).order_by('last_name', 'first_name')
        self.fields['player'].label_from_instance = _user_label


class GuardianLinkForm(forms.Form):
    """Link one guardian to unlinked players in the coordinator's club."""

    guardian = forms.ModelChoiceField(queryset=User.objects.none())
    players = forms.ModelMultipleChoiceField(
        queryset=User.objects.none(),
        label='Players',
        help_text='Select one or more players. Already linked players are hidden.',
        widget=forms.SelectMultiple(attrs={'size': 6}),
    )

    def __init__(self, *args, club=None, **kwargs):
        """Initializes the guardian link form fields and request-specific choices."""
        super().__init__(*args, **kwargs)
        if club is not None:
            self.fields['guardian'].queryset = User.objects.filter(
                role=Roles.GUARDIAN, club=club, is_active=True
            ).order_by('last_name', 'first_name')
            self.fields['players'].queryset = User.objects.filter(
                role=Roles.PLAYER,
                club=club,
                is_active=True,
                player_links__isnull=True,
            ).order_by('last_name', 'first_name')
        self.fields['guardian'].label_from_instance = _user_label
        self.fields['players'].label_from_instance = _user_label


def _validate_schedule_file(upload):
    try:
        validate_tournament_document(upload)
    except ValueError as exc:
        raise forms.ValidationError(str(exc)) from exc


class TournamentScheduleForm(forms.Form):
    title = forms.CharField(
        max_length=120,
        label='Tournament name',
        widget=forms.TextInput(attrs={'placeholder': 'e.g. Cebu Youth Cup 2026'}),
    )
    starts_on = forms.DateField(
        label='Tournament start date',
        widget=forms.DateInput(attrs={'type': 'date'}),
    )
    venue = forms.CharField(
        max_length=160,
        label='Tournament venue',
        widget=forms.TextInput(attrs={'placeholder': 'e.g. Cebu City Sports Center'}),
    )
    document = forms.FileField(
        label='Official schedule document',
        help_text='Optional. PDF, JPG, or PNG, up to 50 MB.',
        validators=[_validate_schedule_file],
        required=False,
    )

    def clean_title(self):
        """Checks and normalizes title for tournament schedule."""
        return self.cleaned_data['title'].strip()

    def clean_venue(self):
        """Checks and normalizes venue for tournament schedule."""
        return self.cleaned_data['venue'].strip()


class TournamentDocumentForm(forms.Form):
    document = forms.FileField(
        label='Replacement schedule document',
        help_text='PDF, JPG, or PNG, up to 50 MB.',
        validators=[_validate_schedule_file],
    )


class TournamentAgeBracketForm(forms.ModelForm):
    scheduled_at = forms.DateTimeField(
        label='Optional division date and time',
        required=False,
        input_formats=['%Y-%m-%dT%H:%M'],
        widget=forms.DateTimeInput(format='%Y-%m-%dT%H:%M', attrs={'type': 'datetime-local'}),
    )
    academy_tiers = forms.MultipleChoiceField(
        label='Academy tiers',
        choices=AgeTier.choices,
        help_text='Select every academy tier represented by this bracket.',
    )

    class Meta:
        model = TournamentAgeBracket
        fields = ['max_age', 'academy_tiers', 'scheduled_at']
        labels = {'max_age': 'Maximum age (U-age)'}

    def __init__(self, *args, schedule=None, **kwargs):
        """Initializes the tournament age bracket form fields and request-specific choices."""
        super().__init__(*args, **kwargs)
        self.schedule = schedule
        self.fields['max_age'].widget.attrs.update({'min': 3, 'max': 21})

    def clean_max_age(self):
        """Checks and normalizes max age for tournament age bracket."""
        max_age = self.cleaned_data['max_age']
        brackets = (
            self.schedule.age_brackets.filter(max_age=max_age)
            if self.schedule is not None
            else TournamentAgeBracket.objects.none()
        )
        if self.instance.pk:
            brackets = brackets.exclude(pk=self.instance.pk)
        if brackets.exists():
            raise forms.ValidationError(f'{self.schedule.title} already has a U{max_age} bracket.')
        return max_age


class TournamentFixtureForm(forms.ModelForm):
    kickoff_at = forms.DateTimeField(
        label='Kickoff',
        input_formats=['%Y-%m-%dT%H:%M'],
        widget=forms.DateTimeInput(format='%Y-%m-%dT%H:%M', attrs={'type': 'datetime-local'}),
    )
    ends_at = forms.DateTimeField(
        label='Expected end',
        input_formats=['%Y-%m-%dT%H:%M'],
        widget=forms.DateTimeInput(format='%Y-%m-%dT%H:%M', attrs={'type': 'datetime-local'}),
    )
    status = forms.ChoiceField(
        choices=[
            (FixtureStatus.SCHEDULED, FixtureStatus.SCHEDULED.label),
            (FixtureStatus.POSTPONED, FixtureStatus.POSTPONED.label),
            (FixtureStatus.CANCELLED, FixtureStatus.CANCELLED.label),
        ]
    )

    class Meta:
        model = TournamentFixture
        fields = [
            'age_bracket',
            'stage',
            'opponent',
            'kickoff_at',
            'ends_at',
            'venue',
            'location',
            'status',
        ]
        labels = {
            'age_bracket': 'Age bracket',
            'stage': 'Stage or round',
            'opponent': 'Opponent',
            'venue': 'Home, away, or neutral',
        }
        help_texts = {
            'age_bracket': 'Required for new tournament fixtures.',
            'opponent': 'Use TBD when the knockout opponent is not known.',
            'location': 'Pitch, stadium, or meeting location.',
        }

    def __init__(self, *args, schedule=None, **kwargs):
        """Initializes the tournament fixture form fields and request-specific choices."""
        super().__init__(*args, **kwargs)
        self.schedule = schedule or getattr(self.instance, 'schedule', None)
        queryset = self.fields['age_bracket'].queryset.none()
        if self.schedule is not None:
            queryset = self.schedule.age_brackets.order_by('max_age', 'id')
        self.fields['age_bracket'].queryset = queryset
        self.fields['age_bracket'].required = True
        self.fields['age_bracket'].empty_label = 'Choose an age bracket'
        self.fields['stage'].required = True
        self.fields['location'].required = True

    def clean_age_bracket(self):
        """Checks and normalizes age bracket for tournament fixture."""
        bracket = self.cleaned_data.get('age_bracket')
        if bracket and (self.schedule is None or bracket.schedule_id != self.schedule.id):
            raise forms.ValidationError('Select an age bracket from this tournament.')
        return bracket

    def clean_opponent(self):
        """Checks and normalizes opponent for tournament fixture."""
        return self.cleaned_data['opponent'].strip() or 'TBD'

    def clean(self):
        """Checks cross-field and relationship rules for the tournament fixture form before

        accepting it.
        """
        cleaned = super().clean()
        kickoff = cleaned.get('kickoff_at')
        ends_at = cleaned.get('ends_at')
        if kickoff and ends_at and ends_at <= kickoff:
            self.add_error(
                'ends_at',
                'Expected end time must be later than kickoff.',
            )
        return cleaned


class TournamentFixtureResultForm(forms.Form):
    """Dynamic result form limited to a fixture's Coach-published squad."""

    our_score = forms.IntegerField(label='FootPath Cebu score', min_value=0, max_value=99)
    opponent_score = forms.IntegerField(label='Opponent score', min_value=0, max_value=99)
    statistic_fields = (
        ('minutesPlayed', 'Minutes', 180),
        ('goals', 'Goals', None),
        ('assists', 'Assists', None),
        ('shots', 'Shots', None),
        ('shotsOnTarget', 'Shots on target', None),
        ('passesAttempted', 'Passes attempted', None),
        ('passesCompleted', 'Passes completed', None),
        ('tackles', 'Tackles', None),
        ('interceptions', 'Interceptions', None),
        ('yellowCards', 'Yellow cards', 2),
        ('redCards', 'Red cards', 1),
        ('saves', 'Saves (GK)', None),
        ('goalsConceded', 'Goals conceded (GK)', None),
    )
    positions = (
        ('', 'Choose position'),
        ('GK', 'GK'),
        ('CB', 'CB'),
        ('LB', 'LB'),
        ('RB', 'RB'),
        ('CDM', 'CDM'),
        ('CM', 'CM'),
        ('CAM', 'CAM'),
        ('LW', 'LW'),
        ('RW', 'RW'),
        ('ST', 'ST'),
    )

    def __init__(self, *args, fixture, **kwargs):
        """Initializes the tournament fixture result form fields and request-specific choices."""
        super().__init__(*args, **kwargs)
        self.fixture = fixture
        self.entries = []
        if fixture.age_bracket_id:
            self.entries = (
                list(
                    fixture.age_bracket.squad.entries.select_related(
                        'player',
                        'player__player_profile',
                    )
                    .filter(
                        squad__status=TournamentSquadStatus.PUBLISHED,
                    )
                    .order_by('player__last_name', 'player__first_name', 'player_id')
                )
                if hasattr(fixture.age_bracket, 'squad')
                else []
            )
        for entry in self.entries:
            player_id = entry.player_id
            position = entry.position
            if not position:
                position = getattr(entry.player.player_profile, 'position', '')
            self.fields[f'participant_{player_id}'] = forms.BooleanField(
                required=False,
                label=entry.player.get_full_name().strip() or entry.player.email,
            )
            self.fields[f'position_{player_id}'] = forms.ChoiceField(
                choices=self.positions,
                initial=position,
                required=False,
                label='Position',
            )
            self.fields[f'starter_{player_id}'] = forms.BooleanField(
                required=False,
                label='Starter',
            )
            for name, label, maximum in self.statistic_fields:
                self.fields[f'{name}_{player_id}'] = forms.IntegerField(
                    min_value=0,
                    max_value=maximum,
                    initial=0,
                    required=False,
                    label=label,
                )
            self.fields[f'cleanSheet_{player_id}'] = forms.BooleanField(
                required=False,
                label='Clean sheet (GK)',
            )

    @property
    def participant_rows(self):
        """Builds the participant rows used by the tournament result form."""
        rows = []
        for entry in self.entries:
            player_id = entry.player_id
            rows.append(
                {
                    'player': entry.player,
                    'selected': self[f'participant_{player_id}'],
                    'position': self[f'position_{player_id}'],
                    'starter': self[f'starter_{player_id}'],
                    'statistics': [
                        self[f'{name}_{player_id}']
                        for name, _label, _maximum in self.statistic_fields
                    ],
                    'clean_sheet': self[f'cleanSheet_{player_id}'],
                }
            )
        return rows

    def clean(self):
        """Checks cross-field and relationship rules for the tournament fixture result form

        before accepting it.
        """
        cleaned = super().clean()
        if self.errors:
            return cleaned
        participants = []
        for entry in self.entries:
            player_id = entry.player_id
            if not cleaned.get(f'participant_{player_id}'):
                continue
            statistics = {
                'position': cleaned.get(f'position_{player_id}', ''),
                'starter': cleaned.get(f'starter_{player_id}', False),
                'cleanSheet': cleaned.get(f'cleanSheet_{player_id}', False),
            }
            for name, _label, _maximum in self.statistic_fields:
                statistics[name] = cleaned.get(f'{name}_{player_id}') or 0
            participants.append(
                {
                    'playerId': player_id,
                    'statistics': statistics,
                }
            )
        serializer = TournamentFixtureResultWriteSerializer(
            data={
                'ourScore': cleaned.get('our_score'),
                'opponentScore': cleaned.get('opponent_score'),
                'participants': participants,
            }
        )
        if not serializer.is_valid():
            messages = []
            for value in serializer.errors.values():
                messages.extend(str(item) for item in value)
            raise forms.ValidationError(messages)
        self.result_payload = serializer.validated_data
        return cleaned


def _user_label(user):
    """Builds the member label displayed in portal form choices."""
    name = f'{user.first_name} {user.last_name}'.strip()
    if name and user.email:
        return f'{name} ({user.email})'
    return name or user.email or f'Player {user.id}'
