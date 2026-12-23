from functools import wraps

from flask import abort
from flask_login import current_user, login_required


ROLE_ADMIN = "Administrator"
ROLE_FACULTY = "Faculty"
ROLE_COORDINATOR = "Resource / Timetable Coordinator"
ROLE_MAINTENANCE = "Maintenance / Finance Staff"
ROLE_VIEWER = "Management Viewer"
ROLE_STUDENT = "Student"

DEFAULT_ROLES = (
    (ROLE_ADMIN, "Full system administration, approvals, academic foundation, and configuration"),
    (ROLE_FACULTY, "Submit space/equipment requests, pick alternatives, view personal timetable and bookings"),
    (ROLE_COORDINATOR, "Manage timetables, academic scheduling, room utilization, and availability search"),
    (ROLE_MAINTENANCE, "Track and resolve facility/equipment maintenance tickets and costs"),
    (ROLE_VIEWER, "Read-only executive KPIs, utilization analytics, and search quality metrics"),
    (ROLE_STUDENT, "View class timetable, timetable changes/exceptions, and subject-lecturer assignments"),
)


def roles_required(*role_names: str):
    """Require an authenticated active user holding one of the given role names."""

    def decorator(func):
        @wraps(func)
        @login_required
        def wrapper(*args, **kwargs):
            if not getattr(current_user, "is_active", False):
                abort(403)
            user_role = current_user.role.name if getattr(current_user, "role", None) else None
            if user_role not in role_names:
                abort(403)
            return func(*args, **kwargs)

        return wrapper

    return decorator
