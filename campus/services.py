from .models import Notification


def notify_user(recipient, title, message, category='general', link_url=''):
    """Create a single in-app notification, safely no-oping if recipient is missing."""
    if recipient is None or not getattr(recipient, 'pk', None):
        return None
    return Notification.objects.create(
        recipient=recipient,
        title=title,
        message=message,
        category=category,
        link_url=link_url or '',
    )


def notify_users(recipients, title, message, category='general', link_url=''):
    """Bulk-create in-app notifications for valid unique recipients."""
    if not recipients:
        return []
    seen_ids = set()
    notifications = []
    clean_link = link_url or ''
    for recipient in recipients:
        if recipient is None or not getattr(recipient, 'pk', None) or recipient.pk in seen_ids:
            continue
        seen_ids.add(recipient.pk)
        notifications.append(
            Notification(
                recipient=recipient,
                title=title,
                message=message,
                category=category,
                link_url=clean_link,
            )
        )
    if not notifications:
        return []
    return Notification.objects.bulk_create(notifications)
