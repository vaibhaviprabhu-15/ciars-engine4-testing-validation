from sqlalchemy import inspect, text

from app.extensions import db


def _ensure_tables(table_names: list[str]) -> list[str]:
    """Create any missing tables in the metadata for the requested list."""
    inspector = inspect(db.engine)
    existing = set(inspector.get_table_names())
    created = []
    for name in table_names:
        if name not in existing:
            table = db.metadata.tables.get(name)
            if table is not None:
                table.create(bind=db.engine, checkfirst=True)
                created.append(name)
    return created


def _ensure_column(table_name: str, column_name: str, ddl_fragment: str) -> bool:
    inspector = inspect(db.engine)
    if table_name not in inspector.get_table_names():
        return False
    cols = {col["name"] for col in inspector.get_columns(table_name)}
    if column_name in cols:
        return False
    db.session.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {ddl_fragment}"))
    db.session.commit()
    return True


def run_upgrade_infrastructure() -> list[str]:
    _ensure_column("users", "session_version", "INTEGER NOT NULL DEFAULT 1")
    created = _ensure_tables(
        ["facilities", "equipment", "facility_equipment", "maintenance_records"]
    )
    _ensure_column("facilities", "is_accessible", "BOOLEAN NOT NULL DEFAULT TRUE")
    _ensure_column("maintenance_records", "estimated_cost", "NUMERIC(10, 2) NULL")
    _ensure_column("maintenance_records", "actual_cost", "NUMERIC(10, 2) NULL")
    _ensure_column("maintenance_records", "vendor", "VARCHAR(140) NULL")
    return created


def run_upgrade_allocation_v1() -> list[str]:
    return _ensure_tables(
        ["allocation_requests", "request_equipment", "allocations", "allocation_decisions", "search_logs"]
    )


def run_upgrade_faculty_v1() -> list[str]:
    return _ensure_tables(["faculty_profiles", "student_profiles", "notifications"])


def run_upgrade_allocation_alternatives_v1() -> list[str]:
    created = _ensure_tables(["allocation_requests", "allocations", "allocation_decisions", "search_logs"])
    _ensure_column("allocation_requests", "selected_facility_id", "INTEGER NULL")
    _ensure_column("allocation_requests", "ranking_profile", "VARCHAR(32) NOT NULL DEFAULT 'balanced'")
    _ensure_column("allocation_requests", "require_accessible", "BOOLEAN NOT NULL DEFAULT FALSE")
    return created


def run_upgrade_academic_foundation_v1() -> list[str]:
    return _ensure_tables(
        ["academic_years", "academic_terms", "programs", "student_groups", "subjects"]
    )


def run_upgrade_timetable_v1() -> list[str]:
    return _ensure_tables(
        [
            "timetable_working_days",
            "timetable_entries",
            "timetable_entry_faculty",
            "timetable_entry_equipment",
            "timetable_exceptions",
            "timetable_change_history",
        ]
    )


def run_upgrade_timetable_v2() -> list[str]:
    created = run_upgrade_timetable_v1()
    _ensure_column("timetable_exceptions", "replacement_date", "DATE NULL")
    _ensure_column("timetable_exceptions", "faculty_user_id", "INTEGER NULL")
    _ensure_column("timetable_entries", "version", "INTEGER NOT NULL DEFAULT 1")
    return created
