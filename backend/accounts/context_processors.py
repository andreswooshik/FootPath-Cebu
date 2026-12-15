from django.urls import reverse

from .models import Club, Roles


def pending_club_registration_notice(request):
    """Adds a pending-application count to the Super Admin dashboard only."""
    user = getattr(request, 'user', None)
    dashboard_path = reverse('admin:index')
    if (
        not user
        or not user.is_authenticated
        or not user.is_active
        or not user.is_staff
        or user.role != Roles.ADMIN
        or request.path.rstrip('/') != dashboard_path.rstrip('/')
    ):
        return {}

    pending_count = (
        Club.objects.filter(
            is_active=True,
            members__role=Roles.COORDINATOR,
            members__is_active=False,
        )
        .distinct()
        .count()
    )
    return {
        'pending_club_registration_count': pending_count,
        'pending_club_registration_url': (
            f'{reverse("admin:accounts_club_changelist")}?registration_state=PENDING'
        ),
    }
