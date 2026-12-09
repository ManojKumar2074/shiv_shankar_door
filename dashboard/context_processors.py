from django.db import DatabaseError

from doors.models import Inquiry


def dashboard_context(request):
    """Inject the unread-inquiry badge, only on dashboard pages for staff.

    Public pages used to run this COUNT on every request for any logged-in user.
    """
    user = getattr(request, 'user', None)
    if not (user and user.is_authenticated and user.is_staff):
        return {}
    if not request.path.startswith('/dashboard/'):
        return {}
    try:
        new_count = Inquiry.objects.filter(status='new').count()
    except DatabaseError:
        new_count = 0
    return {'new_inquiry_count': new_count}
