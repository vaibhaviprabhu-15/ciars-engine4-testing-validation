from app.extensions import db
from app.models.user import utcnow


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    message = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(32), nullable=False, default="info")
    related_request_id = db.Column(db.Integer, db.ForeignKey("allocation_requests.id"), nullable=True)
    related_allocation_id = db.Column(db.Integer, db.ForeignKey("allocations.id"), nullable=True)
    is_read = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="notifications")
    related_request = db.relationship("AllocationRequest")
    related_allocation = db.relationship("Allocation")
