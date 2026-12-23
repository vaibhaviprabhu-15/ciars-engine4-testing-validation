from datetime import date, time

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import or_

from app.extensions import db
from app.faculty_forms import (
    FacultyCreateForm,
    FacultyEditForm,
    FacultyEquipmentRequestForm,
    FacultySpaceRequestForm,
)
from app.models import (
    Allocation,
    AllocationRequest,
    Department,
    Equipment,
    Facility,
    FacultyProfile,
    User,
)
from app.services.allocation import (
    AllocationError,
    create_allocation_request,
    facility_eligibility,
)
from app.services.authorization import ROLE_ADMIN, ROLE_FACULTY, roles_required
from app.services.faculty import (
    FacultyError,
    create_faculty_account,
    toggle_faculty_account,
    update_faculty_account,
)

faculty_bp = Blueprint("faculty", __name__)


def _parse_equipment_reqs_from_post() -> list[tuple[int, int]]:
    reqs = []
    for raw_id, raw_qty in zip(
        request.form.getlist("equipment_id"), request.form.getlist("equipment_qty")
    ):
        if raw_id and raw_qty:
            try:
                eid, qty = int(raw_id), int(raw_qty)
                if eid > 0 and qty > 0:
                    reqs.append((eid, qty))
            except ValueError:
                continue
    return reqs


def _facility_choices(dept_id: int | None = None):
    q = Facility.query.filter_by(is_active=True)
    if dept_id:
        q = q.filter(Facility.department_id == dept_id)
    items = q.order_by(Facility.facility_code.asc()).all()
    if not items and dept_id:
        items = Facility.query.filter_by(is_active=True).order_by(Facility.facility_code.asc()).all()
    return [(f.id, f"{f.facility_code} — {f.facility_name} ({f.building_name}, Cap {f.capacity})") for f in items]


# --- Faculty Portal ---


@faculty_bp.route("/faculty/")
@roles_required(ROLE_FACULTY)
def portal():
    my_requests = (
        AllocationRequest.query.filter_by(requester_id=current_user.id)
        .order_by(AllocationRequest.created_at.desc())
        .all()
    )
    pending_count = sum(1 for r in my_requests if r.status == "Pending")
    approved_count = sum(1 for r in my_requests if r.status == "Approved")
    confirmed_count = sum(1 for r in my_requests if r.status == "Confirmed")

    upcoming_bookings = (
        Allocation.query.join(AllocationRequest)
        .filter(
            AllocationRequest.requester_id == current_user.id,
            Allocation.status == "Confirmed",
            Allocation.event_date >= date.today(),
        )
        .order_by(Allocation.event_date.asc(), Allocation.start_time.asc())
        .all()
    )
    return render_template(
        "faculty/portal.html",
        total_requests=len(my_requests),
        pending_count=pending_count,
        approved_count=approved_count,
        confirmed_count=confirmed_count,
        upcoming_bookings=upcoming_bookings,
        recent_requests=my_requests[:10],
    )


@faculty_bp.route("/faculty/request-space", methods=["GET", "POST"])
@roles_required(ROLE_FACULTY)
def request_space():
    form = FacultySpaceRequestForm()
    form.requested_facility_id.choices = _facility_choices(current_user.department_id)
    equipment_items = Equipment.query.filter_by(is_active=True).order_by(Equipment.equipment_name.asc()).all()

    if request.method == "GET":
        form.event_date.data = date.today()
        form.start_time.data = time(10, 0)
        form.end_time.data = time(12, 0)
        form.expected_attendees.data = 40

    if form.validate_on_submit():
        if not current_user.department_id:
            flash("Your faculty account is not assigned to a department. Contact an Administrator.", "danger")
            return render_template("faculty/request_space.html", form=form, equipment_items=equipment_items)
        eq_reqs = _parse_equipment_reqs_from_post()
        try:
            req = create_allocation_request(
                requester=current_user,
                department_id=current_user.department_id,
                facility_type=form.facility_type.data,
                purpose=form.purpose.data,
                event_date=form.event_date.data,
                start_time=form.start_time.data,
                end_time=form.end_time.data,
                expected_attendees=form.expected_attendees.data,
                requested_facility_id=form.requested_facility_id.data,
                preferred_building=form.preferred_building.data,
                require_accessible=bool(form.require_accessible.data),
                request_kind="Space",
                equipment_reqs=eq_reqs,
                remarks=form.remarks.data,
            )
            elig, _ = facility_eligibility(
                event_date=req.event_date,
                start_time=req.start_time,
                end_time=req.end_time,
                expected_attendees=req.expected_attendees,
                facility_type=req.facility_type,
                department_id=req.department_id,
                equipment_reqs=eq_reqs,
                require_accessible=req.require_accessible,
                exclude_request_id=req.id,
                facility_ids=[req.requested_facility_id],
            )
            if not elig:
                flash(
                    f"Request {req.reference_code} created, but the preferred facility is unavailable. "
                    "Choose a ranked alternative below.",
                    "warning",
                )
                return redirect(url_for("allocations.request_alternatives", request_id=req.id))
            flash(f"Space request {req.reference_code} submitted.", "success")
            return redirect(url_for("allocations.request_detail", request_id=req.id))
        except AllocationError as exc:
            flash(str(exc), "danger")

    return render_template("faculty/request_space.html", form=form, equipment_items=equipment_items)


@faculty_bp.route("/faculty/request-equipment", methods=["GET", "POST"])
@roles_required(ROLE_FACULTY)
def request_equipment():
    form = FacultyEquipmentRequestForm()
    form.requested_facility_id.choices = _facility_choices(current_user.department_id)
    equipment_items = Equipment.query.filter_by(is_active=True).order_by(Equipment.equipment_name.asc()).all()

    if request.method == "GET":
        form.event_date.data = date.today()
        form.start_time.data = time(10, 0)
        form.end_time.data = time(12, 0)

    if form.validate_on_submit():
        if not current_user.department_id:
            flash("Your faculty account is not assigned to a department.", "danger")
            return render_template("faculty/request_equipment.html", form=form, equipment_items=equipment_items)
        eq_reqs = _parse_equipment_reqs_from_post()
        if not eq_reqs:
            flash("Select at least one equipment item and quantity.", "warning")
            return render_template("faculty/request_equipment.html", form=form, equipment_items=equipment_items)
        fac = db.session.get(Facility, form.requested_facility_id.data)
        try:
            req = create_allocation_request(
                requester=current_user,
                department_id=current_user.department_id,
                facility_type=fac.facility_type if fac else "Lecture Hall",
                purpose=form.purpose.data,
                event_date=form.event_date.data,
                start_time=form.start_time.data,
                end_time=form.end_time.data,
                expected_attendees=form.expected_attendees.data,
                requested_facility_id=form.requested_facility_id.data,
                request_kind="Equipment",
                equipment_reqs=eq_reqs,
                remarks=form.remarks.data,
            )
            flash(f"Equipment request {req.reference_code} submitted.", "success")
            return redirect(url_for("allocations.request_detail", request_id=req.id))
        except AllocationError as exc:
            flash(str(exc), "danger")

    return render_template("faculty/request_equipment.html", form=form, equipment_items=equipment_items)


@faculty_bp.route("/faculty/bookings")
@roles_required(ROLE_FACULTY)
def bookings():
    confirmed = (
        Allocation.query.join(AllocationRequest)
        .filter(
            AllocationRequest.requester_id == current_user.id,
            Allocation.status == "Confirmed",
        )
        .order_by(Allocation.event_date.desc(), Allocation.start_time.desc())
        .all()
    )
    return render_template("faculty/bookings.html", bookings=confirmed)


@faculty_bp.route("/faculty/profile")
@roles_required(ROLE_FACULTY)
def profile():
    return render_template("faculty/profile.html", profile=current_user.faculty_profile)


# --- Admin Faculty Management ---


@faculty_bp.route("/faculty-management")
@roles_required(ROLE_ADMIN)
def admin_list():
    q_text = (request.args.get("q") or "").strip()
    dept_id = request.args.get("department_id", type=int)

    q = FacultyProfile.query.join(User)
    if q_text:
        like = f"%{q_text}%"
        q = q.filter(
            or_(
                FacultyProfile.employee_code.ilike(like),
                User.full_name.ilike(like),
                User.email.ilike(like),
            )
        )
    if dept_id:
        q = q.filter(FacultyProfile.department_id == dept_id)

    profiles = q.order_by(User.full_name.asc()).all()
    depts = Department.query.order_by(Department.code.asc()).all()
    return render_template(
        "faculty/admin_list.html",
        profiles=profiles,
        departments=depts,
        q_text=q_text,
        dept_id=dept_id,
    )


@faculty_bp.route("/faculty-management/new", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
def admin_create():
    form = FacultyCreateForm()
    depts = Department.query.filter_by(is_active=True).order_by(Department.code.asc()).all()
    form.department_id.choices = [(d.id, f"{d.code} — {d.name}") for d in depts]
    if form.validate_on_submit():
        try:
            fp = create_faculty_account(
                email=form.email.data,
                full_name=form.full_name.data,
                password=form.password.data,
                employee_code=form.employee_code.data,
                department_id=form.department_id.data,
                designation=form.designation.data,
                phone=form.phone.data,
                office_room=form.office_room.data,
                specialization=form.specialization.data,
            )
            flash(f"Faculty account created for {fp.user.full_name} ({fp.employee_code}).", "success")
            return redirect(url_for("faculty.admin_list"))
        except FacultyError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
    return render_template("faculty/admin_form.html", form=form, is_create=True, title="Add Faculty Account")


@faculty_bp.route("/faculty-management/<int:profile_id>/edit", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
def admin_edit(profile_id: int):
    fp = db.get_or_404(FacultyProfile, profile_id)
    form = FacultyEditForm(obj=fp)
    depts = Department.query.filter_by(is_active=True).order_by(Department.code.asc()).all()
    form.department_id.choices = [(d.id, f"{d.code} — {d.name}") for d in depts]
    if request.method == "GET":
        form.full_name.data = fp.user.full_name

    if form.validate_on_submit():
        try:
            update_faculty_account(
                fp,
                full_name=form.full_name.data,
                employee_code=form.employee_code.data,
                department_id=form.department_id.data,
                designation=form.designation.data,
                phone=form.phone.data,
                office_room=form.office_room.data,
                specialization=form.specialization.data,
            )
            flash(f"Updated faculty profile for {fp.user.full_name}.", "success")
            return redirect(url_for("faculty.admin_list"))
        except FacultyError as exc:
            flash(str(exc), "danger")
    return render_template(
        "faculty/admin_form.html",
        form=form,
        profile=fp,
        is_create=False,
        title=f"Edit {fp.user.full_name}",
    )


@faculty_bp.route("/faculty-management/<int:profile_id>/toggle", methods=["POST"])
@roles_required(ROLE_ADMIN)
def admin_toggle(profile_id: int):
    fp = db.get_or_404(FacultyProfile, profile_id)
    toggle_faculty_account(fp)
    state = "activated" if fp.user.is_active else "deactivated"
    flash(f"Faculty account for {fp.user.full_name} {state}.", "info")
    return redirect(url_for("faculty.admin_list"))
