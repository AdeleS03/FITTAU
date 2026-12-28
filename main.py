"""FITTAU yoga studio - Flask web application (Part B).

main.py decides what the site does: it reads forms, checks the user's role and shows pages.
All SQL is in db.py. Every route starts by checking the role, including POST routes,
because hiding a button does not stop someone from sending the request directly.
"""
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

import mysql.connector
from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

import config
import db

app = Flask(__name__)

# config.py reads the settings from .env locally, or from the environment variables in Azure.
app.config["DB_CONFIG"] = config.DB_CONFIG
app.config["DB_TIME_ZONE"] = config.DB_TIME_ZONE
app.secret_key = config.SECRET_KEY

db.init_app(app)

WEEKDAYS = {1: "ראשון", 2: "שני", 3: "שלישי", 4: "רביעי", 5: "חמישי", 6: "שישי", 7: "שבת"}


# ---------------------------------------------------------------- template helpers

@app.template_filter("hhmm")
def format_time(value):
    """MySQL TIME arrives as timedelta. Shows it as HH:MM."""
    if value is None:
        return ""
    minutes = int(value.total_seconds()) // 60
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


@app.template_filter("dmy")
def format_date(value):
    return value.strftime("%d/%m/%Y") if value else ""


@app.template_filter("dmyhm")
def format_datetime(value):
    return value.strftime("%d/%m/%Y %H:%M") if value else ""


@app.template_filter("money")
def format_money(value):
    if value is None:
        return "0 ₪"
    value = Decimal(value)
    return f"{value:,.0f} ₪" if value == value.to_integral() else f"{value:,.2f} ₪"


@app.template_filter("weekday")
def format_weekday(value):
    if isinstance(value, date):
        value = value.isoweekday() % 7 + 1  # Python Monday=1 -> our Sunday=1
    return WEEKDAYS.get(value, "")


@app.context_processor
def inject_user():
    return {"role": session.get("role"), "user_name": session.get("name")}


@app.errorhandler(mysql.connector.Error)
def database_error(error):
    app.logger.error("Database error: %s", error)  # shows in Azure Log stream
    return render_template("error.html", message="משהו השתבש בחיבור לבסיס הנתונים. נסו שוב בעוד רגע."), 500


@app.errorhandler(404)
def not_found(error):
    return render_template("error.html", message="הדף לא נמצא."), 404


# ---------------------------------------------------------------- input helpers

def text_field(name, max_length, required=True):
    """Reads a text field from the form. Raises ValueError with a message for the user."""
    value = request.form.get(name, "").strip()
    if required and not value:
        raise ValueError("יש למלא את כל שדות החובה.")
    if len(value) > max_length:
        raise ValueError(f"השדה ארוך מדי (עד {max_length} תווים).")
    return value


def int_field(name, low, high, label):
    """A whole number in a range. The messages are in the feminine, like the labels: דרגת הקושי, הקיבולת."""
    try:
        value = int(request.form.get(name, ""))
    except ValueError:
        raise ValueError(f"{label} חייבת להיות מספר שלם.")
    if not low <= value <= high:
        raise ValueError(f"{label} חייבת להיות בין {low} ל-{high}.")
    return value


def money_field(name, label, must_be_positive):
    try:
        value = Decimal(request.form.get(name, "")).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValueError(f"{label} חייב להיות מספר.")
    if not value.is_finite():  # Decimal also accepts the text "NaN"
        raise ValueError(f"{label} חייב להיות מספר.")
    if value < 0 or (must_be_positive and value == 0) or value >= Decimal("100000000"):
        raise ValueError(f"{label} חייב להיות {'גדול מאפס' if must_be_positive else 'אי-שלילי'}.")
    return value


def date_field(name, source=None):
    try:
        return date.fromisoformat((source or request.form).get(name, ""))
    except ValueError:
        raise ValueError("תאריך לא תקין.")


def id_field(name):
    value = request.form.get(name, "").strip()
    if not re.fullmatch(r"[0-9]{9}", value):
        raise ValueError("תעודת זהות חייבת להכיל 9 ספרות.")
    return value


def phone_field():
    value = text_field("phone", 20)
    if not re.fullmatch(r"[0-9+\- ]{7,20}", value):
        raise ValueError("מספר הטלפון אינו תקין.")
    return value


def key_number(value, message):
    """A numeric key (slot or type) that arrived from a form. The message is shown if it is not a number."""
    try:
        return int(value)
    except ValueError:
        raise db.RuleError(message)


def coach_choice():
    """Reads the coach list of a workout form and returns (type_id, coach_id).
    The value is a coach ID, or "typeID|coachID" when the special type is chosen too."""
    choice = request.form.get("choice", "")
    if "|" not in choice:
        return None, choice
    type_part, coach_id = choice.split("|", 1)
    return key_number(type_part, "סוג האימון לא נמצא."), coach_id


def workout_key():
    """slot_id and workout_date of the workout a form refers to."""
    try:
        return int(request.form.get("slot_id", "")), date.fromisoformat(request.form.get("workout_date", ""))
    except ValueError:
        raise db.RuleError("האימון לא נמצא.")


def is_manager():
    return session.get("role") == "manager"


def is_trainee():
    return session.get("role") == "trainee"


# ---------------------------------------------------------------- login and registration

@app.route("/")
def home():
    if is_manager():
        return redirect(url_for("manager_home"))
    if is_trainee():
        return redirect(url_for("trainee_home"))
    return render_template("home.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html", form={})
    try:
        user_id = id_field("user_id")
        full_name = text_field("full_name", 100)
        phone = phone_field()
        birth_date = date_field("birth_date")
        if birth_date >= date.today() or birth_date.year < 1900:
            raise ValueError("תאריך הלידה אינו תקין.")
        email = text_field("email", 254).lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError("כתובת הדוא״ל אינה תקינה.")
        password = request.form.get("password", "")
        if len(password) < 6:
            raise ValueError("הסיסמה חייבת להכיל לפחות 6 תווים.")
        if password != request.form.get("password2", ""):
            raise ValueError("הסיסמאות אינן זהות.")
        city = text_field("city", 80)
        street = text_field("street", 120)
        house_number = text_field("house_number", 15)
        health_signed = request.form.get("health_signed") == "on"
        db.add_trainee(user_id, full_name, phone, birth_date, email, generate_password_hash(password),
                       city, street, house_number, health_signed)
    except (ValueError, db.RuleError) as error:
        flash(str(error), "error")
        return render_template("register.html", form=request.form)
    flash("ההרשמה התקבלה. אפשר להתחבר, ולאחר אישור מנהל לרכוש מנוי.", "success")
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    user, role = db.get_manager_by_email(email), "manager"
    if user is None:
        user, role = db.get_trainee_by_email(email), "trainee"
    # The same message for a wrong email and a wrong password, so the form does not reveal which emails exist.
    if user is None or not check_password_hash(user["PasswordHash"], password):
        flash("דוא״ל או סיסמה שגויים.", "error")
        return render_template("login.html", email=email)
    session.clear()
    session["user_id"] = user["UserID"]
    session["role"] = role
    session["name"] = user["FullName"]
    return redirect(url_for("home"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


# ---------------------------------------------------------------- trainee

@app.route("/trainee")
def trainee_home():
    if not is_trainee():
        return redirect(url_for("login"))
    trainee_id = session["user_id"]
    return render_template(
        "trainee.html",
        trainee=db.get_trainee(trainee_id),
        current=db.get_current_period(trainee_id),
        last_end=db.get_last_end_date(trainee_id),
        purchases=db.get_purchases(trainee_id),
        valid=db.has_valid_membership(trainee_id),
    )


@app.route("/health", methods=["POST"])
def health():
    if not is_trainee():
        return redirect(url_for("login"))
    if request.form.get("agree") != "on":
        flash("יש לסמן שקראת את ההצהרה ואת/ה מאשר/ת אותה.", "error")
    else:
        db.sign_health_declaration(session["user_id"])
        flash("הצהרת הבריאות נחתמה.", "success")
    return redirect(url_for("trainee_home"))


@app.route("/purchase", methods=["GET", "POST"])
def purchase():
    if not is_trainee():
        return redirect(url_for("login"))
    trainee_id = session["user_id"]
    trainee = db.get_trainee(trainee_id)
    if not trainee["IsApproved"]:
        flash("הרישום שלך ממתין לאישור מנהל. לאחר האישור ניתן יהיה לרכוש מנוי.", "error")
        return redirect(url_for("trainee_home"))
    if request.method == "GET":
        last_end = db.get_last_end_date(trainee_id)
        next_start = max(date.today(), last_end + timedelta(days=1)) if last_end else date.today()
        return render_template("purchase.html", plans=db.get_plans(), next_start=next_start)
    try:
        start, paid = db.purchase_membership(trainee_id, request.form.get("plan", ""))
    except db.RuleError as error:
        flash(str(error), "error")
        return redirect(url_for("purchase"))
    flash(f"המנוי נרכש בהצלחה ({format_money(paid)}). תחילת התקופה: {format_date(start)}.", "success")
    return redirect(url_for("trainee_home"))


@app.route("/schedule")
def schedule():
    if not is_trainee():
        return redirect(url_for("login"))
    trainee_id = session["user_id"]
    if not db.has_valid_membership(trainee_id):
        flash("לוח האימונים זמין רק למנוי בתוקף.", "error")
        return redirect(url_for("trainee_home"))
    return render_template(
        "schedule.html",
        workouts=db.get_window_workouts(),
        status=db.get_trainee_registration_status(trainee_id),
        free_used=db.get_free_specials_used(trainee_id),
        free_per_month=db.FREE_SPECIAL_PER_MONTH,
    )


@app.route("/book", methods=["POST"])
def book():
    if not is_trainee():
        return redirect(url_for("login"))
    confirmed_price = None
    if request.form.get("confirm") == "1":
        try:
            confirmed_price = money_field("shown_price", "המחיר", must_be_positive=True)
        except ValueError:
            confirmed_price = None  # the confirmation page will be shown again
    try:
        slot_id, workout_date = workout_key()
        result = db.book_workout(session["user_id"], slot_id, workout_date, confirmed_price)
    except db.RuleError as error:
        flash(str(error), "error")
        return redirect(url_for("schedule"))
    if result["needs_confirmation"]:
        # The price shown here is read again from the table when the trainee confirms.
        return render_template("book_confirm.html", workout=result["workout"], price=result["price"],
                               price_changed=confirmed_price is not None)
    if result["paid"]:
        flash(f"נרשמת לאימון. שולמו {format_money(result['paid'])}.", "success")
    else:
        flash("נרשמת לאימון בהצלחה.", "success")
    return redirect(url_for("my_workouts"))


@app.route("/my_workouts")
def my_workouts():
    if not is_trainee():
        return redirect(url_for("login"))
    trainee_id = session["user_id"]
    return render_template("my_workouts.html", registrations=db.get_my_registrations(trainee_id),
                           valid=db.has_valid_membership(trainee_id))


@app.route("/cancel", methods=["POST"])
def cancel():
    if not is_trainee():
        return redirect(url_for("login"))
    try:
        slot_id, workout_date = workout_key()
        db.cancel_registration(session["user_id"], slot_id, workout_date)
        flash("ההרשמה בוטלה. לא ניתן להירשם שוב לאותו אימון.", "success")
    except db.RuleError as error:
        flash(str(error), "error")
    return redirect(url_for("my_workouts"))


# ---------------------------------------------------------------- manager

@app.route("/manager")
def manager_home():
    if not is_manager():
        return redirect(url_for("login"))
    return render_template("manager_home.html", pending=db.get_pending_trainees(), snapshot=db.report_snapshot())


@app.route("/manager/approve", methods=["POST"])
def approve():
    if not is_manager():
        return redirect(url_for("login"))
    if db.approve_trainee(request.form.get("user_id", "")):
        flash("המתאמן/ת אושר/ה.", "success")
    else:
        flash("המתאמן לא נמצא או שכבר אושר.", "error")
    return redirect(url_for("manager_home"))


@app.route("/manager/members")
def members():
    if not is_manager():
        return redirect(url_for("login"))
    rows = db.get_members()
    show = request.args.get("show", "all")
    for row in rows:
        row["Active"] = bool(row["IsApproved"] and row["HealthSigned"] and row["HasPaidPeriod"])
    if show == "active":
        rows = [r for r in rows if r["Active"]]
    elif show == "inactive":
        rows = [r for r in rows if not r["Active"]]
    return render_template("members.html", members=rows, show=show)


@app.route("/manager/members/<user_id>")
def member(user_id):
    """One trainee's full details, with the plan, period and amount paid of every purchase."""
    if not is_manager():
        return redirect(url_for("login"))
    trainee = db.get_trainee(user_id)
    if trainee is None:
        flash("המתאמן לא נמצא.", "error")
        return redirect(url_for("members"))
    return render_template("member.html", trainee=trainee, valid=db.has_valid_membership(user_id),
                           purchases=db.get_purchases(user_id))


@app.route("/manager/plans", methods=["GET", "POST"])
def plans():
    if not is_manager():
        return redirect(url_for("login"))
    if request.method == "POST":
        try:
            price = money_field("price", "המחיר", must_be_positive=False)
            if db.update_plan_price(request.form.get("plan", ""), price):
                flash("המחיר עודכן. רכישות קודמות נשארות במחיר ששולם.", "success")
            else:
                flash("לא בוצע שינוי.", "error")
        except ValueError as error:
            flash(str(error), "error")
        return redirect(url_for("plans"))
    return render_template("plans.html", plans=db.get_plans())


@app.route("/manager/types", methods=["GET", "POST"])
def types():
    if not is_manager():
        return redirect(url_for("login"))
    if request.method == "POST":
        try:
            name = text_field("name", 100)
            difficulty = int_field("difficulty", 1, 5, "דרגת הקושי")
            capacity = int_field("capacity", 1, 20, "הקיבולת")
            price = money_field("price", "המחיר", must_be_positive=True)
            type_id = request.form.get("type_id")
            if type_id:
                db.update_type(key_number(type_id, "סוג האימון לא נמצא."), name, difficulty, capacity, price)
                flash("סוג האימון עודכן.", "success")
            else:
                db.add_type(name, difficulty, capacity, price)
                flash("סוג האימון נוסף. כדי לקבוע אימון מהסוג הזה יש להסמיך לו מאמן.", "success")
        except (ValueError, db.RuleError) as error:
            flash(str(error), "error")
        return redirect(url_for("types"))
    return render_template("types.html", types=db.get_types(), pairs=db.get_certified_pairs())


@app.route("/manager/coaches", methods=["GET", "POST"])
def coaches():
    if not is_manager():
        return redirect(url_for("login"))
    if request.method == "POST":
        try:
            if request.form.get("action") == "remove":
                db.remove_coach(request.form.get("coach_id", ""))
                flash("המאמן הוסר. אימונים שכבר שובץ אליהם יתקיימו כמתוכנן, אלא אם תחליפו מאמן.", "success")
            else:
                coach_id = id_field("coach_id")
                full_name = text_field("full_name", 100)
                phone = phone_field()
                birth_date = date_field("birth_date")
                if birth_date >= date.today():
                    raise ValueError("תאריך הלידה אינו תקין.")
                db.add_coach(coach_id, full_name, phone, birth_date)
                flash("המאמן נוסף.", "success")
        except (ValueError, db.RuleError) as error:
            flash(str(error), "error")
        return redirect(url_for("coaches"))
    certs = {}
    for cert in db.get_certifications():
        certs.setdefault(cert["CoachID"], []).append(cert["Name"])
    return render_template("coaches.html", coaches=db.get_coaches(), certs=certs)


@app.route("/manager/certifications", methods=["GET", "POST"])
def certifications():
    if not is_manager():
        return redirect(url_for("login"))
    if request.method == "POST":
        try:
            coach_id = request.form.get("coach_id", "")
            type_id = key_number(request.form.get("type_id", ""), "יש לבחור סוג אימון.")
            if request.form.get("action") == "remove":
                db.remove_certification(coach_id, type_id)
                flash("ההסמכה הוסרה.", "success")
            else:
                db.add_certification(coach_id, type_id)
                flash("ההסמכה נוספה.", "success")
        except (ValueError, db.RuleError) as error:
            flash(str(error), "error")
        return redirect(url_for("certifications"))
    certs = {}
    for cert in db.get_certifications():
        certs.setdefault(cert["CoachID"], []).append(cert)
    return render_template("certifications.html", coaches=db.get_active_coaches(), types=db.get_types(),
                           certs=certs)


@app.route("/manager/schedule", methods=["GET", "POST"])
def manager_schedule():
    """Two steps without JavaScript: first choose a date, then a free slot and a coach."""
    if not is_manager():
        return redirect(url_for("login"))
    if request.method == "POST":
        try:
            workout_date = date_field("workout_date")
            slot_id = key_number(request.form.get("slot_id", ""), "המועד הקבוע לא נמצא.")
            type_id, coach_id = coach_choice()
            db.schedule_workout(slot_id, workout_date, coach_id, type_id, session["user_id"])
            flash("האימון נקבע.", "success")
        except (ValueError, db.RuleError) as error:
            flash(str(error), "error")
            workout_date = request.form.get("workout_date", "")
        return redirect(url_for("manager_workouts", day=str(workout_date)))

    chosen = None
    free_slots = []
    if request.args.get("date"):
        try:
            chosen = date_field("date", request.args)
            free_slots = db.get_free_slots(chosen)
        except ValueError as error:
            flash(str(error), "error")
    return render_template("manager_schedule.html", chosen=chosen, free_slots=free_slots,
                           coaches=db.get_active_coaches(), pairs=db.get_certified_pairs(),
                           today=date.today())


@app.route("/manager/workouts")
def manager_workouts():
    """A month calendar. The chosen day shows its workouts and the fixed slots that are still free."""
    if not is_manager():
        return redirect(url_for("login"))
    try:
        chosen = date.fromisoformat(request.args.get("day", ""))
        if not 2000 <= chosen.year <= 2100:
            raise ValueError
    except ValueError:
        chosen = date.today()
    first = chosen.replace(day=1)
    next_month = (first + timedelta(days=31)).replace(day=1)
    last = next_month - timedelta(days=1)
    # The calendar shows whole weeks, from Sunday to Saturday.
    start = first - timedelta(days=first.isoweekday() % 7)
    end = last + timedelta(days=6 - last.isoweekday() % 7)
    return render_template("manager_workouts.html", chosen=chosen, today=date.today(),
                           days=[start + timedelta(days=n) for n in range((end - start).days + 1)],
                           previous_month=(first - timedelta(days=1)).replace(day=1), next_month=next_month,
                           workouts=db.get_workouts_between(start, end),
                           free_slots=db.get_free_slots_between(start, end),
                           coaches=db.get_active_coaches(), pairs=db.get_certified_pairs())


@app.route("/manager/workouts/edit", methods=["GET", "POST"])
def edit_workout():
    if not is_manager():
        return redirect(url_for("login"))
    source = request.form if request.method == "POST" else request.args
    try:
        slot_id = int(source.get("slot_id", ""))
        workout_date = date.fromisoformat(source.get("workout_date", ""))
    except ValueError:
        flash("האימון לא נמצא.", "error")
        return redirect(url_for("manager_workouts"))

    if request.method == "POST":
        try:
            type_id, coach_id = coach_choice()
            if type_id is None and request.form.get("current_type"):  # only the coach is replaced
                type_id = key_number(request.form["current_type"], "סוג האימון לא נמצא.")
            db.update_workout(slot_id, workout_date, coach_id, type_id, session["user_id"])
            flash("האימון עודכן. ההרשמות נשארו בתוקף.", "success")
            return redirect(url_for("manager_workouts", day=workout_date.isoformat()))
        except (ValueError, db.RuleError) as error:
            flash(str(error), "error")

    workout = db.get_workout(slot_id, workout_date)
    if workout is None:
        flash("האימון לא נמצא.", "error")
        return redirect(url_for("manager_workouts"))
    return render_template("workout_edit.html", workout=workout, coaches=db.get_active_coaches(),
                           pairs=db.get_certified_pairs())


@app.route("/manager/reports")
def reports():
    if not is_manager():
        return redirect(url_for("login"))
    occupancy = db.report_occupancy_by_slot()
    income = db.report_income_by_month()
    weekly = db.report_registrations_by_week()
    return render_template(
        "reports.html",
        snapshot=db.report_snapshot(),
        income=income,
        # The largest value in each chart is its 100% bar width (the "or 1" avoids dividing by zero).
        max_income=max([r["TotalIncome"] for r in income] or [0]) or 1,
        occupancy=occupancy,
        max_avg=max([r["AvgParticipants"] for r in occupancy] or [0]) or 1,
        weekly=weekly,
        max_week=max([r["ActiveRegs"] + r["CancelledRegs"] for r in weekly] or [0]) or 1,
        coaches=db.report_coach_activity(),
    )


if __name__ == "__main__":
    app.run(debug=True)
