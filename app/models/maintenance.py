from app.extensions import db
from app.models.user import utcnow

MAINTENANCE_PRIORITIES = ("High", "Medium", "Low")
MAINTENANCE_STATUSES = ("Reported", "In Progress", "Resolved", "Closed")
OPEN_MAINTENANCE_STATUSES = ("Reported", "In Progress")


class MaintenanceRecord(db.Model):
    __tablename__ = "maintenance_records"

    id = db.Column(db.Integer, primary_key=True)
    facility_id = db.Column(db.Integer, db.ForeignKey("facilities.id"), nullable=True)
    equipment_id = db.Column(db.Integer, db.ForeignKey("equipment.id"), nullable=True)
    reported_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    assigned_to_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=False)
    priority = db.Column(db.String(16), nullable=False, default="Medium")
    status = db.Column(db.String(24), nullable=False, default="Reported", index=True)
    resolution_details = db.Column(db.Text, nullable=True)
    estimated_cost = db.Column(db.Numeric(10, 2), nullable=True)
    actual_cost = db.Column(db.Numeric(10, 2), nullable=True)
    vendor = db.Column(db.String(140), nullable=True)
    reported_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    resolved_at = db.Column(db.DateTime, nullable=True)
    closed_at = db.Column(db.DateTime, nullable=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    facility = db.relationship("Facility", back_populates="maintenance_records")
    equipment = db.relationship("Equipment", back_populates="maintenance_records")
    reported_by = db.relationship("User", foreign_keys=[reported_by_id])
    assigned_to = db.relationship("User", foreign_keys=[assigned_to_id])
