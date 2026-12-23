from app.extensions import db
from app.models.user import utcnow

SUBJECT_SESSION_TYPES = ("Lecture", "Lab", "Tutorial", "Seminar")


class Subject(db.Model):
    __tablename__ = "subjects"

    id = db.Column(db.Integer, primary_key=True)
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=False)
    program_id = db.Column(db.Integer, db.ForeignKey("programs.id"), nullable=False)
    subject_code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    subject_name = db.Column(db.String(160), nullable=False)
    semester_number = db.Column(db.Integer, nullable=False)
    credits = db.Column(db.Integer, nullable=False, default=3)
    session_type = db.Column(db.String(24), nullable=False, default="Lecture")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    __table_args__ = (
        db.CheckConstraint("semester_number > 0", name="ck_subject_sem_pos"),
        db.CheckConstraint("credits > 0", name="ck_subject_credits_pos"),
    )

    department = db.relationship("Department")
    program = db.relationship("Program", back_populates="subjects")
