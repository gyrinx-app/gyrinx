"""The N26 notification seam may import notify from the platform models."""

from gyrinx.site.models import NotificationType, notify


def tell(recipient, subject):
    return notify(
        recipient=recipient,
        subject=subject,
        notification_type=NotificationType.CAMPAIGN,
    )
