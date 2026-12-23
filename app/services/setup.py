from datetime import time

from app.extensions import db
from app.models import Department, Role, TimetableWorkingDay, User
from app.services.authorization import DEFAULT_ROLES, ROLE_ADMIN

DEFAULT_DEPARTMENTS = (
    ("CSE", "Computer Science & Engineering"),
    ("ECE", "Electronics & Communication Engineering"),
    ("ME", "Mechanical Engineering"),
    ("CIVIL", "Civil Engineering"),
    ("ADMIN", "Central Administration"),
)


def seed_roles() -> list[Role]:
    roles = []
    for name, description in DEFAULT_ROLES:
        role = Role.query.filter_by(name=name).first()
        if not role:
            role = Role(name=name, description=description)
            db.session.add(role)
        roles.append(role)
    db.session.flush()
    return roles


def seed_default_departments() -> list[Department]:
    depts = []
    for code, name in DEFAULT_DEPARTMENTS:
        dept = Department.query.filter_by(code=code).first()
        if not dept:
            dept = Department(code=code, name=name, is_active=True)
            db.session.add(dept)
        depts.append(dept)
    db.session.flush()
    return depts


def seed_working_days() -> list[TimetableWorkingDay]:
    days = [
        (0, "Monday", True),
        (1, "Tuesday", True),
        (2, "Wednesday", True),
        (3, "Thursday", True),
        (4, "Friday", True),
        (5, "Saturday", True),
        (6, "Sunday", False),
    ]
    rows = []
    for dow, name, is_working in days:
        row = TimetableWorkingDay.query.filter_by(day_of_week=dow).first()
        if not row:
            row = TimetableWorkingDay(
                day_of_week=dow,
                day_name=name,
                is_working_day=is_working,
                day_start_time=time(8, 0),
                day_end_time=time(17, 45),
            )
            db.session.add(row)
        rows.append(row)
    db.session.flush()
    return rows


def create_user_account(
    *,
    email: str,
    full_name: str,
    password: str,
    role_name: str,
    department_id: int | None = None,
    min_password_len: int = 8,
) -> User:
    normalized_email = email.strip().lower()
    if not normalized_email or "@" not in normalized_email:
        raise ValueError("A valid email address is required.")
    if len(password or "") < min_password_len:
        raise ValueError(f"Password must be at least {min_password_len} characters long.")
    if User.query.filter_by(email=normalized_email).first():
        raise ValueError(f"A user with email {normalized_email} already exists.")
    role = Role.query.filter_by(name=role_name).first()
    if not role:
        raise ValueError(f"Role '{role_name}' does not exist.")
    user = User(
        email=normalized_email,
        full_name=full_name.strip(),
        role_id=role.id,
        department_id=department_id,
        is_active=True,
    )
    user.set_password(password)
    db.session.add(user)
    db.session.flush()
    return user


def reset_admin_password(email: str, new_password: str) -> User:
    if len(new_password or "") < 12:
        raise ValueError("Administrator password must be at least 12 characters long.")
    normalized_email = email.strip().lower()
    admin_role = Role.query.filter_by(name=ROLE_ADMIN).first()
    if not admin_role:
        raise ValueError("Administrator role is not initialized.")
    user = User.query.filter_by(email=normalized_email, role_id=admin_role.id).first()
    if not user:
        raise ValueError(f"No Administrator account found for {normalized_email}.")
    user.set_password(new_password)
    db.session.commit()
    return user
