import unittest

from app import create_app
from app.extensions import db
from app.models import Department, Role, User
from app.services.authorization import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_MAINTENANCE,
    ROLE_VIEWER,
)
from app.services.setup import create_user_account, seed_roles, seed_working_days


class CiarsTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                "SQLALCHEMY_ENGINE_OPTIONS": {},
                "WTF_CSRF_ENABLED": False,
                "SECRET_KEY": "test-secret-key",
            }
        )
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()
        seed_roles()
        seed_working_days()
        self.dept_cse = Department(code="CSE", name="Computer Science", is_active=True)
        self.dept_ece = Department(code="ECE", name="Electronics", is_active=True)
        db.session.add_all([self.dept_cse, self.dept_ece])
        db.session.flush()

        self.admin = create_user_account(
            email="admin@test.edu",
            full_name="Test Admin",
            password="AdminPassword123!",
            role_name=ROLE_ADMIN,
            department_id=self.dept_cse.id,
            min_password_len=12,
        )
        self.coordinator = create_user_account(
            email="coord@test.edu",
            full_name="Test Coordinator",
            password="CoordPassword123!",
            role_name=ROLE_COORDINATOR,
            department_id=self.dept_cse.id,
        )
        self.maint_user = create_user_account(
            email="maint@test.edu",
            full_name="Test Maintenance",
            password="MaintPassword123!",
            role_name=ROLE_MAINTENANCE,
            department_id=self.dept_cse.id,
        )
        self.viewer = create_user_account(
            email="viewer@test.edu",
            full_name="Test Viewer",
            password="ViewerPassword123!",
            role_name=ROLE_VIEWER,
            department_id=self.dept_cse.id,
        )
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.ctx.pop()

    def login_as(self, email: str, password: str):
        return self.client.post(
            "/login",
            data={"email": email, "password": password},
            follow_redirects=True,
        )

    def logout(self):
        return self.client.post("/logout", follow_redirects=True)
