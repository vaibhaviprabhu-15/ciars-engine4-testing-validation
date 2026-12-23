from datetime import date, time
from decimal import Decimal

from app.extensions import db
from app.models import (
    Allocation,
    Department,
    Equipment,
    Facility,
    FacilityEquipment,
    MaintenanceRecord,
    User,
)
from app.models.maintenance import OPEN_MAINTENANCE_STATUSES
from app.models.user import utcnow


class InfrastructureError(ValueError):
    """Domain validation error for infrastructure operations."""


def facility_availability(
    facility: Facility,
    *,
    check_date: date | None = None,
    start_time: time | None = None,
    end_time: time | None = None,
) -> dict:
    """Compute live operational availability summary for a facility."""
    open_tickets = facility.maintenance_records.filter(
        MaintenanceRecord.status.in_(OPEN_MAINTENANCE_STATUSES)
    ).all()
    dept_active = bool(facility.department and facility.department.is_active)

    reasons = []
    if not facility.is_active:
        reasons.append("Facility is inactive")
    if not dept_active:
        reasons.append("Owning department is inactive")
    if facility.operational_status != "Operational":
        reasons.append(f"Operational status is '{facility.operational_status}'")
    if open_tickets:
        reasons.append(f"{len(open_tickets)} open maintenance ticket(s)")

    booking_conflicts = 0
    if check_date and start_time and end_time:
        booking_conflicts = Allocation.query.filter(
            Allocation.facility_id == facility.id,
            Allocation.event_date == check_date,
            Allocation.status == "Confirmed",
            Allocation.start_time < end_time,
            Allocation.end_time > start_time,
        ).count()
        if booking_conflicts:
            reasons.append(f"{booking_conflicts} confirmed booking overlap(s)")

    is_available = len(reasons) == 0
    return {
        "is_available": is_available,
        "status_label": "Available" if is_available else "Unavailable",
        "reasons": reasons,
        "open_maintenance_count": len(open_tickets),
        "booking_conflicts": booking_conflicts,
    }


def create_department(*, code: str, name: str, description: str | None = None) -> Department:
    norm_code = code.strip().upper()
    norm_name = name.strip()
    if not norm_code or not norm_name:
        raise InfrastructureError("Department code and name are required.")
    if Department.query.filter_by(code=norm_code).first():
        raise InfrastructureError(f"Department code '{norm_code}' already exists.")
    if Department.query.filter_by(name=norm_name).first():
        raise InfrastructureError(f"Department name '{norm_name}' already exists.")
    dept = Department(
        code=norm_code,
        name=norm_name,
        description=(description or "").strip() or None,
        is_active=True,
    )
    db.session.add(dept)
    db.session.commit()
    return dept


def update_department(dept: Department, *, code: str, name: str, description: str | None = None) -> Department:
    norm_code = code.strip().upper()
    norm_name = name.strip()
    if not norm_code or not norm_name:
        raise InfrastructureError("Department code and name are required.")
    dup_code = Department.query.filter(Department.code == norm_code, Department.id != dept.id).first()
    if dup_code:
        raise InfrastructureError(f"Department code '{norm_code}' already exists.")
    dup_name = Department.query.filter(Department.name == norm_name, Department.id != dept.id).first()
    if dup_name:
        raise InfrastructureError(f"Department name '{norm_name}' already exists.")
    dept.code = norm_code
    dept.name = norm_name
    dept.description = (description or "").strip() or None
    db.session.commit()
    return dept


def toggle_department(dept: Department) -> Department:
    dept.is_active = not dept.is_active
    db.session.commit()
    return dept


def delete_department(dept: Department) -> None:
    if User.query.filter_by(department_id=dept.id).count() > 0:
        raise InfrastructureError("Cannot delete department referenced by user accounts.")
    if Facility.query.filter_by(department_id=dept.id).count() > 0:
        raise InfrastructureError("Cannot delete department referenced by facilities.")
    db.session.delete(dept)
    db.session.commit()


def create_facility(
    *,
    facility_code: str,
    facility_name: str,
    facility_type: str,
    department_id: int,
    building_name: str,
    floor_number: int,
    capacity: int,
    is_accessible: bool = True,
    operational_status: str = "Operational",
    notes: str | None = None,
) -> Facility:
    norm_code = facility_code.strip().upper()
    if Facility.query.filter_by(facility_code=norm_code).first():
        raise InfrastructureError(f"Facility code '{norm_code}' already exists.")
    if capacity <= 0:
        raise InfrastructureError("Facility capacity must be greater than zero.")
    dept = db.session.get(Department, department_id)
    if not dept:
        raise InfrastructureError("Selected department does not exist.")
    fac = Facility(
        facility_code=norm_code,
        facility_name=facility_name.strip(),
        facility_type=facility_type.strip(),
        department_id=department_id,
        building_name=building_name.strip(),
        floor_number=floor_number,
        capacity=capacity,
        is_accessible=bool(is_accessible),
        operational_status=operational_status,
        is_active=True,
        notes=(notes or "").strip() or None,
    )
    db.session.add(fac)
    db.session.commit()
    return fac


def update_facility(
    facility: Facility,
    *,
    facility_code: str,
    facility_name: str,
    facility_type: str,
    department_id: int,
    building_name: str,
    floor_number: int,
    capacity: int,
    is_accessible: bool = True,
    operational_status: str = "Operational",
    notes: str | None = None,
) -> Facility:
    norm_code = facility_code.strip().upper()
    dup = Facility.query.filter(Facility.facility_code == norm_code, Facility.id != facility.id).first()
    if dup:
        raise InfrastructureError(f"Facility code '{norm_code}' already exists.")
    if capacity <= 0:
        raise InfrastructureError("Facility capacity must be greater than zero.")
    facility.facility_code = norm_code
    facility.facility_name = facility_name.strip()
    facility.facility_type = facility_type.strip()
    facility.department_id = department_id
    facility.building_name = building_name.strip()
    facility.floor_number = floor_number
    facility.capacity = capacity
    facility.is_accessible = bool(is_accessible)
    facility.operational_status = operational_status
    facility.notes = (notes or "").strip() or None
    db.session.commit()
    return facility


def toggle_facility(facility: Facility) -> Facility:
    facility.is_active = not facility.is_active
    db.session.commit()
    return facility


def create_equipment(
    *,
    equipment_code: str,
    equipment_name: str,
    category: str,
    total_quantity: int,
    condition_status: str = "Good",
    description: str | None = None,
) -> Equipment:
    norm_code = equipment_code.strip().upper()
    if Equipment.query.filter_by(equipment_code=norm_code).first():
        raise InfrastructureError(f"Equipment code '{norm_code}' already exists.")
    if total_quantity < 0:
        raise InfrastructureError("Total quantity cannot be negative.")
    item = Equipment(
        equipment_code=norm_code,
        equipment_name=equipment_name.strip(),
        category=category.strip(),
        total_quantity=total_quantity,
        condition_status=condition_status,
        description=(description or "").strip() or None,
        is_active=True,
    )
    db.session.add(item)
    db.session.commit()
    return item


def update_equipment(
    item: Equipment,
    *,
    equipment_code: str,
    equipment_name: str,
    category: str,
    total_quantity: int,
    condition_status: str,
    description: str | None = None,
    is_active: bool = True,
) -> Equipment:
    norm_code = equipment_code.strip().upper()
    dup = Equipment.query.filter(Equipment.equipment_code == norm_code, Equipment.id != item.id).first()
    if dup:
        raise InfrastructureError(f"Equipment code '{norm_code}' already exists.")
    if total_quantity < item.assigned_quantity:
        raise InfrastructureError(
            f"Total quantity ({total_quantity}) cannot be lower than already-assigned quantity ({item.assigned_quantity})."
        )
    item.equipment_code = norm_code
    item.equipment_name = equipment_name.strip()
    item.category = category.strip()
    item.total_quantity = total_quantity
    item.condition_status = condition_status
    item.description = (description or "").strip() or None
    item.is_active = bool(is_active)
    db.session.commit()
    return item


def assign_equipment_to_facility(
    *,
    facility_id: int,
    equipment_id: int,
    quantity: int,
    notes: str | None = None,
) -> FacilityEquipment:
    facility = db.session.get(Facility, facility_id)
    equipment = db.session.get(Equipment, equipment_id)
    if not facility or not equipment:
        raise InfrastructureError("Facility and equipment must both exist.")
    if quantity < 0:
        raise InfrastructureError("Assigned quantity cannot be negative.")

    existing = FacilityEquipment.query.filter_by(
        facility_id=facility_id, equipment_id=equipment_id
    ).first()
    current_in_facility = existing.quantity if existing else 0
    other_assigned = equipment.assigned_quantity - current_in_facility
    if other_assigned + quantity > equipment.total_quantity:
        available = equipment.total_quantity - other_assigned
        raise InfrastructureError(
            f"Cannot assign {quantity} unit(s) of {equipment.equipment_name}; only {available} available."
        )

    if quantity == 0:
        if existing:
            db.session.delete(existing)
            db.session.commit()
        raise InfrastructureError("Assigned quantity must be greater than 0 (or remove assignment explicitly).")

    if existing:
        existing.quantity = quantity
        existing.notes = (notes or "").strip() or None
        link = existing
    else:
        link = FacilityEquipment(
            facility_id=facility_id,
            equipment_id=equipment_id,
            quantity=quantity,
            notes=(notes or "").strip() or None,
        )
        db.session.add(link)
    db.session.commit()
    return link


def remove_equipment_from_facility(facility_id: int, equipment_id: int) -> None:
    link = FacilityEquipment.query.filter_by(
        facility_id=facility_id, equipment_id=equipment_id
    ).first()
    if link:
        db.session.delete(link)
        db.session.commit()


ALLOWED_TRANSITIONS = {
    "Reported": {"In Progress", "Resolved", "Closed"},
    "In Progress": {"Resolved", "Closed"},
    "Resolved": {"Closed", "In Progress"},
    "Closed": set(),
}


def report_maintenance(
    *,
    reported_by_id: int,
    title: str,
    description: str,
    priority: str = "Medium",
    facility_id: int | None = None,
    equipment_id: int | None = None,
    estimated_cost: Decimal | None = None,
    vendor: str | None = None,
) -> MaintenanceRecord:
    if not facility_id and not equipment_id:
        raise InfrastructureError("Maintenance must target a facility, equipment item, or both.")
    if facility_id and not db.session.get(Facility, facility_id):
        raise InfrastructureError("Selected facility does not exist.")
    if equipment_id and not db.session.get(Equipment, equipment_id):
        raise InfrastructureError("Selected equipment does not exist.")

    rec = MaintenanceRecord(
        facility_id=facility_id,
        equipment_id=equipment_id,
        reported_by_id=reported_by_id,
        title=title.strip(),
        description=description.strip(),
        priority=priority,
        status="Reported",
        estimated_cost=estimated_cost,
        vendor=(vendor or "").strip() or None,
    )
    db.session.add(rec)
    db.session.commit()
    return rec


def transition_maintenance(
    record: MaintenanceRecord,
    *,
    new_status: str,
    resolution_details: str | None = None,
    assigned_to_id: int | None = None,
    estimated_cost: Decimal | None = None,
    actual_cost: Decimal | None = None,
    vendor: str | None = None,
) -> MaintenanceRecord:
    if new_status != record.status:
        allowed = ALLOWED_TRANSITIONS.get(record.status, set())
        if new_status not in allowed:
            raise InfrastructureError(
                f"Invalid maintenance status transition from '{record.status}' to '{new_status}'."
            )
    details = (resolution_details or record.resolution_details or "").strip()
    if new_status in ("Resolved", "Closed") and not details:
        raise InfrastructureError("Resolution details are required to resolve or close a maintenance record.")

    now = utcnow()
    record.status = new_status
    if details:
        record.resolution_details = details
    if assigned_to_id is not None:
        record.assigned_to_id = assigned_to_id or None
    if estimated_cost is not None:
        record.estimated_cost = estimated_cost
    if actual_cost is not None:
        record.actual_cost = actual_cost
    if vendor is not None:
        record.vendor = vendor.strip() or None

    if new_status == "Resolved" and not record.resolved_at:
        record.resolved_at = now
    if new_status == "Closed":
        if not record.resolved_at:
            record.resolved_at = now
        record.closed_at = now

    db.session.commit()
    return record
