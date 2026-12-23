from app.extensions import db
from app.models.user import utcnow


class AcademicTerm(db.Model):
    __tablename__ = "academic_terms"

    id = db.Column(db.Integer, primary_key=True)
    academic_year_id = db.Column(db.Integer, db.ForeignKey("academic_years.id"), nullable=False)
    term_code = db.Column(db.String(32), nullable=False)
    term_name = db.Column(db.String(80), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    is_current = db.Column(db.Boolean, nullable=False, default=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    __table_args__ = (
        db.UniqueConstraint("academic_year_id", "term_code", name="uq_term_year_code"),
        db.CheckConstraint("end_date > start_date", name="ck_acad_term_dates"),
    )

    academic_year = db.relationship("AcademicYear", back_populates="terms")

    def __repr__(self) -> str:
        return f"<AcademicTerm {self.term_code} - {self.term_name}>"
