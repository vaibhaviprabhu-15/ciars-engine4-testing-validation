from app.extensions import db
from app.models.user import utcnow


class Department(db.Model):
    __tablename__ = "departments"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(24), unique=True, nullable=False, index=True)
    name = db.Column(db.String(140), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    users = db.relationship("User", back_populates="department", lazy="dynamic")
    facilities = db.relationship("Facility", back_populates="department", lazy="dynamic")

    def __repr__(self) -> str:
        return f"<Department {self.code}>"
