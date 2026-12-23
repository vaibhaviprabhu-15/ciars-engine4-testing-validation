from app.extensions import db
from app.models import Department, FacultyProfile, Role, User
from app.services.authorization import ROLE_FACULTY


class FacultyError(ValueError):
    """Validation error for faculty account management."""


def create_faculty_account(
    *,
    email: str,
    full_name: str,
    password: str,
    employee_code: str,
    department_id: int,
    designation: str = "Assistant Professor",
    phone: str | None = None,
    office_room: str | None = None,
    specialization: str | None = None,
) -> FacultyProfile:
    norm_email = email.strip().lower()
    norm_code = employee_code.strip().upper()
    if not norm_email or "@" not in norm_email:
        raise FacultyError("Valid email address is required.")
    if len(password or "") < 8:
        raise FacultyError("Password must be at least 8 characters long.")
    if User.query.filter_by(email=norm_email).first():
        raise FacultyError(f"Email '{norm_email}' is already registered.")
    if FacultyProfile.query.filter_by(employee_code=norm_code).first():
        raise FacultyError(f"Employee code '{norm_code}' already exists.")
    dept = db.session.get(Department, department_id)
    if not dept or not dept.is_active:
        raise FacultyError("Selected department must exist and be active.")
    role = Role.query.filter_by(name=ROLE_FACULTY).first()
    if not role:
        raise FacultyError("Faculty role is not initialized.")

    user = User(
        email=norm_email,
        full_name=full_name.strip(),
        role_id=role.id,
        department_id=department_id,
        is_active=True,
    )
    user.set_password(password)
    db.session.add(user)
    db.session.flush()

    profile = FacultyProfile(
        user_id=user.id,
        employee_code=norm_code,
        department_id=department_id,
        designation=designation.strip() or "Assistant Professor",
        phone=(phone or "").strip() or None,
        office_room=(office_room or "").strip() or None,
        specialization=(specialization or "").strip() or None,
    )
    db.session.add(profile)
    db.session.commit()
    return profile


def update_faculty_account(
    profile: FacultyProfile,
    *,
    full_name: str,
    employee_code: str,
    department_id: int,
    designation: str,
    phone: str | None = None,
    office_room: str | None = None,
    specialization: str | None = None,
) -> FacultyProfile:
    norm_code = employee_code.strip().upper()
    dup = FacultyProfile.query.filter(
        FacultyProfile.employee_code == norm_code, FacultyProfile.id != profile.id
    ).first()
    if dup:
        raise FacultyError(f"Employee code '{norm_code}' already exists.")
    dept = db.session.get(Department, department_id)
    if not dept:
        raise FacultyError("Selected department does not exist.")

    profile.user.full_name = full_name.strip()
    profile.user.department_id = department_id
    profile.employee_code = norm_code
    profile.department_id = department_id
    profile.designation = designation.strip() or "Assistant Professor"
    profile.phone = (phone or "").strip() or None
    profile.office_room = (office_room or "").strip() or None
    profile.specialization = (specialization or "").strip() or None
    db.session.commit()
    return profile


def toggle_faculty_account(profile: FacultyProfile) -> FacultyProfile:
    profile.user.is_active = not profile.user.is_active
    db.session.commit()
    return profile
