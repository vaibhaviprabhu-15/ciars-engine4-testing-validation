import click
from flask import Flask, render_template, request, session
from flask_login import current_user, logout_user

from app.config import Config
from app.extensions import csrf, db, login_manager
from app.migrations import (
    run_upgrade_academic_foundation_v1,
    run_upgrade_allocation_alternatives_v1,
    run_upgrade_allocation_v1,
    run_upgrade_faculty_v1,
    run_upgrade_infrastructure,
    run_upgrade_timetable_v1,
    run_upgrade_timetable_v2,
)
from app.models import Role, User
from app.services.authorization import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_MAINTENANCE,
    ROLE_VIEWER,
)
from app.services.notifications import unread_count_for
from app.services.seed import seed_demo_data
from app.services.setup import (
    create_user_account,
    reset_admin_password,
    seed_default_departments,
    seed_roles,
    seed_working_days,
)


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)

    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    @login_manager.user_loader
    def load_user(user_id: str):
        try:
            user = db.session.get(User, int(user_id))
            return user if user and user.is_active else None
        except (TypeError, ValueError):
            return None

    @app.before_request
    def enforce_session_version():
        if current_user.is_authenticated:
            token_ver = session.get("session_version")
            if token_ver is not None and token_ver != current_user.session_version:
                logout_user()
                session.clear()

    @app.after_request
    def prevent_auth_page_caching(response):
        if request.endpoint and not request.endpoint.startswith("static"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response

    @app.context_processor
    def inject_globals():
        unread = 0
        if current_user.is_authenticated:
            unread = unread_count_for(current_user.id)
        return {"unread_notification_count": unread}

    @app.errorhandler(403)
    def forbidden(_err):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_err):
        return render_template("errors/404.html"), 404

    from app.routes.academic import academic_bp
    from app.routes.allocations import allocations_bp, search_bp
    from app.routes.auth import auth_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.faculty import faculty_bp
    from app.routes.infrastructure import infrastructure_bp
    from app.routes.notifications import notifications_bp
    from app.routes.student import student_bp
    from app.routes.timetable import timetable_bp
    from app.routes.users import users_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(infrastructure_bp)
    app.register_blueprint(allocations_bp)
    app.register_blueprint(search_bp)
    app.register_blueprint(faculty_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(academic_bp)
    app.register_blueprint(timetable_bp)
    app.register_blueprint(student_bp)

    _register_cli(app)
    return app


def _register_cli(app: Flask) -> None:
    @app.cli.command("init-ciars")
    def init_ciars():
        """Initialize core CIARS tables, seed default roles/departments, and create first Administrator."""
        db.create_all()
        seed_roles()
        seed_default_departments()
        seed_working_days()
        db.session.commit()

        admin_role = Role.query.filter_by(name=ROLE_ADMIN).first()
        existing_admin = User.query.filter_by(role_id=admin_role.id).first() if admin_role else None
        if existing_admin:
            click.echo(f"Roles & core tables ready. Existing administrator: {existing_admin.email}")
            return

        email = click.prompt("Administrator email")
        full_name = click.prompt("Administrator full name")
        password = click.prompt("Administrator password (min 12 chars)", hide_input=True, confirmation_prompt=True)
        user = create_user_account(
            email=email,
            full_name=full_name,
            password=password,
            role_name=ROLE_ADMIN,
            min_password_len=12,
        )
        db.session.commit()
        click.echo(f"Created initial Administrator account: {user.email}")

    @app.cli.command("add-ciars-user")
    def add_ciars_user():
        """Create a non-Faculty staff user account via CLI."""
        role_choices = [ROLE_ADMIN, ROLE_COORDINATOR, ROLE_MAINTENANCE, ROLE_VIEWER]
        click.echo("Available roles:")
        for idx, rname in enumerate(role_choices, start=1):
            click.echo(f"  {idx}. {rname}")
        choice = click.prompt("Select role number", type=int)
        if choice < 1 or choice > len(role_choices):
            raise click.ClickException("Invalid role selection.")
        role_name = role_choices[choice - 1]
        email = click.prompt("Email")
        full_name = click.prompt("Full name")
        password = click.prompt("Password", hide_input=True, confirmation_prompt=True)
        min_len = 12 if role_name == ROLE_ADMIN else 8
        try:
            user = create_user_account(
                email=email,
                full_name=full_name,
                password=password,
                role_name=role_name,
                min_password_len=min_len,
            )
            db.session.commit()
            click.echo(f"Created {role_name} account: {user.email}")
        except ValueError as exc:
            raise click.ClickException(str(exc)) from exc

    @app.cli.command("reset-ciars-admin")
    def reset_ciars_admin():
        """Reset an Administrator password."""
        email = click.prompt("Administrator email")
        new_pw = click.prompt("New password (min 12 chars)", hide_input=True, confirmation_prompt=True)
        try:
            user = reset_admin_password(email, new_pw)
            click.echo(f"Password updated for Administrator {user.email}.")
        except ValueError as exc:
            raise click.ClickException(str(exc)) from exc

    @app.cli.command("upgrade-infrastructure")
    def upgrade_infrastructure():
        created = run_upgrade_infrastructure()
        click.echo(f"Infrastructure upgrade complete. Created tables: {created}")

    @app.cli.command("upgrade-allocation-v1")
    def upgrade_allocation_v1():
        created = run_upgrade_allocation_v1()
        click.echo(f"Allocation v1 upgrade complete. Created tables: {created}")

    @app.cli.command("upgrade-faculty-v1")
    def upgrade_faculty_v1():
        created = run_upgrade_faculty_v1()
        click.echo(f"Faculty v1 upgrade complete. Created tables: {created}")

    @app.cli.command("upgrade-allocation-alternatives-v1")
    def upgrade_allocation_alternatives_v1():
        created = run_upgrade_allocation_alternatives_v1()
        click.echo(f"Allocation alternatives upgrade complete. Created tables: {created}")

    @app.cli.command("upgrade-academic-foundation-v1")
    def upgrade_academic_foundation_v1():
        created = run_upgrade_academic_foundation_v1()
        click.echo(f"Academic foundation upgrade complete. Created tables: {created}")

    @app.cli.command("upgrade-timetable-v1")
    def upgrade_timetable_v1():
        created = run_upgrade_timetable_v1()
        seed_working_days()
        db.session.commit()
        click.echo(f"Timetable v1 upgrade complete. Created tables: {created}")

    @app.cli.command("upgrade-timetable-v2")
    def upgrade_timetable_v2():
        created = run_upgrade_timetable_v2()
        click.echo(f"Timetable v2 upgrade complete. Created tables: {created}")

    @app.cli.command("seed-demo")
    def seed_demo():
        """Seed realistic demo data across all CIARS modules."""
        db.create_all()
        summary = seed_demo_data()
        click.echo(f"Demo data seeded: {summary}")
        click.echo("Demo accounts (password): admin@ciars.edu (AdminPass1234!), coordinator@ciars.edu (CoordPass1234!), maintenance@ciars.edu (MaintPass1234!), viewer@ciars.edu (ViewerPass1234!), sharma@ciars.edu (Faculty123!), student@ciars.edu (Student123!)")
