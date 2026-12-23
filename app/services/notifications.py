from app.extensions import db
from app.models import Notification, Role, User
from app.services.authorization import ROLE_ADMIN


def create_notification(
    user_id: int,
    title: str,
    message: str,
    *,
    category: str = "info",
    related_request_id: int | None = None,
    related_allocation_id: int | None = None,
) -> Notification:
    notif = Notification(
        user_id=user_id,
        title=title[:160],
        message=message,
        category=category,
        related_request_id=related_request_id,
        related_allocation_id=related_allocation_id,
        is_read=False,
    )
    db.session.add(notif)
    db.session.flush()
    return notif


def notify_admins(
    title: str,
    message: str,
    *,
    category: str = "info",
    related_request_id: int | None = None,
    related_allocation_id: int | None = None,
    exclude_user_id: int | None = None,
) -> list[Notification]:
    admin_role = Role.query.filter_by(name=ROLE_ADMIN).first()
    if not admin_role:
        return []
    admins = User.query.filter_by(role_id=admin_role.id, is_active=True).all()
    created = []
    for admin in admins:
        if exclude_user_id and admin.id == exclude_user_id:
            continue
        created.append(
            create_notification(
                admin.id,
                title,
                message,
                category=category,
                related_request_id=related_request_id,
                related_allocation_id=related_allocation_id,
            )
        )
    return created


def unread_count_for(user_id: int) -> int:
    return Notification.query.filter_by(user_id=user_id, is_read=False).count()


def mark_read(notification_id: int, user_id: int) -> Notification | None:
    notif = Notification.query.filter_by(id=notification_id, user_id=user_id).first()
    if notif and not notif.is_read:
        notif.is_read = True
        db.session.commit()
    return notif


def mark_all_read(user_id: int) -> int:
    updated = (
        Notification.query.filter_by(user_id=user_id, is_read=False)
        .update({"is_read": True}, synchronize_session=False)
    )
    db.session.commit()
    return updated
