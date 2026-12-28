"""The N26 notification seam may import platform notify helpers."""

from gyrinx.site.models import NotificationType, notify, notify_many


def tell(recipient, subject):
    return notify(
        recipient=recipient,
        subject=subject,
        notification_type=NotificationType.CAMPAIGN,
    )


def tell_many(recipients, subject):
    return notify_many(recipients, subject=subject)
