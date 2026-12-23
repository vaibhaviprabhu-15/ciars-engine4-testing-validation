from datetime import date, time

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.allocation_forms import (
    AllocationRequestForm,
    AvailabilitySearchForm,
    DecisionNotesForm,
)
from app.extensions import db
from app.models import Allocation, AllocationRequest, Department, Equipment, Facility, User
from app.models.allocation_request import REQUEST_STATUSES
from app.services.allocation import (
    AllocationError,
    ConfirmationBlockedError,
    RANKING_PROFILE_LABELS,
    approve_request,
    cancel_allocation,
    cancel_request,
    confirm_allocation,
    create_allocation_request,
    global_search,
    log_search_event,
    recommend_alternatives,
    reject_request,
    replace_alternative,
    search_and_rank_facilities,
    select_alternative,
)
from app.services.authorization import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_FACULTY, roles_required

allocations_bp = Blueprint("allocations", __name__, url_prefix="/allocations")
search_bp = Blueprint("search", __name__)


def _parse_equipment_reqs_from_post() -> list[tuple[int, int]]:
    reqs = []
    eq_ids = request.form.getlist("equipment_id")
    qtys = request.form.getlist("equipment_qty")
    for raw_id, raw_qty in zip(eq_ids, qtys):
        if raw_id and raw_qty:
            try:
                eid = int(raw_id)
                qty = int(raw_qty)
                if eid > 0 and qty > 0:
                    reqs.append((eid, qty))
            except ValueError:
                continue
    return reqs


def _populate_search_form(form: AvailabilitySearchForm):
    depts = Department.query.filter_by(is_active=True).order_by(Department.code.asc()).all()
    form.department_id.choices = [(0, "All Departments")] + [(d.id, f"{d.code} — {d.name}") for d in depts]


def _populate_request_form(form: AllocationRequestForm):
    depts = Department.query.filter_by(is_active=True).order_by(Department.code.asc()).all()
    form.department_id.choices = [(d.id, f"{d.code} — {d.name}") for d in depts]
    facs = Facility.query.filter_by(is_active=True).order_by(Facility.facility_code.asc()).all()
    form.requested_facility_id.choices = [(0, "— Let Admin / Ranking Choose —")] + [
        (f.id, f"{f.facility_code} — {f.facility_name} (Cap {f.capacity}, {f.building_name})") for f in facs
    ]


@search_bp.route("/search")
@login_required
def global_search_view():
    q = (request.args.get("q") or "").strip()
    results = global_search(q, current_user) if q else []
    return render_template("allocations/global_search.html", query_text=q, results=results)


@allocations_bp.route("/availability", methods=["GET", "POST"])
@login_required
def availability():
    form = AvailabilitySearchForm()
    _populate_search_form(form)
    equipment_items = Equipment.query.filter_by(is_active=True).order_by(Equipment.equipment_name.asc()).all()

    search_result = None
    search_log_id = None
    selected_eq_reqs: list[tuple[int, int]] = []

    if request.method == "GET" and not request.args.get("run"):
        form.event_date.data = date.today()
        form.start_time.data = time(9, 0)
        form.end_time.data = time(11, 0)
        form.expected_attendees.data = 40

    should_run = form.validate_on_submit() or (
        request.method == "GET" and request.args.get("run") == "1"
    )
    if request.method == "GET" and request.args.get("run") == "1":
        # Support deep-linked query searches
        try:
            if request.args.get("event_date"):
                form.event_date.data = date.fromisoformat(request.args["event_date"])
            if request.args.get("start_time"):
                form.start_time.data = time.fromisoformat(request.args["start_time"])
            if request.args.get("end_time"):
                form.end_time.data = time.fromisoformat(request.args["end_time"])
            if request.args.get("expected_attendees"):
                form.expected_attendees.data = int(request.args["expected_attendees"])
        except ValueError:
            should_run = False

    if should_run and form.event_date.data and form.start_time.data and form.end_time.data:
        selected_eq_reqs = _parse_equipment_reqs_from_post() if request.method == "POST" else []
        custom_weights = None
        if form.ranking_profile.data == "custom":
            custom_weights = {
                "equipment": form.weight_equipment.data or 0.0,
                "capacity": form.weight_capacity.data or 0.0,
                "building": form.weight_building.data or 0.0,
                "accessibility": form.weight_accessibility.data or 0.0,
            }
        try:
            search_result = search_and_rank_facilities(
                event_date=form.event_date.data,
                start_time=form.start_time.data,
                end_time=form.end_time.data,
                expected_attendees=form.expected_attendees.data,
                facility_type=form.facility_type.data or None,
                department_id=form.department_id.data or None,
                preferred_building=form.preferred_building.data or None,
                equipment_reqs=selected_eq_reqs,
                require_accessible=bool(form.require_accessible.data),
                ranking_profile=form.ranking_profile.data,
                custom_weights=custom_weights,
                extended_signals=bool(form.extended_signals.data),
                sort_by=form.sort_by.data,
            )
            top_fac_id = search_result["ranked"][0]["facility"].id if search_result["ranked"] else None
            summary = (
                f"{form.facility_type.data or 'Any'} | "
                f"{form.expected_attendees.data} attendees | "
                f"{form.preferred_building.data or 'Any Building'}"
            )
            slog = log_search_event(
                user_id=current_user.id,
                search_type="availability",
                query_summary=summary,
                ranking_profile=form.ranking_profile.data,
                weights=search_result["weights"],
                eligible_count=len(search_result["ranked"]),
                excluded_count=len(search_result["excluded"]),
                fallback_count=len(search_result["fallback"]),
                top_facility_id=top_fac_id,
            )
            search_log_id = slog.id
        except AllocationError as exc:
            flash(str(exc), "danger")

    return render_template(
        "allocations/availability.html",
        form=form,
        equipment_items=equipment_items,
        selected_eq_reqs=selected_eq_reqs,
        search_result=search_result,
        search_log_id=search_log_id,
        profile_labels=RANKING_PROFILE_LABELS,
    )


@allocations_bp.route("/compare")
@login_required
def compare():
    raw_ids = request.args.getlist("facility_id")
    facility_ids = []
    for rid in raw_ids:
        try:
            fid = int(rid)
            if fid not in facility_ids:
                facility_ids.append(fid)
        except ValueError:
            continue
    facility_ids = facility_ids[:3]
    facilities = Facility.query.filter(Facility.id.in_(facility_ids)).all() if facility_ids else []

    attendees = request.args.get("expected_attendees", default=40, type=int)
    pref_bldg = (request.args.get("preferred_building") or "").strip() or None
    profile = (request.args.get("ranking_profile") or "balanced").strip()

    from app.services.allocation import score_facility

    compared = [
        score_facility(
            fac,
            expected_attendees=max(1, attendees),
            preferred_building=pref_bldg,
            ranking_profile=profile,
            extended_signals=True,
        )
        for fac in facilities
    ]
    return render_template(
        "allocations/compare.html",
        compared=compared,
        attendees=attendees,
        pref_bldg=pref_bldg,
        profile=profile,
    )


@allocations_bp.route("/requests/new", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR, ROLE_FACULTY)
def request_create():
    form = AllocationRequestForm()
    _populate_request_form(form)
    equipment_items = Equipment.query.filter_by(is_active=True).order_by(Equipment.equipment_name.asc()).all()

    if request.method == "GET":
        if current_user.department_id:
            form.department_id.data = current_user.department_id
        if request.args.get("facility_id"):
            form.requested_facility_id.data = request.args.get("facility_id", type=int)
        if request.args.get("facility_type"):
            form.facility_type.data = request.args.get("facility_type")
        if request.args.get("event_date"):
            try:
                form.event_date.data = date.fromisoformat(request.args["event_date"])
            except ValueError:
                pass
        if request.args.get("start_time"):
            try:
                form.start_time.data = time.fromisoformat(request.args["start_time"])
            except ValueError:
                pass
        if request.args.get("end_time"):
            try:
                form.end_time.data = time.fromisoformat(request.args["end_time"])
            except ValueError:
                pass
        if request.args.get("expected_attendees"):
            form.expected_attendees.data = request.args.get("expected_attendees", type=int)
        if request.args.get("preferred_building"):
            form.preferred_building.data = request.args.get("preferred_building")

    if form.validate_on_submit():
        eq_reqs = _parse_equipment_reqs_from_post()
        search_log_id = request.form.get("search_log_id", type=int)
        selected_rank = request.form.get("selected_rank", type=int)
        try:
            req = create_allocation_request(
                requester=current_user,
                department_id=form.department_id.data,
                facility_type=form.facility_type.data,
                purpose=form.purpose.data,
                event_date=form.event_date.data,
                start_time=form.start_time.data,
                end_time=form.end_time.data,
                expected_attendees=form.expected_attendees.data,
                requested_facility_id=form.requested_facility_id.data or None,
                preferred_building=form.preferred_building.data,
                require_accessible=bool(form.require_accessible.data),
                ranking_profile=form.ranking_profile.data,
                equipment_reqs=eq_reqs,
                remarks=form.remarks.data,
                search_log_id=search_log_id,
                selected_rank=selected_rank,
            )
            flash(f"Allocation request {req.reference_code} submitted.", "success")
            # If requested facility is unavailable, guide to ranked alternatives
            if req.requested_facility_id:
                from app.services.allocation import facility_eligibility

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
                        "Your originally requested facility is currently unavailable for this slot. "
                        "Select a ranked alternative below.",
                        "warning",
                    )
                    return redirect(url_for("allocations.request_alternatives", request_id=req.id))

            return redirect(url_for("allocations.request_detail", request_id=req.id))
        except AllocationError as exc:
            flash(str(exc), "danger")

    return render_template(
        "allocations/request_form.html",
        form=form,
        equipment_items=equipment_items,
        search_log_id=request.args.get("search_log_id"),
        selected_rank=request.args.get("selected_rank"),
    )


@allocations_bp.route("/requests/<int:request_id>")
@login_required
def request_detail(request_id: int):
    req = db.get_or_404(AllocationRequest, request_id)
    if current_user.role_name == ROLE_FACULTY and req.requester_id != current_user.id:
        flash("You can only view your own allocation requests.", "danger")
        return redirect(url_for("faculty.portal"))
    decision_form = DecisionNotesForm()
    facs = Facility.query.filter_by(is_active=True, operational_status="Operational").order_by(
        Facility.facility_code.asc()
    ).all()
    return render_template(
        "allocations/request_detail.html",
        req=req,
        decision_form=decision_form,
        facilities=facs,
    )


@allocations_bp.route("/requests/<int:request_id>/alternatives", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR, ROLE_FACULTY)
def request_alternatives(request_id: int):
    req = db.get_or_404(AllocationRequest, request_id)
    if current_user.role_name == ROLE_FACULTY and req.requester_id != current_user.id:
        flash("You can only manage alternatives on your own requests.", "danger")
        return redirect(url_for("faculty.portal"))

    if request.method == "POST":
        facility_id = request.form.get("facility_id", type=int)
        if not facility_id:
            flash("Select an alternative facility.", "warning")
        else:
            try:
                select_alternative(req, facility_id=facility_id, actor=current_user)
                flash("Alternative facility selected and sent for review.", "success")
                return redirect(url_for("allocations.request_detail", request_id=req.id))
            except AllocationError as exc:
                flash(str(exc), "danger")

    profile = (request.args.get("ranking_profile") or req.ranking_profile or "balanced").strip()
    extended = request.args.get("extended") == "1"
    rec_result = recommend_alternatives(req, ranking_profile=profile, extended_signals=extended)
    return render_template(
        "allocations/alternatives.html",
        req=req,
        rec_result=rec_result,
        profile=profile,
        extended=extended,
        profile_labels=RANKING_PROFILE_LABELS,
    )


@allocations_bp.route("/review")
@roles_required(ROLE_ADMIN)
def review_queue():
    pending = (
        AllocationRequest.query.filter(AllocationRequest.status.in_(("Pending", "Approved")))
        .order_by(AllocationRequest.event_date.asc(), AllocationRequest.start_time.asc())
        .all()
    )
    return render_template("allocations/review_queue.html", requests_list=pending)


@allocations_bp.route("/admin-requests")
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR)
def admin_requests():
    dept_id = request.args.get("department_id", type=int)
    faculty_id = request.args.get("faculty_id", type=int)
    status = (request.args.get("status") or "").strip()
    event_date_str = (request.args.get("event_date") or "").strip()

    q = AllocationRequest.query
    if dept_id:
        q = q.filter(AllocationRequest.department_id == dept_id)
    if faculty_id:
        q = q.filter(AllocationRequest.requester_id == faculty_id)
    if status:
        q = q.filter(AllocationRequest.status == status)
    if event_date_str:
        try:
            q = q.filter(AllocationRequest.event_date == date.fromisoformat(event_date_str))
        except ValueError:
            pass

    items = q.order_by(AllocationRequest.created_at.desc()).all()
    depts = Department.query.order_by(Department.code.asc()).all()
    requesters = User.query.order_by(User.full_name.asc()).all()
    return render_template(
        "allocations/admin_requests.html",
        requests_list=items,
        departments=depts,
        requesters=requesters,
        statuses=REQUEST_STATUSES,
        dept_id=dept_id,
        faculty_id=faculty_id,
        status=status,
        event_date_str=event_date_str,
    )


@allocations_bp.route("/requests/<int:request_id>/approve", methods=["POST"])
@roles_required(ROLE_ADMIN)
def approve(request_id: int):
    req = db.get_or_404(AllocationRequest, request_id)
    facility_id = request.form.get("facility_id", type=int) or req.target_facility_id
    notes = (request.form.get("notes") or "").strip() or None
    try:
        alloc = approve_request(req, actor=current_user, facility_id=facility_id, notes=notes)
        flash(
            f"Proposal approved for {alloc.facility.facility_code}. Confirm booking to lock the room.",
            "success",
        )
    except AllocationError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("allocations.request_detail", request_id=req.id))


@allocations_bp.route("/allocations/<int:allocation_id>/confirm", methods=["POST"])
@roles_required(ROLE_ADMIN)
def confirm(allocation_id: int):
    alloc = db.get_or_404(Allocation, allocation_id)
    notes = (request.form.get("notes") or "").strip() or None
    try:
        confirm_allocation(alloc, actor=current_user, notes=notes)
        flash(f"Allocation confirmed for {alloc.facility.facility_code}!", "success")
    except ConfirmationBlockedError as exc:
        flash(f"{exc} Faculty has been notified to pick an alternative.", "warning")
    except AllocationError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("allocations.request_detail", request_id=alloc.request_id))


@allocations_bp.route("/requests/<int:request_id>/alternative", methods=["POST"])
@roles_required(ROLE_ADMIN)
def replace_alt(request_id: int):
    req = db.get_or_404(AllocationRequest, request_id)
    new_fac_id = request.form.get("facility_id", type=int)
    notes = (request.form.get("notes") or "").strip() or None
    if not new_fac_id:
        flash("Select a replacement facility.", "warning")
        return redirect(url_for("allocations.request_detail", request_id=req.id))
    try:
        alloc = replace_alternative(req, new_facility_id=new_fac_id, actor=current_user, notes=notes)
        flash(f"Replaced facility with {alloc.facility.facility_code} and re-approved proposal.", "success")
    except AllocationError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("allocations.request_detail", request_id=req.id))


@allocations_bp.route("/requests/<int:request_id>/reject", methods=["POST"])
@roles_required(ROLE_ADMIN)
def reject(request_id: int):
    req = db.get_or_404(AllocationRequest, request_id)
    notes = request.form.get("notes") or ""
    try:
        reject_request(req, actor=current_user, notes=notes)
        flash(f"Request {req.reference_code} rejected.", "info")
    except AllocationError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("allocations.request_detail", request_id=req.id))


@allocations_bp.route("/requests/<int:request_id>/cancel", methods=["POST"])
@login_required
def cancel_req(request_id: int):
    req = db.get_or_404(AllocationRequest, request_id)
    if current_user.role_name != ROLE_ADMIN and req.requester_id != current_user.id:
        flash("You do not have permission to cancel this request.", "danger")
        return redirect(url_for("dashboard.home"))
    notes = request.form.get("notes")
    try:
        cancel_request(req, actor=current_user, notes=notes)
        flash(f"Request {req.reference_code} cancelled.", "info")
    except AllocationError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("allocations.request_detail", request_id=req.id))


@allocations_bp.route("/allocations/<int:allocation_id>/cancel", methods=["POST"])
@roles_required(ROLE_ADMIN)
def cancel_alloc(allocation_id: int):
    alloc = db.get_or_404(Allocation, allocation_id)
    notes = request.form.get("notes")
    try:
        cancel_allocation(alloc, actor=current_user, notes=notes)
        flash(f"Confirmed booking {alloc.request.reference_code} cancelled.", "info")
    except AllocationError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("allocations.request_detail", request_id=alloc.request_id))
