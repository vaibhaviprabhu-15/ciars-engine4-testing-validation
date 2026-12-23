from datetime import date, time
from decimal import Decimal

from app.models import Allocation, AllocationRequest, Equipment, Facility
from app.extensions import db
from app.services.infrastructure import (
    InfrastructureError,
    assign_equipment_to_facility,
    create_department,
    create_equipment,
    create_facility,
    delete_department,
    facility_availability,
    report_maintenance,
    toggle_department,
    toggle_facility,
    transition_maintenance,
    update_department,
    update_equipment,
    update_facility,
)
from tests.helpers import CiarsTestCase


class InfrastructureTests(CiarsTestCase):
    def test_01_create_and_update_department(self):
        dept = create_department(code="me", name="Mechanical Eng", description="Mech")
        self.assertEqual(dept.code, "ME")
        update_department(dept, code="MECH", name="Mechanical Engineering")
        self.assertEqual(dept.code, "MECH")

    def test_02_delete_department_blocked_when_referenced(self):
        with self.assertRaises(InfrastructureError):
            delete_department(self.dept_cse)

    def test_03_delete_unreferenced_department_succeeds(self):
        dept = create_department(code="CIVIL", name="Civil Eng")
        delete_department(dept)
        self.assertIsNone(db.session.get(type(dept), dept.id))

    def test_04_create_and_toggle_facility(self):
        fac = create_facility(
            facility_code="lh-101",
            facility_name="Room 101",
            facility_type="Lecture Hall",
            department_id=self.dept_cse.id,
            building_name="Block A",
            floor_number=0,
            capacity=60,
        )
        self.assertEqual(fac.facility_code, "LH-101")
        toggle_facility(fac)
        self.assertFalse(fac.is_active)

    def test_05_facility_availability_reflects_maintenance_and_department(self):
        fac = create_facility(
            facility_code="LH-102",
            facility_name="Room 102",
            facility_type="Lecture Hall",
            department_id=self.dept_ece.id,
            building_name="Block B",
            floor_number=1,
            capacity=50,
        )
        self.assertTrue(facility_availability(fac)["is_available"])
        toggle_department(self.dept_ece)
        self.assertFalse(facility_availability(fac)["is_available"])
        toggle_department(self.dept_ece)
        report_maintenance(
            reported_by_id=self.admin.id,
            facility_id=fac.id,
            title="AC Leak",
            description="Water dripping",
        )
        self.assertFalse(facility_availability(fac)["is_available"])

    def test_06_equipment_assignment_and_unassigned_cap(self):
        fac = create_facility(
            facility_code="LAB-1",
            facility_name="Lab 1",
            facility_type="Computer Lab",
            department_id=self.dept_cse.id,
            building_name="Block A",
            floor_number=1,
            capacity=40,
        )
        eq = create_equipment(
            equipment_code="PROJ-1",
            equipment_name="Projector",
            category="Audio/Visual",
            total_quantity=2,
        )
        assign_equipment_to_facility(facility_id=fac.id, equipment_id=eq.id, quantity=2)
        self.assertEqual(eq.unassigned_quantity, 0)
        with self.assertRaises(InfrastructureError):
            assign_equipment_to_facility(facility_id=fac.id, equipment_id=eq.id, quantity=3)

    def test_07_equipment_update_blocks_lowering_below_assigned(self):
        fac = create_facility(
            facility_code="LAB-2",
            facility_name="Lab 2",
            facility_type="Computer Lab",
            department_id=self.dept_cse.id,
            building_name="Block A",
            floor_number=1,
            capacity=40,
        )
        eq = create_equipment(
            equipment_code="PC-1",
            equipment_name="Workstation",
            category="Computing",
            total_quantity=10,
        )
        assign_equipment_to_facility(facility_id=fac.id, equipment_id=eq.id, quantity=8)
        with self.assertRaises(InfrastructureError):
            update_equipment(
                eq,
                equipment_code="PC-1",
                equipment_name="Workstation",
                category="Computing",
                total_quantity=5,
                condition_status="Good",
            )

    def test_08_maintenance_requires_target(self):
        with self.assertRaises(InfrastructureError):
            report_maintenance(
                reported_by_id=self.admin.id,
                title="Missing Target",
                description="No facility or equipment",
            )

    def test_09_maintenance_state_machine_and_resolution_required(self):
        fac = create_facility(
            facility_code="SEM-1",
            facility_name="Seminar 1",
            facility_type="Seminar Room",
            department_id=self.dept_cse.id,
            building_name="Block A",
            floor_number=0,
            capacity=30,
        )
        rec = report_maintenance(
            reported_by_id=self.admin.id,
            facility_id=fac.id,
            title="Mic Buzz",
            description="Feedback noise",
            estimated_cost=Decimal("500.00"),
            vendor="AV Care",
        )
        transition_maintenance(rec, new_status="In Progress")
        with self.assertRaises(InfrastructureError):
            transition_maintenance(rec, new_status="Resolved")
        transition_maintenance(
            rec,
            new_status="Resolved",
            resolution_details="Replaced XLR cable",
            actual_cost=Decimal("450.00"),
        )
        transition_maintenance(rec, new_status="Closed")
        self.assertEqual(rec.status, "Closed")
        self.assertIsNotNone(rec.closed_at)
        with self.assertRaises(InfrastructureError):
            transition_maintenance(rec, new_status="In Progress")

    def test_10_infrastructure_routes_access_and_filters(self):
        create_facility(
            facility_code="LH-99",
            facility_name="Turing Hall",
            facility_type="Lecture Hall",
            department_id=self.dept_cse.id,
            building_name="Block Z",
            floor_number=0,
            capacity=80,
        )
        self.login_as("admin@test.edu", "AdminPassword123!")
        resp = self.client.get("/infrastructure/facilities?q=Turing")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Turing Hall", resp.data)
        resp_ov = self.client.get("/infrastructure/")
        self.assertEqual(resp_ov.status_code, 200)
