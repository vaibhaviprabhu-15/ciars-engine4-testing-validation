from datetime import date

from flask import Blueprint, redirect, render_template, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from app.extensions import db
from app.models import (
    Allocation,
    AllocationRequest,
    Department,
    Equipment,
    Facility,
    FacultyProfile,
    MaintenanceRecord,
    TimetableException,
)
from app.models.maintenance import OPEN_MAINTENANCE_STATUSES
from app.services.allocation import get_search_analytics
from app.services.authorization import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_FACULTY,
    ROLE_MAINTENANCE,
    ROLE_STUDENT,
    ROLE_VIEWER,
    roles_required,
)
from app.services.timetable import get_occurrences_for_date

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/dashboard")


@dashboard_bp.route("/")
@login_required
def home():
    role_name = current_user.role_name
    if role_name == ROLE_ADMIN:
        return redirect(url_for("dashboard.administrator"))
    if role_name == ROLE_FACULTY:
        return redirect(url_for("faculty.portal"))
    if role_name == ROLE_COORDINATOR:
        return redirect(url_for("dashboard.coordinator"))
    if role_name == ROLE_MAINTENANCE:
        return redirect(url_for("dashboard.maintenance"))
    if role_name == ROLE_VIEWER:
        return redirect(url_for("dashboard.management"))
    if role_name == ROLE_STUDENT:
        return redirect(url_for("student.dashboard"))
    return render_template("dashboard.html", workspace_title="CIARS Workspace")


@dashboard_bp.route("/administrator")
@roles_required(ROLE_ADMIN)
def administrator():
    faculty_count = FacultyProfile.query.count()
    pending_requests = AllocationRequest.query.filter_by(status="Pending").count()
    approved_requests = AllocationRequest.query.filter_by(status="Approved").count()
    confirmed_allocations = Allocation.query.filter_by(status="Confirmed").count()
    facility_count = Facility.query.filter_by(is_active=True).count()
    open_maintenance = MaintenanceRecord.query.filter(
        MaintenanceRecord.status.in_(OPEN_MAINTENANCE_STATUSES)
    ).count()
    search_metrics = get_search_analytics()
    recent_requests = AllocationRequest.query.order_by(AllocationRequest.created_at.desc()).limit(6).all()

    return render_template(
        "dashboards/administrator.html",
        faculty_count=faculty_count,
        pending_requests=pending_requests,
        approved_requests=approved_requests,
        confirmed_allocations=confirmed_allocations,
        facility_count=facility_count,
        open_maintenance=open_maintenance,
        search_metrics=search_metrics,
        recent_requests=recent_requests,
    )


@dashboard_bp.route("/coordinator")
@roles_required(ROLE_COORDINATOR, ROLE_ADMIN)
def coordinator():
    today = date.today()
    todays_classes = get_occurrences_for_date(today)
    todays_bookings = Allocation.query.filter_by(event_date=today, status="Confirmed").all()
    total_active_facilities = Facility.query.filter_by(is_active=True).count()
    operational_facilities = Facility.query.filter_by(
        is_active=True, operational_status="Operational"
    ).count()
    occupied_facility_ids = {o["facility_id"] for o in todays_classes} | {
        b.facility_id for b in todays_bookings
    }
    recent_exceptions = (
        TimetableException.query.filter_by(is_active=True)
        .order_by(TimetableException.created_at.desc())
        .limit(6)
        .all()
    )
    pending_requests = AllocationRequest.query.filter_by(status="Pending").count()

    return render_template(
        "dashboards/coordinator.html",
        today=today,
        todays_classes=todays_classes,
        todays_bookings=todays_bookings,
        total_active_facilities=total_active_facilities,
        operational_facilities=operational_facilities,
        occupied_today_count=len(occupied_facility_ids),
        recent_exceptions=recent_exceptions,
        pending_requests=pending_requests,
    )


@dashboard_bp.route("/maintenance")
@roles_required(ROLE_MAINTENANCE, ROLE_ADMIN)
def maintenance():
    priority_order = {"High": 1, "Medium": 2, "Low": 3}
    open_tickets = MaintenanceRecord.query.filter(
        MaintenanceRecord.status.in_(OPEN_MAINTENANCE_STATUSES)
    ).all()
    open_tickets.sort(key=lambda t: (priority_order.get(t.priority, 9), t.reported_at))

    blocked_facilities = Facility.query.filter(
        (Facility.operational_status != "Operational")
        | Facility.id.in_(
            db.session.query(MaintenanceRecord.facility_id).filter(
                MaintenanceRecord.facility_id.isnot(None),
                MaintenanceRecord.status.in_(OPEN_MAINTENANCE_STATUSES),
            )
        )
    ).all()
    degraded_equipment = Equipment.query.filter(
        Equipment.condition_status.in_(("Needs Repair", "Out of Service"))
    ).all()
    resolved_count = MaintenanceRecord.query.filter(
        MaintenanceRecord.status.in_(("Resolved", "Closed"))
    ).count()

    return render_template(
        "dashboards/maintenance.html",
        open_tickets=open_tickets,
        blocked_facilities=blocked_facilities,
        degraded_equipment=degraded_equipment,
        resolved_count=resolved_count,
    )


@dashboard_bp.route("/management")
@roles_required(ROLE_VIEWER, ROLE_ADMIN)
def management():
    total_facilities = Facility.query.count()
    active_operational = Facility.query.filter_by(
        is_active=True, operational_status="Operational"
    ).count()
    maintenance_blocked = Facility.query.filter(
        Facility.operational_status != "Operational"
    ).count()
    department_count = Department.query.filter_by(is_active=True).count()
    pending_count = AllocationRequest.query.filter_by(status="Pending").count()
    approved_count = AllocationRequest.query.filter_by(status="Approved").count()
    confirmed_count = Allocation.query.filter_by(status="Confirmed").count()

    top_booked_rows = (
        db.session.query(Facility, func.count(Allocation.id).label("booking_count"))
        .join(Allocation, Allocation.facility_id == Facility.id)
        .filter(Allocation.status == "Confirmed")
        .group_by(Facility.id)
        .order_by(func.count(Allocation.id).desc())
        .limit(5)
        .all()
    )
    search_metrics = get_search_analytics()

    return render_template(
        "dashboards/management.html",
        total_facilities=total_facilities,
        active_operational=active_operational,
        maintenance_blocked=maintenance_blocked,
        department_count=department_count,
        pending_count=pending_count,
        approved_count=approved_count,
        confirmed_count=confirmed_count,
        top_booked_rows=top_booked_rows,
        search_metrics=search_metrics,
    )
