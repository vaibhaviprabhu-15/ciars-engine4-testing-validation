from datetime import date, time

from app.extensions import db
from app.models import AllocationRequest, Notification
from app.routes.auth import safe_local_target
from app.services.allocation import approve_request, confirm_allocation, create_allocation_request
from app.services.faculty import (
    FacultyError,
    create_faculty_account,
    toggle_faculty_account,
    update_faculty_account,
)
from app.services.infrastructure import create_equipment, create_facility
from tests.helpers import CiarsTestCase


class FacultyPortalTests(CiarsTestCase):
    def setUp(self):
        super().setUp()
        self.fp = create_faculty_account(
            email="prof@test.edu",
            full_name="Prof. One",
            password="FacultyPassword1!",
            employee_code="F-100",
            department_id=self.dept_cse.id,
        )
        self.fac_user = self.fp.user
        self.room = create_facility(
            facility_code="CSE-1",
            facility_name="CSE Room 1",
            facility_type="Lecture Hall",
            department_id=self.dept_cse.id,
            building_name="Block A",
            floor_number=0,
            capacity=60,
        )
        self.eq = create_equipment(
            equipment_code="MIC-1",
            equipment_name="Wireless Mic",
            category="Audio/Visual",
            total_quantity=4,
        )

    def test_01_login_and_role_redirects(self):
        resp = self.login_as("prof@test.edu", "FacultyPassword1!")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Faculty Portal", resp.data)
        self.logout()
        resp_adm = self.login_as("admin@test.edu", "AdminPassword123!")
        self.assertIn(b"Administrator Workspace", resp_adm.data)

    def test_02_invalid_login_rejected(self):
        resp = self.login_as("prof@test.edu", "WrongPassword")
        self.assertEqual(resp.status_code, 401)
        self.assertIn(b"Invalid email or password", resp.data)

    def test_03_open_redirect_protection(self):
        with self.app.test_request_context("/"):
            self.assertEqual(safe_local_target("/faculty/"), "/faculty/")
            self.assertIsNone(safe_local_target("https://evil.example.com/phish"))
            self.assertIsNone(safe_local_target("//evil.example.com"))

    def test_04_faculty_cannot_access_admin_routes(self):
        self.login_as("prof@test.edu", "FacultyPassword1!")
        resp = self.client.get("/faculty-management")
        self.assertEqual(resp.status_code, 403)
        resp2 = self.client.get("/allocations/review")
        self.assertEqual(resp2.status_code, 403)

    def test_05_faculty_space_request_route(self):
        self.login_as("prof@test.edu", "FacultyPassword1!")
        resp = self.client.post(
            "/faculty/request-space",
            data={
                "facility_type": "Lecture Hall",
                "requested_facility_id": self.room.id,
                "purpose": "AI Club Session",
                "event_date": "2026-12-20",
                "start_time": "10:00",
                "end_time": "12:00",
                "expected_attendees": 40,
            },
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(AllocationRequest.query.count(), 1)

    def test_06_faculty_equipment_request_route(self):
        self.login_as("prof@test.edu", "FacultyPassword1!")
        resp = self.client.post(
            "/faculty/request-equipment",
            data={
                "requested_facility_id": self.room.id,
                "purpose": "Audio Setup",
                "event_date": "2026-12-20",
                "start_time": "14:00",
                "end_time": "15:00",
                "expected_attendees": 30,
                "equipment_id": [str(self.eq.id)],
                "equipment_qty": ["2"],
            },
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        req = AllocationRequest.query.first()
        self.assertEqual(req.request_kind, "Equipment")

    def test_07_faculty_bookings_and_profile_pages(self):
        req = create_allocation_request(
            requester=self.fac_user,
            department_id=self.dept_cse.id,
            facility_type="Lecture Hall",
            purpose="Confirmed Class",
            event_date=date(2026, 12, 22),
            start_time=time(9, 0),
            end_time=time(10, 0),
            expected_attendees=40,
            requested_facility_id=self.room.id,
        )
        alloc = approve_request(req, actor=self.admin)
        confirm_allocation(alloc, actor=self.admin)

        self.login_as("prof@test.edu", "FacultyPassword1!")
        r1 = self.client.get("/faculty/bookings")
        self.assertIn(b"Confirmed Class", r1.data)
        r2 = self.client.get("/faculty/profile")
        self.assertIn(b"F-100", r2.data)

    def test_08_faculty_cannot_submit_under_other_department(self):
        with self.assertRaises(Exception):
            create_allocation_request(
                requester=self.fac_user,
                department_id=self.dept_ece.id,
                facility_type="Lecture Hall",
                purpose="Cross Dept",
                event_date=date(2026, 12, 22),
                start_time=time(9, 0),
                end_time=time(10, 0),
                expected_attendees=30,
                requested_facility_id=self.room.id,
            )

    def test_09_admin_create_faculty_atomic_and_duplicate_guard(self):
        with self.assertRaises(FacultyError):
            create_faculty_account(
                email="prof@test.edu",
                full_name="Dup",
                password="Password123!",
                employee_code="F-999",
                department_id=self.dept_cse.id,
            )

    def test_10_admin_edit_and_toggle_faculty(self):
        update_faculty_account(
            self.fp,
            full_name="Prof. Updated",
            employee_code="F-100",
            department_id=self.dept_cse.id,
            designation="Professor",
        )
        self.assertEqual(self.fac_user.full_name, "Prof. Updated")
        toggle_faculty_account(self.fp)
        self.assertFalse(self.fac_user.is_active)
        resp = self.login_as("prof@test.edu", "FacultyPassword1!")
        self.assertEqual(resp.status_code, 403)

    def test_11_admin_faculty_management_web_routes(self):
        self.login_as("admin@test.edu", "AdminPassword123!")
        resp = self.client.get("/faculty-management?q=F-100")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Prof. One", resp.data)

    def test_12_notifications_inbox_and_mark_read(self):
        create_allocation_request(
            requester=self.fac_user,
            department_id=self.dept_cse.id,
            facility_type="Lecture Hall",
            purpose="Notify Me",
            event_date=date(2026, 12, 22),
            start_time=time(9, 0),
            end_time=time(10, 0),
            expected_attendees=30,
            requested_facility_id=self.room.id,
        )
        self.login_as("prof@test.edu", "FacultyPassword1!")
        notif = Notification.query.filter_by(user_id=self.fac_user.id).first()
        self.assertFalse(notif.is_read)
        resp = self.client.post(f"/notifications/{notif.id}/read", follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        db.session.refresh(notif)
        self.assertTrue(notif.is_read)

    def test_13_notifications_mark_all_read(self):
        self.login_as("admin@test.edu", "AdminPassword123!")
        create_allocation_request(
            requester=self.fac_user,
            department_id=self.dept_cse.id,
            facility_type="Lecture Hall",
            purpose="Notify Admin",
            event_date=date(2026, 12, 22),
            start_time=time(9, 0),
            end_time=time(10, 0),
            expected_attendees=30,
            requested_facility_id=self.room.id,
        )
        self.assertGreater(Notification.query.filter_by(user_id=self.admin.id, is_read=False).count(), 0)
        self.client.post("/notifications/mark-all-read", follow_redirects=True)
        self.assertEqual(Notification.query.filter_by(user_id=self.admin.id, is_read=False).count(), 0)

    def test_14_change_password_route(self):
        self.login_as("prof@test.edu", "FacultyPassword1!")
        resp = self.client.post(
            "/account/password",
            data={
                "current_password": "FacultyPassword1!",
                "new_password": "NewFacultyPassword99!",
                "confirm_password": "NewFacultyPassword99!",
            },
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.logout()
        resp2 = self.login_as("prof@test.edu", "NewFacultyPassword99!")
        self.assertIn(b"Faculty Portal", resp2.data)

    def test_15_logout_kills_session_and_prevents_replay(self):
        self.login_as("prof@test.edu", "FacultyPassword1!")
        # Capture the authenticated session cookie before logout
        with self.client.session_transaction() as sess:
            old_sess = dict(sess)
        self.assertIn("session_version", old_sess)
        r_dash = self.client.get("/faculty/")
        self.assertEqual(r_dash.status_code, 200)
        self.assertIn("no-store", r_dash.headers.get("Cache-Control", ""))

        self.logout()
        # Replay the old session payload on a fresh request
        with self.client.session_transaction() as sess:
            sess.update(old_sess)
        r_after = self.client.get("/faculty/", follow_redirects=False)
        self.assertEqual(r_after.status_code, 302)
        self.assertIn("/login", r_after.location)
