from app.extensions import db
from app.models.user import utcnow


class SearchLog(db.Model):
    __tablename__ = "search_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    search_type = db.Column(db.String(32), nullable=False, default="availability")
    query_summary = db.Column(db.String(255), nullable=False)
    ranking_profile = db.Column(db.String(32), nullable=False, default="balanced")
    weights_json = db.Column(db.Text, nullable=True)
    eligible_count = db.Column(db.Integer, nullable=False, default=0)
    excluded_count = db.Column(db.Integer, nullable=False, default=0)
    fallback_count = db.Column(db.Integer, nullable=False, default=0)
    top_facility_id = db.Column(db.Integer, db.ForeignKey("facilities.id"), nullable=True)
    selected_facility_id = db.Column(db.Integer, db.ForeignKey("facilities.id"), nullable=True)
    selected_rank = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    user = db.relationship("User")
    top_facility = db.relationship("Facility", foreign_keys=[top_facility_id])
    selected_facility = db.relationship("Facility", foreign_keys=[selected_facility_id])
