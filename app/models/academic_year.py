from app.extensions import db
from app.models.user import utcnow


class AcademicYear(db.Model):
    __tablename__ = "academic_years"

    id = db.Column(db.Integer, primary_key=True)
    year_label = db.Column(db.String(32), unique=True, nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    is_current = db.Column(db.Boolean, nullable=False, default=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    __table_args__ = (
        db.CheckConstraint("end_date > start_date", name="ck_acad_year_dates"),
    )

    terms = db.relationship("AcademicTerm", back_populates="academic_year", cascade="all, delete-orphan")
    student_groups = db.relationship("StudentGroup", back_populates="academic_year")

    def __repr__(self) -> str:
        return f"<AcademicYear {self.year_label}>"
