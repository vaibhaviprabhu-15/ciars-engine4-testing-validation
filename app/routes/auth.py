from urllib.parse import urljoin, urlparse

from flask import Blueprint, current_app, flash, make_response, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db
from app.forms import ChangePasswordForm, LoginForm
from app.models import User

auth_bp = Blueprint("auth", __name__)


def safe_local_target(target: str | None) -> str | None:
    """Validate that a redirect target is strictly local to this host."""
    if not target:
        return None
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    if test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc:
        if target.startswith("/") and not target.startswith("//"):
            return target
        # Reconstruct path+query only if it shares netloc
        if test_url.path.startswith("/"):
            return test_url.path + (f"?{test_url.query}" if test_url.query else "")
    return None


@auth_bp.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.home"))
    return redirect(url_for("auth.login"))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.home"))

    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(form.password.data):
            flash("Invalid email or password.", "danger")
            return render_template("auth/login.html", form=form), 401
        if not user.is_active:
            flash("This account has been deactivated. Contact an Administrator.", "warning")
            return render_template("auth/login.html", form=form), 403

        login_user(user, remember=form.remember.data)
        session.permanent = bool(form.remember.data)
        session["session_version"] = user.session_version
        next_target = safe_local_target(request.args.get("next"))
        return redirect(next_target or url_for("dashboard.home"))

    return render_template("auth/login.html", form=form)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    if current_user.is_authenticated:
        current_user.session_version = (current_user.session_version or 1) + 1
        db.session.commit()
    logout_user()
    session.clear()
    flash("You have been signed out and your session has been terminated.", "info")
    resp = make_response(redirect(url_for("auth.login")))
    session_cookie_name = current_app.config.get("SESSION_COOKIE_NAME", "session")
    remember_cookie_name = current_app.config.get("REMEMBER_COOKIE_NAME", "remember_token")
    resp.delete_cookie(session_cookie_name)
    resp.delete_cookie(remember_cookie_name)
    return resp


@auth_bp.route("/account/password", methods=["GET", "POST"])
@login_required
def change_password():
    form = ChangePasswordForm()
    if form.validate_on_submit():
        if not current_user.check_password(form.current_password.data):
            flash("Current password is incorrect.", "danger")
            return render_template("auth/change_password.html", form=form), 400
        current_user.set_password(form.new_password.data)
        db.session.commit()
        flash("Your password has been updated.", "success")
        return redirect(url_for("dashboard.home"))
    return render_template("auth/change_password.html", form=form)
