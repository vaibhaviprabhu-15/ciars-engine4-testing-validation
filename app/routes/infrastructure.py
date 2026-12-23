from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import or_

from app.extensions import db
from app.infrastructure_forms import (
    DepartmentForm,
    EquipmentForm,
    FacilityEquipmentAssignForm,
    FacilityForm,
    MaintenanceReportForm,
    MaintenanceUpdateForm,
)
from app.models import Department, Equipment, Facility, MaintenanceRecord
from app.models.equipment import EQUIPMENT_CATEGORIES
from app.models.facility import FACILITY_TYPES
from app.models.maintenance import (
    MAINTENANCE_PRIORITIES,
    MAINTENANCE_STATUSES,
    OPEN_MAINTENANCE_STATUSES,
)
from app.services.authorization import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_FACULTY,
    ROLE_MAINTENANCE,
    ROLE_VIEWER,
    roles_required,
)
from app.services.infrastructure import (
    InfrastructureError,
    assign_equipment_to_facility,
    create_department,
    create_equipment,
    create_facility,
    delete_department,
    facility_availability,
    remove_equipment_from_facility,
    report_maintenance,
    toggle_department,
    toggle_facility,
    transition_maintenance,
    update_department,
    update_equipment,
    update_facility,
)

infrastructure_bp = Blueprint("infrastructure", __name__, url_prefix="/infrastructure")


def _populate_facility_form(form: FacilityForm):
    depts = Department.query.order_by(Department.name.asc()).all()
    form.department_id.choices = [(d.id, f"{d.code} — {d.name}") for d in depts]


@infrastructure_bp.route("/")
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR, ROLE_MAINTENANCE, ROLE_VIEWER)
def overview():
    dept_count = Department.query.count()
    facility_count = Facility.query.count()
    equipment_count = Equipment.query.count()
    open_maintenance_count = MaintenanceRecord.query.filter(
        MaintenanceRecord.status.in_(OPEN_MAINTENANCE_STATUSES)
    ).count()
    recent_maintenance = (
        MaintenanceRecord.query.order_by(MaintenanceRecord.reported_at.desc()).limit(5).all()
    )
    return render_template(
        "infrastructure/overview.html",
        dept_count=dept_count,
        facility_count=facility_count,
        equipment_count=equipment_count,
        open_maintenance_count=open_maintenance_count,
        recent_maintenance=recent_maintenance,
    )


# --- Departments ---


@infrastructure_bp.route("/departments")
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR, ROLE_VIEWER)
def departments():
    items = Department.query.order_by(Department.code.asc()).all()
    return render_template("infrastructure/departments.html", departments=items)


@infrastructure_bp.route("/departments/new", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
def department_create():
    form = DepartmentForm()
    if form.validate_on_submit():
        try:
            dept = create_department(
                code=form.code.data,
                name=form.name.data,
                description=form.description.data,
            )
            flash(f"Department '{dept.code}' created.", "success")
            return redirect(url_for("infrastructure.departments"))
        except InfrastructureError as exc:
            flash(str(exc), "danger")
    return render_template("infrastructure/department_form.html", form=form, title="Add Department")


@infrastructure_bp.route("/departments/<int:dept_id>/edit", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
def department_edit(dept_id: int):
    dept = db.get_or_404(Department, dept_id)
    form = DepartmentForm(obj=dept)
    if form.validate_on_submit():
        try:
            update_department(
                dept,
                code=form.code.data,
                name=form.name.data,
                description=form.description.data,
            )
            flash(f"Department '{dept.code}' updated.", "success")
            return redirect(url_for("infrastructure.departments"))
        except InfrastructureError as exc:
            flash(str(exc), "danger")
    return render_template(
        "infrastructure/department_form.html", form=form, department=dept, title=f"Edit {dept.code}"
    )


@infrastructure_bp.route("/departments/<int:dept_id>/toggle", methods=["POST"])
@roles_required(ROLE_ADMIN)
def department_toggle(dept_id: int):
    dept = db.get_or_404(Department, dept_id)
    toggle_department(dept)
    flash(f"Department '{dept.code}' {'activated' if dept.is_active else 'deactivated'}.", "info")
    return redirect(url_for("infrastructure.departments"))


@infrastructure_bp.route("/departments/<int:dept_id>/delete", methods=["POST"])
@roles_required(ROLE_ADMIN)
def department_delete(dept_id: int):
    dept = db.get_or_404(Department, dept_id)
    try:
        code = dept.code
        delete_department(dept)
        flash(f"Department '{code}' deleted.", "success")
    except InfrastructureError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("infrastructure.departments"))


# --- Facilities ---


@infrastructure_bp.route("/facilities")
@login_required
def facilities():
    q_text = (request.args.get("q") or "").strip()
    dept_id = request.args.get("department_id", type=int)
    fac_type = (request.args.get("facility_type") or "").strip()
    active_filter = (request.args.get("active") or "").strip()

    q = Facility.query
    if q_text:
        like = f"%{q_text}%"
        q = q.filter(
            or_(
                Facility.facility_code.ilike(like),
                Facility.facility_name.ilike(like),
                Facility.building_name.ilike(like),
            )
        )
    if dept_id:
        q = q.filter(Facility.department_id == dept_id)
    if fac_type:
        q = q.filter(Facility.facility_type == fac_type)
    if active_filter == "1":
        q = q.filter(Facility.is_active.is_(True))
    elif active_filter == "0":
        q = q.filter(Facility.is_active.is_(False))

    items = q.order_by(Facility.facility_code.asc()).all()
    avail_map = {fac.id: facility_availability(fac) for fac in items}
    depts = Department.query.order_by(Department.code.asc()).all()
    return render_template(
        "infrastructure/facilities.html",
        facilities=items,
        avail_map=avail_map,
        departments=depts,
        facility_types=FACILITY_TYPES,
        q_text=q_text,
        dept_id=dept_id,
        fac_type=fac_type,
        active_filter=active_filter,
    )


@infrastructure_bp.route("/facilities/new", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
def facility_create():
    form = FacilityForm()
    _populate_facility_form(form)
    if form.validate_on_submit():
        try:
            fac = create_facility(
                facility_code=form.facility_code.data,
                facility_name=form.facility_name.data,
                facility_type=form.facility_type.data,
                department_id=form.department_id.data,
                building_name=form.building_name.data,
                floor_number=form.floor_number.data,
                capacity=form.capacity.data,
                is_accessible=form.is_accessible.data,
                operational_status=form.operational_status.data,
                notes=form.notes.data,
            )
            flash(f"Facility '{fac.facility_code}' created.", "success")
            return redirect(url_for("infrastructure.facility_detail", facility_id=fac.id))
        except InfrastructureError as exc:
            flash(str(exc), "danger")
    return render_template("infrastructure/facility_form.html", form=form, title="Add Facility")


@infrastructure_bp.route("/facilities/<int:facility_id>")
@login_required
def facility_detail(facility_id: int):
    fac = db.get_or_404(Facility, facility_id)
    availability = facility_availability(fac)
    assign_form = FacilityEquipmentAssignForm()
    all_eq = Equipment.query.filter_by(is_active=True).order_by(Equipment.equipment_name.asc()).all()
    assign_form.equipment_id.choices = [
        (e.id, f"{e.equipment_code} — {e.equipment_name} (Unassigned: {e.unassigned_quantity})")
        for e in all_eq
    ]
    maint_records = fac.maintenance_records.order_by(MaintenanceRecord.reported_at.desc()).all()
    return render_template(
        "infrastructure/facility_detail.html",
        facility=fac,
        availability=availability,
        assign_form=assign_form,
        maint_records=maint_records,
    )


@infrastructure_bp.route("/facilities/<int:facility_id>/edit", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
def facility_edit(facility_id: int):
    fac = db.get_or_404(Facility, facility_id)
    form = FacilityForm(obj=fac)
    _populate_facility_form(form)
    if form.validate_on_submit():
        try:
            update_facility(
                fac,
                facility_code=form.facility_code.data,
                facility_name=form.facility_name.data,
                facility_type=form.facility_type.data,
                department_id=form.department_id.data,
                building_name=form.building_name.data,
                floor_number=form.floor_number.data,
                capacity=form.capacity.data,
                is_accessible=form.is_accessible.data,
                operational_status=form.operational_status.data,
                notes=form.notes.data,
            )
            flash(f"Facility '{fac.facility_code}' updated.", "success")
            return redirect(url_for("infrastructure.facility_detail", facility_id=fac.id))
        except InfrastructureError as exc:
            flash(str(exc), "danger")
    return render_template(
        "infrastructure/facility_form.html", form=form, facility=fac, title=f"Edit {fac.facility_code}"
    )


@infrastructure_bp.route("/facilities/<int:facility_id>/toggle", methods=["POST"])
@roles_required(ROLE_ADMIN)
def facility_toggle(facility_id: int):
    fac = db.get_or_404(Facility, facility_id)
    toggle_facility(fac)
    flash(f"Facility '{fac.facility_code}' {'activated' if fac.is_active else 'deactivated'}.", "info")
    return redirect(url_for("infrastructure.facility_detail", facility_id=fac.id))


@infrastructure_bp.route("/facilities/<int:facility_id>/assign-equipment", methods=["POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR)
def facility_assign_equipment(facility_id: int):
    fac = db.get_or_404(Facility, facility_id)
    form = FacilityEquipmentAssignForm()
    all_eq = Equipment.query.filter_by(is_active=True).order_by(Equipment.equipment_name.asc()).all()
    form.equipment_id.choices = [(e.id, e.equipment_name) for e in all_eq]
    if form.validate_on_submit():
        try:
            assign_equipment_to_facility(
                facility_id=fac.id,
                equipment_id=form.equipment_id.data,
                quantity=form.quantity.data,
                notes=form.notes.data,
            )
            flash("Equipment assignment updated.", "success")
        except InfrastructureError as exc:
            flash(str(exc), "danger")
    else:
        flash("Please provide a valid equipment item and positive quantity.", "danger")
    return redirect(url_for("infrastructure.facility_detail", facility_id=fac.id))


@infrastructure_bp.route("/facilities/<int:facility_id>/remove-equipment/<int:equipment_id>", methods=["POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR)
def facility_remove_equipment(facility_id: int, equipment_id: int):
    remove_equipment_from_facility(facility_id, equipment_id)
    flash("Equipment removed from facility.", "info")
    return redirect(url_for("infrastructure.facility_detail", facility_id=facility_id))


# --- Equipment ---


@infrastructure_bp.route("/equipment")
@login_required
def equipment():
    q_text = (request.args.get("q") or "").strip()
    category = (request.args.get("category") or "").strip()
    q = Equipment.query
    if q_text:
        like = f"%{q_text}%"
        q = q.filter(
            or_(
                Equipment.equipment_code.ilike(like),
                Equipment.equipment_name.ilike(like),
            )
        )
    if category:
        q = q.filter(Equipment.category == category)
    items = q.order_by(Equipment.equipment_code.asc()).all()
    return render_template(
        "infrastructure/equipment.html",
        equipment_list=items,
        categories=EQUIPMENT_CATEGORIES,
        q_text=q_text,
        category=category,
    )


@infrastructure_bp.route("/equipment/new", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
def equipment_create():
    form = EquipmentForm()
    if form.validate_on_submit():
        try:
            item = create_equipment(
                equipment_code=form.equipment_code.data,
                equipment_name=form.equipment_name.data,
                category=form.category.data,
                total_quantity=form.total_quantity.data,
                condition_status=form.condition_status.data,
                description=form.description.data,
            )
            flash(f"Equipment '{item.equipment_code}' registered.", "success")
            return redirect(url_for("infrastructure.equipment_detail", equipment_id=item.id))
        except InfrastructureError as exc:
            flash(str(exc), "danger")
    return render_template("infrastructure/equipment_form.html", form=form, title="Register Equipment")


@infrastructure_bp.route("/equipment/<int:equipment_id>")
@login_required
def equipment_detail(equipment_id: int):
    item = db.get_or_404(Equipment, equipment_id)
    return render_template("infrastructure/equipment_detail.html", item=item)


@infrastructure_bp.route("/equipment/<int:equipment_id>/edit", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
def equipment_edit(equipment_id: int):
    item = db.get_or_404(Equipment, equipment_id)
    form = EquipmentForm(obj=item)
    if form.validate_on_submit():
        try:
            update_equipment(
                item,
                equipment_code=form.equipment_code.data,
                equipment_name=form.equipment_name.data,
                category=form.category.data,
                total_quantity=form.total_quantity.data,
                condition_status=form.condition_status.data,
                description=form.description.data,
                is_active=form.is_active.data,
            )
            flash(f"Equipment '{item.equipment_code}' updated.", "success")
            return redirect(url_for("infrastructure.equipment_detail", equipment_id=item.id))
        except InfrastructureError as exc:
            flash(str(exc), "danger")
    return render_template(
        "infrastructure/equipment_form.html", form=form, item=item, title=f"Edit {item.equipment_code}"
    )


# --- Maintenance ---


@infrastructure_bp.route("/maintenance")
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR, ROLE_MAINTENANCE, ROLE_VIEWER, ROLE_FACULTY)
def maintenance():
    status_filter = (request.args.get("status") or "").strip()
    priority_filter = (request.args.get("priority") or "").strip()
    q = MaintenanceRecord.query
    if status_filter:
        q = q.filter(MaintenanceRecord.status == status_filter)
    if priority_filter:
        q = q.filter(MaintenanceRecord.priority == priority_filter)
    records = q.order_by(MaintenanceRecord.reported_at.desc()).all()
    return render_template(
        "infrastructure/maintenance.html",
        records=records,
        statuses=MAINTENANCE_STATUSES,
        priorities=MAINTENANCE_PRIORITIES,
        status_filter=status_filter,
        priority_filter=priority_filter,
    )


@infrastructure_bp.route("/maintenance/new", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR, ROLE_MAINTENANCE, ROLE_FACULTY)
def maintenance_create():
    form = MaintenanceReportForm()
    facs = Facility.query.order_by(Facility.facility_code.asc()).all()
    eqs = Equipment.query.order_by(Equipment.equipment_code.asc()).all()
    form.facility_id.choices = [(0, "— None —")] + [(f.id, f"{f.facility_code} — {f.facility_name}") for f in facs]
    form.equipment_id.choices = [(0, "— None —")] + [(e.id, f"{e.equipment_code} — {e.equipment_name}") for e in eqs]

    if form.validate_on_submit():
        try:
            rec = report_maintenance(
                reported_by_id=current_user.id,
                facility_id=form.facility_id.data or None,
                equipment_id=form.equipment_id.data or None,
                title=form.title.data,
                description=form.description.data,
                priority=form.priority.data,
                estimated_cost=form.estimated_cost.data,
                vendor=form.vendor.data,
            )
            flash(f"Maintenance ticket #{rec.id} reported.", "success")
            return redirect(url_for("infrastructure.maintenance_detail", record_id=rec.id))
        except InfrastructureError as exc:
            flash(str(exc), "danger")
    return render_template("infrastructure/maintenance_form.html", form=form, title="Report Maintenance Issue")


@infrastructure_bp.route("/maintenance/<int:record_id>")
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR, ROLE_MAINTENANCE, ROLE_VIEWER, ROLE_FACULTY)
def maintenance_detail(record_id: int):
    rec = db.get_or_404(MaintenanceRecord, record_id)
    form = MaintenanceUpdateForm(obj=rec)
    return render_template("infrastructure/maintenance_detail.html", record=rec, form=form)


@infrastructure_bp.route("/maintenance/<int:record_id>/update", methods=["POST"])
@roles_required(ROLE_ADMIN, ROLE_MAINTENANCE)
def maintenance_update(record_id: int):
    rec = db.get_or_404(MaintenanceRecord, record_id)
    form = MaintenanceUpdateForm()
    if form.validate_on_submit():
        try:
            transition_maintenance(
                rec,
                new_status=form.status.data,
                resolution_details=form.resolution_details.data,
                assigned_to_id=current_user.id,
                estimated_cost=form.estimated_cost.data,
                actual_cost=form.actual_cost.data,
                vendor=form.vendor.data,
            )
            flash(f"Maintenance ticket #{rec.id} updated to '{rec.status}'.", "success")
        except InfrastructureError as exc:
            flash(str(exc), "danger")
    else:
        flash("Invalid maintenance update fields.", "danger")
    return redirect(url_for("infrastructure.maintenance_detail", record_id=rec.id))
