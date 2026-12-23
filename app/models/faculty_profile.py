from app.extensions import db
from app.models.user import utcnow


class FacultyProfile(db.Model):
    __tablename__ = "faculty_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=False)
    employee_code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=False)
    designation = db.Column(db.String(100), nullable=False, default="Assistant Professor")
    phone = db.Column(db.String(32), nullable=True)
    office_room = db.Column(db.String(64), nullable=True)
    specialization = db.Column(db.String(160), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    user = db.relationship("User", back_populates="faculty_profile")
    department = db.relationship("Department")
