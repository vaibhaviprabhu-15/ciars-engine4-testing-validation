from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.extensions import db
from app.forms import StaffUserCreateForm, StaffUserEditForm
from app.models import Department, Role, StudentGroup, StudentProfile, User
from app.services.authorization import ROLE_ADMIN, ROLE_FACULTY, ROLE_STUDENT, roles_required
from app.services.setup import create_user_account

users_bp = Blueprint("users", __name__, url_prefix="/users")


def _populate_dept_choices(form):
    depts = Department.query.filter_by(is_active=True).order_by(Department.name.asc()).all()
    form.department_id.choices = [(0, "— None / Central —")] + [
        (d.id, f"{d.code} — {d.name}") for d in depts
    ]
    groups = StudentGroup.query.filter_by(is_active=True).order_by(StudentGroup.group_code.asc()).all()
    form.student_group_id.choices = [(0, "— None (Not a Student) —")] + [
        (g.id, f"{g.group_code} ({g.display_label})") for g in groups
    ]


@users_bp.route("/")
@roles_required(ROLE_ADMIN)
def index():
    role_filter = (request.args.get("role") or "").strip()
    q = User.query.join(Role).filter(Role.name != ROLE_FACULTY)
    if role_filter:
        q = q.filter(Role.name == role_filter)
    users = q.order_by(User.full_name.asc()).all()
    roles = Role.query.filter(Role.name != ROLE_FACULTY).order_by(Role.name.asc()).all()
    return render_template("users/index.html", users=users, roles=roles, role_filter=role_filter)


@users_bp.route("/new", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
def create():
    form = StaffUserCreateForm()
    _populate_dept_choices(form)
    if form.validate_on_submit():
        try:
            dept_id = form.department_id.data or None
            user = create_user_account(
                email=form.email.data,
                full_name=form.full_name.data,
                password=form.password.data,
                role_name=form.role_name.data,
                department_id=dept_id,
                min_password_len=12 if form.role_name.data == ROLE_ADMIN else 8,
            )
            if form.role_name.data == ROLE_STUDENT:
                grp = db.session.get(StudentGroup, form.student_group_id.data) if form.student_group_id.data else None
                roll = (form.roll_number.data or "").strip().upper() or f"STU-{user.id:04d}"
                if StudentProfile.query.filter_by(roll_number=roll).first():
                    raise ValueError(f"Roll number '{roll}' is already assigned.")
                db.session.add(
                    StudentProfile(
                        user_id=user.id,
                        roll_number=roll,
                        program_id=grp.program_id if grp else None,
                        student_group_id=grp.id if grp else None,
                    )
                )
            db.session.commit()
            flash(f"Account created for {user.full_name} ({user.role_name}).", "success")
            return redirect(url_for("users.index"))
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
    return render_template("users/form.html", form=form, title="Create Staff Account")


@users_bp.route("/<int:user_id>/edit", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
def edit(user_id: int):
    user = db.get_or_404(User, user_id)
    if user.role_name == ROLE_FACULTY:
        flash("Use Faculty Management to edit faculty accounts.", "info")
        return redirect(url_for("faculty.admin_list"))

    form = StaffUserEditForm(obj=user)
    _populate_dept_choices(form)
    if request.method == "GET":
        form.role_name.data = user.role_name
        form.department_id.data = user.department_id or 0
        form.is_active.data = user.is_active
        if user.student_profile:
            form.roll_number.data = user.student_profile.roll_number
            form.student_group_id.data = user.student_profile.student_group_id or 0

    if form.validate_on_submit():
        role = Role.query.filter_by(name=form.role_name.data).first()
        if not role:
            flash("Invalid role selected.", "danger")
        elif user.id == current_user.id and not form.is_active.data:
            flash("You cannot deactivate your own active session account.", "warning")
        else:
            user.full_name = form.full_name.data.strip()
            user.role_id = role.id
            user.department_id = form.department_id.data or None
            user.is_active = bool(form.is_active.data)
            if form.role_name.data == ROLE_STUDENT:
                grp = db.session.get(StudentGroup, form.student_group_id.data) if form.student_group_id.data else None
                roll = (form.roll_number.data or "").strip().upper() or f"STU-{user.id:04d}"
                sp = user.student_profile
                if sp:
                    sp.roll_number = roll
                    sp.program_id = grp.program_id if grp else None
                    sp.student_group_id = grp.id if grp else None
                else:
                    db.session.add(
                        StudentProfile(
                            user_id=user.id,
                            roll_number=roll,
                            program_id=grp.program_id if grp else None,
                            student_group_id=grp.id if grp else None,
                        )
                    )
            db.session.commit()
            flash(f"Updated account for {user.full_name}.", "success")
            return redirect(url_for("users.index"))

    return render_template("users/form.html", form=form, user=user, title=f"Edit {user.full_name}")


@users_bp.route("/<int:user_id>/toggle", methods=["POST"])
@roles_required(ROLE_ADMIN)
def toggle(user_id: int):
    user = db.get_or_404(User, user_id)
    if user.id == current_user.id:
        flash("You cannot deactivate your own account.", "warning")
        return redirect(url_for("users.index"))
    user.is_active = not user.is_active
    db.session.commit()
    state = "activated" if user.is_active else "deactivated"
    flash(f"Account for {user.full_name} {state}.", "info")
    return redirect(url_for("users.index"))
