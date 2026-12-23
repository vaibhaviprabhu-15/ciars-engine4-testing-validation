from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.models import Notification
from app.services.notifications import mark_all_read, mark_read

notifications_bp = Blueprint("notifications", __name__, url_prefix="/notifications")


@notifications_bp.route("/")
@login_required
def inbox():
    only_unread = request.args.get("unread") == "1"
    q = Notification.query.filter_by(user_id=current_user.id)
    if only_unread:
        q = q.filter_by(is_read=False)
    items = q.order_by(Notification.created_at.desc(), Notification.id.desc()).all()
    return render_template("notifications/index.html", notifications=items, only_unread=only_unread)


@notifications_bp.route("/<int:notification_id>/read", methods=["POST"])
@login_required
def read_and_open(notification_id: int):
    notif = mark_read(notification_id, current_user.id)
    if not notif:
        flash("Notification not found.", "warning")
        return redirect(url_for("notifications.inbox"))
    if notif.related_request_id:
        return redirect(url_for("allocations.request_detail", request_id=notif.related_request_id))
    return redirect(url_for("notifications.inbox"))


@notifications_bp.route("/mark-all-read", methods=["POST"])
@login_required
def read_all():
    count = mark_all_read(current_user.id)
    flash(f"Marked {count} notification(s) as read.", "info")
    return redirect(url_for("notifications.inbox"))
