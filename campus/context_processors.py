from .models import Notification


def unread_notifications(request):
    """Return the unread notification count for the authenticated user."""
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated:
        return {'unread_notifications_count': 0}
    count = Notification.objects.filter(recipient=user, is_read=False).count()
    return {'unread_notifications_count': count}
