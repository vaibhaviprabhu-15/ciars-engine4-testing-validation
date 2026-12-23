from flask_wtf import FlaskForm
from wtforms import BooleanField, PasswordField, SelectField, StringField, SubmitField
from wtforms.validators import DataRequired, Email, EqualTo, Length, Optional

from app.services.authorization import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_MAINTENANCE,
    ROLE_STUDENT,
    ROLE_VIEWER,
)


class LoginForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=160)])
    password = PasswordField("Password", validators=[DataRequired()])
    remember = BooleanField("Keep me signed in")
    submit = SubmitField("Sign In")


class ChangePasswordForm(FlaskForm):
    current_password = PasswordField("Current Password", validators=[DataRequired()])
    new_password = PasswordField("New Password", validators=[DataRequired(), Length(min=8, max=128)])
    confirm_password = PasswordField(
        "Confirm New Password",
        validators=[DataRequired(), EqualTo("new_password", message="Passwords must match.")],
    )
    submit = SubmitField("Update Password")


STAFF_ROLE_CHOICES = [
    (ROLE_ADMIN, ROLE_ADMIN),
    (ROLE_COORDINATOR, ROLE_COORDINATOR),
    (ROLE_MAINTENANCE, ROLE_MAINTENANCE),
    (ROLE_VIEWER, ROLE_VIEWER),
    (ROLE_STUDENT, ROLE_STUDENT),
]


class StaffUserCreateForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(max=120)])
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=160)])
    role_name = SelectField("Role", choices=STAFF_ROLE_CHOICES, validators=[DataRequired()])
    department_id = SelectField("Department", coerce=int, validators=[Optional()])
    roll_number = StringField("Student Roll Number (Students only)", validators=[Optional(), Length(max=32)])
    student_group_id = SelectField("Student Group / Division (Students only)", coerce=int, validators=[Optional()])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=8, max=128)])
    submit = SubmitField("Create Account")


class StaffUserEditForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(max=120)])
    role_name = SelectField("Role", choices=STAFF_ROLE_CHOICES, validators=[DataRequired()])
    department_id = SelectField("Department", coerce=int, validators=[Optional()])
    roll_number = StringField("Student Roll Number (Students only)", validators=[Optional(), Length(max=32)])
    student_group_id = SelectField("Student Group / Division (Students only)", coerce=int, validators=[Optional()])
    is_active = BooleanField("Account Active")
    submit = SubmitField("Save Changes")
