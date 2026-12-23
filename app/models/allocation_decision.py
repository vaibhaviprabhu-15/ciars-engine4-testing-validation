from app.extensions import db
from app.models.user import utcnow


class AllocationDecision(db.Model):
    __tablename__ = "allocation_decisions"

    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("allocation_requests.id"), nullable=False, index=True)
    allocation_id = db.Column(db.Integer, db.ForeignKey("allocations.id"), nullable=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    action = db.Column(db.String(64), nullable=False)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    request = db.relationship("AllocationRequest", back_populates="decisions")
    allocation = db.relationship("Allocation")
    actor = db.relationship("User")
