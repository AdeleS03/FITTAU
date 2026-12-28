"""Database access for FITTAU.

This is the only module that contains SQL. main.py calls the functions here.
Table and column names are the same as in section 4 of Part A.
Every rule check that must be consistent with an INSERT or UPDATE runs inside
`with transaction():`, together with that INSERT or UPDATE.
"""
from contextlib import contextmanager

import mysql.connector
from flask import current_app, g
from mysql.connector import IntegrityError, errorcode

REGULAR_CAPACITY = 20        # max participants in a regular workout
WEEKLY_REGULAR_LIMIT = 3     # active regular registrations per week (Sun-Sat)
FREE_SPECIAL_PER_MONTH = 2   # free special registrations per calendar month
WINDOW_DAYS = 14             # registration window, from now

# End of a membership period: the start date plus the plan's months, minus one day
# (Part A, assumption 2). Used with the aliases P = MembershipPurchases, M = MembershipPlans.
END_DATE = "DATE_SUB(DATE_ADD(P.StartDate, INTERVAL M.DurationMonths MONTH), INTERVAL 1 DAY)"


class RuleError(Exception):
    """A business rule was broken. The message is shown to the user as is."""


# ---------------------------------------------------------------- connection

def get_db():
    """One connection per request, kept in flask.g (as in exercise 7)."""
    if "db" not in g:
        g.db = mysql.connector.connect(**current_app.config["DB_CONFIG"], autocommit=True)
        time_zone = current_app.config.get("DB_TIME_ZONE")
        if time_zone:
            # In the cloud MySQL runs in UTC. Without this, NOW() and CURDATE()
            # would be two hours off and quotas would be wrong around midnight.
            cursor = g.db.cursor()
            cursor.execute("SET time_zone = %s", (time_zone,))
            cursor.close()
    return g.db


def close_db(error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_app(app):
    app.teardown_appcontext(close_db)


@contextmanager
def get_cursor():
    cursor = get_db().cursor(dictionary=True, buffered=True)
    try:
        yield cursor
    finally:
        cursor.close()


def query(sql, params=()):
    with get_cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()


def query_one(sql, params=()):
    with get_cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchone()


def execute(sql, params=()):
    with get_cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.rowcount


@contextmanager
def transaction():
    """Everything inside the block is committed together, or rolled back on any error."""
    connection = get_db()
    connection.start_transaction()
    try:
        yield
        connection.commit()
    except Exception:
        connection.rollback()
        raise


# ---------------------------------------------------------------- users

def email_taken(email):
    """Email must be unique across managers and trainees (Part A, schema decision 2)."""
    row = query_one(
        "SELECT 1 FROM Managers WHERE Email = %s UNION SELECT 1 FROM Trainees WHERE Email = %s",
        (email, email),
    )
    return row is not None


def user_id_taken(user_id):
    row = query_one(
        "SELECT 1 FROM Managers WHERE UserID = %s UNION SELECT 1 FROM Trainees WHERE UserID = %s",
        (user_id, user_id),
    )
    return row is not None


def add_trainee(user_id, full_name, phone, birth_date, email, password_hash,
                city, street, house_number, health_signed):
    """Registers a new trainee. Raises RuleError if the email or ID is already used."""
    with transaction():
        if email_taken(email):
            raise RuleError("כתובת הדוא״ל כבר רשומה במערכת.")
        if user_id_taken(user_id):
            raise RuleError("תעודת הזהות כבר רשומה במערכת.")
        try:
            execute(
                """
                INSERT INTO Trainees (UserID, FullName, Phone, BirthDate, Email, PasswordHash,
                                      City, Street, HouseNumber, RegisteredOn, HealthSigned, IsApproved)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, CURDATE(), %s, FALSE)
                """,
                (user_id, full_name, phone, birth_date, email, password_hash,
                 city, street, house_number, health_signed),
            )
        except IntegrityError as error:
            # The same form was sent twice at the same moment, so both passed the checks above.
            if error.errno == errorcode.ER_DUP_ENTRY:
                raise RuleError("תעודת הזהות או כתובת הדוא״ל כבר רשומות במערכת.")
            raise


def add_manager(user_id, full_name, phone, birth_date, email, password_hash):
    """Used only by create_manager.py: managers do not register through the site."""
    with transaction():
        if email_taken(email):
            raise RuleError("כתובת הדוא״ל כבר רשומה במערכת.")
        if user_id_taken(user_id):
            raise RuleError("תעודת הזהות כבר רשומה במערכת.")
        execute(
            """
            INSERT INTO Managers (UserID, FullName, Phone, BirthDate, Email, PasswordHash)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (user_id, full_name, phone, birth_date, email, password_hash),
        )


def get_manager_by_email(email):
    return query_one("SELECT UserID, FullName, PasswordHash FROM Managers WHERE Email = %s", (email,))


def get_trainee_by_email(email):
    return query_one("SELECT UserID, FullName, PasswordHash FROM Trainees WHERE Email = %s", (email,))


def get_trainee(user_id):
    return query_one("SELECT * FROM Trainees WHERE UserID = %s", (user_id,))


def sign_health_declaration(user_id):
    execute("UPDATE Trainees SET HealthSigned = TRUE WHERE UserID = %s", (user_id,))


def get_pending_trainees():
    return query(
        """
        SELECT UserID, FullName, Email, Phone, City, RegisteredOn, HealthSigned
        FROM Trainees WHERE IsApproved = FALSE ORDER BY RegisteredOn, FullName
        """
    )


def approve_trainee(user_id):
    return execute("UPDATE Trainees SET IsApproved = TRUE WHERE UserID = %s AND IsApproved = FALSE", (user_id,))


def get_members():
    """All trainees, active or not, with their membership status for the manager."""
    return query(
        f"""
        SELECT T.UserID, T.FullName, T.Email, T.Phone, T.City, T.BirthDate, T.RegisteredOn,
               T.IsApproved, T.HealthSigned,
               (SELECT MAX({END_DATE})
                FROM MembershipPurchases AS P JOIN MembershipPlans AS M ON P.PlanName = M.PlanName
                WHERE P.TraineeID = T.UserID) AS LastEndDate,
               EXISTS (SELECT 1
                       FROM MembershipPurchases AS P JOIN MembershipPlans AS M ON P.PlanName = M.PlanName
                       WHERE P.TraineeID = T.UserID
                         AND P.StartDate <= CURDATE() AND {END_DATE} >= CURDATE()) AS HasPaidPeriod
        FROM Trainees AS T
        ORDER BY T.FullName
        """
    )


# ---------------------------------------------------------------- memberships

def get_plans():
    return query("SELECT PlanName, DurationMonths, CurrentPrice FROM MembershipPlans ORDER BY DurationMonths")


def update_plan_price(plan_name, price):
    """Changes only CurrentPrice. PaidAmount of past purchases is not touched."""
    return execute("UPDATE MembershipPlans SET CurrentPrice = %s WHERE PlanName = %s", (price, plan_name))


def get_purchases(trainee_id):
    return query(
        f"""
        SELECT P.PurchaseID, P.PlanName, P.PurchasedAt, P.StartDate, {END_DATE} AS EndDate, P.PaidAmount
        FROM MembershipPurchases AS P JOIN MembershipPlans AS M ON P.PlanName = M.PlanName
        WHERE P.TraineeID = %s
        ORDER BY P.StartDate DESC
        """,
        (trainee_id,),
    )


def get_current_period(trainee_id):
    """The purchase that covers today, or None."""
    return query_one(
        f"""
        SELECT P.PlanName, P.StartDate, {END_DATE} AS EndDate
        FROM MembershipPurchases AS P JOIN MembershipPlans AS M ON P.PlanName = M.PlanName
        WHERE P.TraineeID = %s AND P.StartDate <= CURDATE() AND {END_DATE} >= CURDATE()
        ORDER BY P.StartDate LIMIT 1
        """,
        (trainee_id,),
    )


def get_last_end_date(trainee_id):
    row = query_one(
        f"""
        SELECT MAX({END_DATE}) AS LastEnd
        FROM MembershipPurchases AS P JOIN MembershipPlans AS M ON P.PlanName = M.PlanName
        WHERE P.TraineeID = %s
        """,
        (trainee_id,),
    )
    return row["LastEnd"]


def has_valid_membership(trainee_id):
    """Valid = approved, health declaration signed, and a paid period that covers today."""
    row = query_one(
        f"""
        SELECT 1
        FROM Trainees AS T
             JOIN MembershipPurchases AS P ON P.TraineeID = T.UserID
             JOIN MembershipPlans AS M ON P.PlanName = M.PlanName
        WHERE T.UserID = %s AND T.IsApproved = TRUE AND T.HealthSigned = TRUE
          AND P.StartDate <= CURDATE() AND {END_DATE} >= CURDATE()
        LIMIT 1
        """,
        (trainee_id,),
    )
    return row is not None


def check_membership_now(trainee_id):
    """Raises RuleError with the exact reason when the membership is not valid at this moment."""
    if has_valid_membership(trainee_id):
        return
    trainee = get_trainee(trainee_id)
    if trainee is None or not trainee["IsApproved"]:
        raise RuleError("הרישום שלך עדיין ממתין לאישור מנהל.")
    if not trainee["HealthSigned"]:
        raise RuleError("המנוי אינו בתוקף, כי הצהרת הבריאות עדיין לא נחתמה.")
    raise RuleError("אין לך מנוי בתוקף. יש לרכוש מנוי.")


def check_membership_covers(trainee_id, workout_date):
    """A paid period must also cover the workout date, including a period bought in advance."""
    covered = query_one(
        f"""
        SELECT 1
        FROM MembershipPurchases AS P JOIN MembershipPlans AS M ON P.PlanName = M.PlanName
        WHERE P.TraineeID = %s AND P.StartDate <= %s AND {END_DATE} >= %s
        LIMIT 1
        """,
        (trainee_id, workout_date, workout_date),
    )
    if covered is None:
        raise RuleError("תוקף המנוי שלך מסתיים לפני תאריך האימון.")


def purchase_membership(trainee_id, plan_name):
    """Buys a plan. It starts today, or the day after the last period the trainee bought.

    Returns (start_date, paid_amount). The price is read from the table, never from the form.
    """
    with transaction():
        # Lock the trainee row so two purchases at the same moment get consecutive periods.
        trainee = query_one("SELECT IsApproved FROM Trainees WHERE UserID = %s FOR UPDATE", (trainee_id,))
        if trainee is None or not trainee["IsApproved"]:
            raise RuleError("ניתן לרכוש מנוי רק לאחר אישור מנהל.")
        plan = query_one("SELECT CurrentPrice FROM MembershipPlans WHERE PlanName = %s", (plan_name,))
        if plan is None:
            raise RuleError("מסלול המנוי לא נמצא.")
        start = query_one(
            f"""
            SELECT GREATEST(CURDATE(), COALESCE(DATE_ADD(MAX({END_DATE}), INTERVAL 1 DAY), CURDATE()))
                   AS StartDate
            FROM MembershipPurchases AS P JOIN MembershipPlans AS M ON P.PlanName = M.PlanName
            WHERE P.TraineeID = %s
            """,
            (trainee_id,),
        )["StartDate"]
        execute(
            """
            INSERT INTO MembershipPurchases (TraineeID, PlanName, PurchasedAt, StartDate, PaidAmount)
            VALUES (%s, %s, NOW(), %s, %s)
            """,
            (trainee_id, plan_name, start, plan["CurrentPrice"]),
        )
        return start, plan["CurrentPrice"]


# ---------------------------------------------------------------- coaches and types

def get_coaches():
    return query(
        """
        SELECT C.CoachID, C.FullName, C.Phone, C.BirthDate, C.RemovedAt,
               (SELECT COUNT(*) FROM Workouts AS W JOIN FixedSlots AS F ON W.SlotID = F.SlotID
                WHERE W.CoachID = C.CoachID AND TIMESTAMP(W.WorkoutDate, F.StartTime) > NOW()) AS FutureWorkouts
        FROM Coaches AS C
        ORDER BY C.RemovedAt IS NOT NULL, C.FullName
        """
    )


def get_active_coaches():
    return query("SELECT CoachID, FullName FROM Coaches WHERE RemovedAt IS NULL ORDER BY FullName")


def add_coach(coach_id, full_name, phone, birth_date):
    with transaction():
        if query_one("SELECT 1 FROM Coaches WHERE CoachID = %s", (coach_id,)):
            raise RuleError("קיים כבר מאמן עם תעודת הזהות הזאת.")
        execute(
            "INSERT INTO Coaches (CoachID, FullName, Phone, BirthDate, RemovedAt) VALUES (%s, %s, %s, %s, NULL)",
            (coach_id, full_name, phone, birth_date),
        )


def remove_coach(coach_id):
    """Removal is an UPDATE of RemovedAt, never a DELETE: past workouts stay for the reports.

    Workouts the coach is already assigned to stay as planned (requirements).
    """
    if execute("UPDATE Coaches SET RemovedAt = NOW() WHERE CoachID = %s AND RemovedAt IS NULL", (coach_id,)) == 0:
        raise RuleError("המאמן לא נמצא או שכבר הוסר.")


def get_types():
    return query(
        """
        SELECT T.TypeID, T.Name, T.Difficulty, T.Capacity, T.CurrentPrice,
               (SELECT COUNT(*) FROM CoachCertifications AS CC JOIN Coaches AS C ON CC.CoachID = C.CoachID
                WHERE CC.TypeID = T.TypeID AND C.RemovedAt IS NULL) AS ActiveCoaches
        FROM SpecialWorkoutTypes AS T
        ORDER BY T.Name, T.Difficulty
        """
    )


def add_type(name, difficulty, capacity, price):
    execute(
        "INSERT INTO SpecialWorkoutTypes (Name, Difficulty, Capacity, CurrentPrice) VALUES (%s, %s, %s, %s)",
        (name, difficulty, capacity, price),
    )


def update_type(type_id, name, difficulty, capacity, price):
    """Updates a type. Capacity may shrink only if no future workout of the type
    already has more active registrations than the new capacity (Part A, assumption 5)."""
    with transaction():
        if query_one("SELECT 1 FROM SpecialWorkoutTypes WHERE TypeID = %s FOR UPDATE", (type_id,)) is None:
            raise RuleError("סוג האימון לא נמצא.")
        row = query_one(
            """
            SELECT MAX(X.N) AS MaxRegs
            FROM (SELECT COUNT(R.TraineeID) AS N
                  FROM Workouts AS W
                       JOIN FixedSlots AS F ON W.SlotID = F.SlotID
                       LEFT JOIN Registrations AS R ON W.SlotID = R.SlotID
                            AND W.WorkoutDate = R.WorkoutDate AND R.CancelledAt IS NULL
                  WHERE W.TypeID = %s AND TIMESTAMP(W.WorkoutDate, F.StartTime) > NOW()
                  GROUP BY W.SlotID, W.WorkoutDate) AS X
            """,
            (type_id,),
        )
        if row["MaxRegs"] is not None and row["MaxRegs"] > capacity:
            raise RuleError(
                f"לא ניתן להקטין את הקיבולת ל-{capacity}: באימון עתידי מסוג זה רשומים כבר {row['MaxRegs']} מתאמנים."
            )
        execute(
            """
            UPDATE SpecialWorkoutTypes SET Name = %s, Difficulty = %s, Capacity = %s, CurrentPrice = %s
            WHERE TypeID = %s
            """,
            (name, difficulty, capacity, price, type_id),
        )


def get_certifications():
    return query(
        """
        SELECT CC.CoachID, CC.TypeID, T.Name, T.Difficulty
        FROM CoachCertifications AS CC JOIN SpecialWorkoutTypes AS T ON CC.TypeID = T.TypeID
        ORDER BY T.Name
        """
    )


def add_certification(coach_id, type_id):
    with transaction():
        coach = query_one("SELECT RemovedAt FROM Coaches WHERE CoachID = %s", (coach_id,))
        if coach is None or coach["RemovedAt"] is not None:
            raise RuleError("ניתן להוסיף הסמכה רק למאמן פעיל.")
        if query_one("SELECT 1 FROM SpecialWorkoutTypes WHERE TypeID = %s", (type_id,)) is None:
            raise RuleError("סוג האימון לא נמצא.")
        if query_one("SELECT 1 FROM CoachCertifications WHERE CoachID = %s AND TypeID = %s", (coach_id, type_id)):
            raise RuleError("המאמן כבר מוסמך לסוג הזה.")
        execute("INSERT INTO CoachCertifications (CoachID, TypeID) VALUES (%s, %s)", (coach_id, type_id))


def remove_certification(coach_id, type_id):
    """Not allowed while the coach is assigned to a future workout of that type."""
    with transaction():
        future = query_one(
            """
            SELECT COUNT(*) AS N
            FROM Workouts AS W JOIN FixedSlots AS F ON W.SlotID = F.SlotID
            WHERE W.CoachID = %s AND W.TypeID = %s AND TIMESTAMP(W.WorkoutDate, F.StartTime) > NOW()
            """,
            (coach_id, type_id),
        )["N"]
        if future > 0:
            raise RuleError(
                f"המאמן משובץ ל-{future} אימונים עתידיים מסוג זה. יש להחליף תחילה את המאמן באימונים האלה."
            )
        if execute("DELETE FROM CoachCertifications WHERE CoachID = %s AND TypeID = %s", (coach_id, type_id)) == 0:
            raise RuleError("ההסמכה לא נמצאה.")


def get_certified_pairs():
    """Every (special type, active certified coach) pair, for choosing a coach for a special workout."""
    return query(
        """
        SELECT T.TypeID, T.Name, T.Difficulty, C.CoachID, C.FullName
        FROM CoachCertifications AS CC
             JOIN Coaches AS C ON CC.CoachID = C.CoachID
             JOIN SpecialWorkoutTypes AS T ON CC.TypeID = T.TypeID
        WHERE C.RemovedAt IS NULL
        ORDER BY T.Name, T.Difficulty, C.FullName
        """
    )


# ---------------------------------------------------------------- workouts

# One row per workout, with its free places. Free places = capacity - active registrations
# (20 for a regular workout, the type's Capacity for a special one).
WORKOUT_SELECT = f"""
SELECT W.SlotID, W.WorkoutDate, F.StartTime, ADDTIME(F.StartTime, '01:00:00') AS EndTime,
       F.SlotKind, W.CoachID, C.FullName AS CoachName, C.RemovedAt AS CoachRemovedAt,
       W.TypeID, T.Name AS TypeName, T.Difficulty, T.CurrentPrice,
       CASE WHEN F.SlotKind = 'SPECIAL' THEN T.Capacity ELSE {REGULAR_CAPACITY} END AS Capacity,
       COUNT(R.TraineeID) AS ActiveRegs,
       CASE WHEN F.SlotKind = 'SPECIAL' THEN T.Capacity ELSE {REGULAR_CAPACITY} END
           - COUNT(R.TraineeID) AS FreePlaces,
       TIMESTAMP(W.WorkoutDate, F.StartTime) > NOW() AS IsFuture
FROM Workouts AS W
     JOIN FixedSlots AS F ON W.SlotID = F.SlotID
     JOIN Coaches AS C ON W.CoachID = C.CoachID
     LEFT JOIN SpecialWorkoutTypes AS T ON W.TypeID = T.TypeID
     LEFT JOIN Registrations AS R ON W.SlotID = R.SlotID
          AND W.WorkoutDate = R.WorkoutDate AND R.CancelledAt IS NULL
"""
WORKOUT_GROUP = """
GROUP BY W.SlotID, W.WorkoutDate, F.StartTime, F.SlotKind, W.CoachID, C.FullName, C.RemovedAt,
         W.TypeID, T.Name, T.Difficulty, T.CurrentPrice, T.Capacity
"""


def get_window_workouts():
    """Workouts that have not started and start within the next 14 days (what trainees see)."""
    return query(
        WORKOUT_SELECT
        + f"""
        WHERE TIMESTAMP(W.WorkoutDate, F.StartTime) > NOW()
          AND TIMESTAMP(W.WorkoutDate, F.StartTime) <= DATE_ADD(NOW(), INTERVAL {WINDOW_DAYS} DAY)
        """
        + WORKOUT_GROUP
        + " ORDER BY W.WorkoutDate, F.StartTime"
    )


def get_workouts_between(from_date, to_date):
    """All workouts in a date range, for the manager's schedule view."""
    return query(
        WORKOUT_SELECT + " WHERE W.WorkoutDate BETWEEN %s AND %s " + WORKOUT_GROUP
        + " ORDER BY W.WorkoutDate, F.StartTime",
        (from_date, to_date),
    )


def get_workout(slot_id, workout_date):
    return query_one(
        WORKOUT_SELECT + " WHERE W.SlotID = %s AND W.WorkoutDate = %s " + WORKOUT_GROUP,
        (slot_id, workout_date),
    )


def get_free_slots(workout_date):
    """Fixed slots on the weekday of the date that have no workout yet and have not started.
    In MySQL DAYOFWEEK returns 1 for Sunday, exactly like Weekday in our schema."""
    return query(
        """
        SELECT F.SlotID, F.SlotKind, F.StartTime
        FROM FixedSlots AS F
        WHERE F.Weekday = DAYOFWEEK(%s)
          AND TIMESTAMP(%s, F.StartTime) > NOW()
          AND NOT EXISTS (SELECT 1 FROM Workouts AS W WHERE W.SlotID = F.SlotID AND W.WorkoutDate = %s)
        ORDER BY F.StartTime, F.SlotKind
        """,
        (workout_date, workout_date, workout_date),
    )


def get_free_slots_between(from_date, to_date):
    """The fixed slots on every date in the range that have no workout yet and have not started."""
    return query(
        """
        WITH RECURSIVE Days AS (
            SELECT CAST(%s AS DATE) AS WorkoutDate
            UNION ALL
            SELECT DATE_ADD(WorkoutDate, INTERVAL 1 DAY) FROM Days WHERE WorkoutDate < %s
        )
        SELECT D.WorkoutDate, F.SlotID, F.SlotKind, F.StartTime, ADDTIME(F.StartTime, '01:00:00') AS EndTime
        FROM Days AS D JOIN FixedSlots AS F ON F.Weekday = DAYOFWEEK(D.WorkoutDate)
        WHERE TIMESTAMP(D.WorkoutDate, F.StartTime) > NOW()
          AND NOT EXISTS (SELECT 1 FROM Workouts AS W
                          WHERE W.SlotID = F.SlotID AND W.WorkoutDate = D.WorkoutDate)
        ORDER BY D.WorkoutDate, F.StartTime
        """,
        (from_date, to_date),
    )


def _check_coach_for_workout(coach_id, slot_kind, type_id):
    """Coach must be active; for a special workout also certified for the type."""
    coach = query_one("SELECT RemovedAt FROM Coaches WHERE CoachID = %s", (coach_id,))
    if coach is None or coach["RemovedAt"] is not None:
        raise RuleError("ניתן לשבץ רק מאמן פעיל.")
    if slot_kind == "SPECIAL":
        if type_id is None:
            raise RuleError("באימון מיוחד יש לבחור סוג אימון.")
        if query_one("SELECT 1 FROM CoachCertifications WHERE CoachID = %s AND TypeID = %s", (coach_id, type_id)) is None:
            raise RuleError("המאמן אינו מוסמך לסוג האימון שנבחר.")


def schedule_workout(slot_id, workout_date, coach_id, type_id, manager_id):
    """Creates a workout in a fixed slot on a future date."""
    with transaction():
        slot = query_one(
            """
            SELECT SlotKind, Weekday = DAYOFWEEK(%s) AS DayMatches, TIMESTAMP(%s, StartTime) > NOW() AS IsFuture
            FROM FixedSlots WHERE SlotID = %s
            """,
            (workout_date, workout_date, slot_id),
        )
        if slot is None:
            raise RuleError("המועד הקבוע לא נמצא.")
        if not slot["DayMatches"]:
            raise RuleError("היום בשבוע של התאריך אינו מתאים למועד הקבוע.")
        if not slot["IsFuture"]:
            raise RuleError("ניתן לקבוע אימון רק למועד עתידי.")
        if slot["SlotKind"] == "REGULAR":
            type_id = None
        _check_coach_for_workout(coach_id, slot["SlotKind"], type_id)
        try:
            execute(
                """
                INSERT INTO Workouts (SlotID, WorkoutDate, CoachID, ManagerID, TypeID)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (slot_id, workout_date, coach_id, manager_id, type_id),
            )
        except IntegrityError as error:
            if error.errno == errorcode.ER_DUP_ENTRY:
                raise RuleError("כבר נקבע אימון במועד הזה בתאריך הזה.")
            raise


def update_workout(slot_id, workout_date, coach_id, type_id, manager_id):
    """Changes the coach and/or the special type of a future workout.

    ManagerID becomes the manager who made the change. Registrations stay.
    The special type may change only while the workout has no active registrations.
    """
    with transaction():
        workout = query_one(
            """
            SELECT W.TypeID, W.CoachID, F.SlotKind, TIMESTAMP(W.WorkoutDate, F.StartTime) > NOW() AS IsFuture
            FROM Workouts AS W JOIN FixedSlots AS F ON W.SlotID = F.SlotID
            WHERE W.SlotID = %s AND W.WorkoutDate = %s
            FOR UPDATE
            """,
            (slot_id, workout_date),
        )
        if workout is None:
            raise RuleError("האימון לא נמצא.")
        if not workout["IsFuture"]:
            raise RuleError("ניתן לערוך רק אימון שטרם התחיל.")
        if workout["SlotKind"] == "REGULAR":
            type_id = None
        elif type_id != workout["TypeID"]:
            active = query_one(
                """
                SELECT COUNT(*) AS N FROM Registrations
                WHERE SlotID = %s AND WorkoutDate = %s AND CancelledAt IS NULL
                """,
                (slot_id, workout_date),
            )["N"]
            if active > 0:
                raise RuleError("לא ניתן לשנות את סוג האימון כי יש לו הרשמות פעילות.")
        if coach_id == workout["CoachID"] and type_id == workout["TypeID"]:
            raise RuleError("לא בוצע שינוי.")
        _check_coach_for_workout(coach_id, workout["SlotKind"], type_id)
        execute(
            "UPDATE Workouts SET CoachID = %s, TypeID = %s, ManagerID = %s WHERE SlotID = %s AND WorkoutDate = %s",
            (coach_id, type_id, manager_id, slot_id, workout_date),
        )


# ---------------------------------------------------------------- registrations

def get_trainee_registration_status(trainee_id):
    """{(SlotID, WorkoutDate): 'active' or 'cancelled'} for all of the trainee's registrations."""
    rows = query("SELECT SlotID, WorkoutDate, CancelledAt FROM Registrations WHERE TraineeID = %s", (trainee_id,))
    return {(r["SlotID"], r["WorkoutDate"]): ("cancelled" if r["CancelledAt"] else "active") for r in rows}


def get_free_specials_used(trainee_id):
    """{(year, month): active special registrations that did not cost money}, by the workout's month."""
    rows = query(
        """
        SELECT YEAR(R.WorkoutDate) AS Y, MONTH(R.WorkoutDate) AS M, COUNT(*) AS N
        FROM Registrations AS R JOIN FixedSlots AS F ON R.SlotID = F.SlotID
        WHERE R.TraineeID = %s AND R.CancelledAt IS NULL AND F.SlotKind = 'SPECIAL' AND R.PaidAmount = 0
        GROUP BY YEAR(R.WorkoutDate), MONTH(R.WorkoutDate)
        """,
        (trainee_id,),
    )
    return {(r["Y"], r["M"]): r["N"] for r in rows}


def get_my_registrations(trainee_id):
    return query(
        """
        SELECT R.SlotID, R.WorkoutDate, F.StartTime, ADDTIME(F.StartTime, '01:00:00') AS EndTime,
               F.SlotKind, T.Name AS TypeName, C.FullName AS CoachName,
               R.RegisteredAt, R.CancelledAt, R.PaidAmount,
               TIMESTAMP(R.WorkoutDate, F.StartTime) > NOW() AS IsFuture
        FROM Registrations AS R
             JOIN Workouts AS W ON R.SlotID = W.SlotID AND R.WorkoutDate = W.WorkoutDate
             JOIN FixedSlots AS F ON R.SlotID = F.SlotID
             JOIN Coaches AS C ON W.CoachID = C.CoachID
             LEFT JOIN SpecialWorkoutTypes AS T ON W.TypeID = T.TypeID
        WHERE R.TraineeID = %s
        ORDER BY R.WorkoutDate DESC, F.StartTime DESC
        """,
        (trainee_id,),
    )


def check_booking_time(slot_id, workout_date):
    """The workout has not started, and it starts within the next 14 days."""
    timing = query_one(
        f"""
        SELECT TIMESTAMP(%s, StartTime) > NOW() AS NotStarted,
               TIMESTAMP(%s, StartTime) <= DATE_ADD(NOW(), INTERVAL {WINDOW_DAYS} DAY) AS InWindow
        FROM FixedSlots WHERE SlotID = %s
        """,
        (workout_date, workout_date, slot_id),
    )
    if not timing["NotStarted"]:
        raise RuleError("האימון כבר התחיל, ולכן לא ניתן להירשם אליו.")
    if not timing["InWindow"]:
        raise RuleError(f"ניתן להירשם רק לאימונים שמתחילים ב-{WINDOW_DAYS} הימים הקרובים.")


def check_not_registered_before(trainee_id, slot_id, workout_date):
    """No earlier row for this workout, even a cancelled one."""
    previous = query_one(
        "SELECT CancelledAt FROM Registrations WHERE TraineeID = %s AND SlotID = %s AND WorkoutDate = %s",
        (trainee_id, slot_id, workout_date),
    )
    if previous is None:
        return
    if previous["CancelledAt"] is None:
        raise RuleError("כבר נרשמת לאימון הזה.")
    raise RuleError("ביטלת את ההרשמה לאימון הזה, ולכן לא ניתן להירשם אליו שוב.")


def count_regular_in_week(trainee_id, workout_date):
    """Active regular registrations in the workout's week (Sunday-Saturday)."""
    return query_one(
        """
        SELECT COUNT(*) AS N
        FROM Registrations AS R JOIN FixedSlots AS F ON R.SlotID = F.SlotID
        WHERE R.TraineeID = %s AND R.CancelledAt IS NULL AND F.SlotKind = 'REGULAR'
          AND R.WorkoutDate BETWEEN DATE_SUB(%s, INTERVAL DAYOFWEEK(%s) - 1 DAY)
                                AND DATE_ADD(%s, INTERVAL 7 - DAYOFWEEK(%s) DAY)
        """,
        (trainee_id, workout_date, workout_date, workout_date, workout_date),
    )["N"]


def count_free_special_in_month(trainee_id, workout_date):
    """Active special registrations without payment in the workout's calendar month."""
    return query_one(
        """
        SELECT COUNT(*) AS N
        FROM Registrations AS R JOIN FixedSlots AS F ON R.SlotID = F.SlotID
        WHERE R.TraineeID = %s AND R.CancelledAt IS NULL AND F.SlotKind = 'SPECIAL'
          AND R.PaidAmount = 0
          AND YEAR(R.WorkoutDate) = YEAR(%s) AND MONTH(R.WorkoutDate) = MONTH(%s)
        """,
        (trainee_id, workout_date, workout_date),
    )["N"]


def lock_for_booking(trainee_id, slot_id, workout_date):
    """Makes bookings that could affect each other wait in line until the transaction ends.

    Trainee row: one trainee cannot pass a quota with two bookings at the same moment.
    Workout row: two trainees cannot both take the last place.
    """
    query_one("SELECT 1 FROM Trainees WHERE UserID = %s FOR UPDATE", (trainee_id,))
    workout = query_one(
        "SELECT 1 FROM Workouts WHERE SlotID = %s AND WorkoutDate = %s FOR UPDATE",
        (slot_id, workout_date),
    )
    if workout is None:
        raise RuleError("האימון לא נמצא.")


def book_workout(trainee_id, slot_id, workout_date, confirmed_price=None):
    """Registers a trainee to a workout. All checks run in one transaction with the INSERT.

    Returns {"needs_confirmation": True, "price": p, "workout": w} when a paid special
    registration must first be confirmed, or {"needs_confirmation": False, "paid": p} after
    the registration is saved. Raises RuleError when a rule is broken.

    confirmed_price is the price the trainee saw on the confirmation page. It is only
    compared with the price in the table; the amount saved always comes from the table.
    """
    with transaction():
        lock_for_booking(trainee_id, slot_id, workout_date)
        check_membership_now(trainee_id)
        check_booking_time(slot_id, workout_date)
        check_membership_covers(trainee_id, workout_date)
        check_not_registered_before(trainee_id, slot_id, workout_date)

        workout = get_workout(slot_id, workout_date)
        if workout["FreePlaces"] <= 0:
            raise RuleError("האימון מלא.")

        price = 0
        if workout["SlotKind"] == "REGULAR":
            if count_regular_in_week(trainee_id, workout_date) >= WEEKLY_REGULAR_LIMIT:
                raise RuleError(
                    f"כבר יש לך {WEEKLY_REGULAR_LIMIT} הרשמות פעילות לאימונים רגילים בשבוע הזה (ראשון עד שבת)."
                )
        elif count_free_special_in_month(trainee_id, workout_date) >= FREE_SPECIAL_PER_MONTH:
            price = workout["CurrentPrice"]
            # Ask again if the trainee did not confirm, or confirmed a price that has since changed.
            if confirmed_price is None or confirmed_price != price:
                return {"needs_confirmation": True, "price": price, "workout": workout}

        execute(
            """
            INSERT INTO Registrations (TraineeID, SlotID, WorkoutDate, RegisteredAt, CancelledAt, PaidAmount)
            VALUES (%s, %s, %s, NOW(), NULL, %s)
            """,
            (trainee_id, slot_id, workout_date, price),
        )
        return {"needs_confirmation": False, "paid": price}


def cancel_registration(trainee_id, slot_id, workout_date):
    """Cancelling is an UPDATE of CancelledAt, allowed only before the workout starts
    and while the membership is valid. Payments are not refunded."""
    with transaction():
        registration = query_one(
            """
            SELECT R.CancelledAt, TIMESTAMP(R.WorkoutDate, F.StartTime) > NOW() AS IsFuture
            FROM Registrations AS R JOIN FixedSlots AS F ON R.SlotID = F.SlotID
            WHERE R.TraineeID = %s AND R.SlotID = %s AND R.WorkoutDate = %s
            FOR UPDATE
            """,
            (trainee_id, slot_id, workout_date),
        )
        if registration is None:
            raise RuleError("ההרשמה לא נמצאה.")
        if registration["CancelledAt"] is not None:
            raise RuleError("ההרשמה הזאת כבר בוטלה.")
        if not registration["IsFuture"]:
            raise RuleError("האימון כבר התחיל, ולכן לא ניתן לבטל את ההרשמה.")
        if not has_valid_membership(trainee_id):
            raise RuleError("ביטול אפשרי רק כשהמנוי בתוקף.")
        execute(
            "UPDATE Registrations SET CancelledAt = NOW() WHERE TraineeID = %s AND SlotID = %s AND WorkoutDate = %s",
            (trainee_id, slot_id, workout_date),
        )


# ---------------------------------------------------------------- reports

def report_snapshot():
    """Report 1: the studio right now."""
    return query_one(
        f"""
        SELECT
          (SELECT COUNT(*) FROM Trainees) AS TotalTrainees,
          (SELECT COUNT(*) FROM Trainees WHERE IsApproved = FALSE) AS Pending,
          (SELECT COUNT(*) FROM Trainees AS T
           WHERE T.IsApproved = TRUE AND T.HealthSigned = TRUE
             AND EXISTS (SELECT 1 FROM MembershipPurchases AS P
                         JOIN MembershipPlans AS M ON P.PlanName = M.PlanName
                         WHERE P.TraineeID = T.UserID
                           AND P.StartDate <= CURDATE() AND {END_DATE} >= CURDATE())) AS Active,
          (SELECT COUNT(*) FROM Registrations WHERE CancelledAt IS NULL) AS ActiveRegs,
          (SELECT COUNT(*) FROM Registrations WHERE CancelledAt IS NOT NULL) AS CancelledRegs,
          (SELECT COUNT(*) FROM Registrations
           WHERE CancelledAt IS NULL AND WorkoutDate >= CURDATE()) AS UpcomingRegs,
          (SELECT COUNT(*) FROM Coaches WHERE RemovedAt IS NULL) AS ActiveCoaches,
          (SELECT COUNT(*) FROM Workouts AS W JOIN FixedSlots AS F ON W.SlotID = F.SlotID
           WHERE TIMESTAMP(W.WorkoutDate, F.StartTime) > NOW()) AS FutureWorkouts
        """
    )


def report_income_by_month():
    """Report 2: membership income by purchase month, and extra special-workout payments
    by registration month (paid amounts are not refunded on cancellation, so all count)."""
    return query(
        """
        SELECT X.Y AS Year, X.M AS Month,
               SUM(X.MembershipIncome) AS MembershipIncome,
               SUM(X.SpecialIncome) AS SpecialIncome,
               SUM(X.MembershipIncome) + SUM(X.SpecialIncome) AS TotalIncome,
               SUM(X.Purchases) AS Purchases,
               SUM(X.PaidRegs) AS PaidRegs
        FROM (SELECT YEAR(PurchasedAt) AS Y, MONTH(PurchasedAt) AS M,
                     PaidAmount AS MembershipIncome, 0 AS SpecialIncome, 1 AS Purchases, 0 AS PaidRegs
              FROM MembershipPurchases
              UNION ALL
              SELECT YEAR(RegisteredAt), MONTH(RegisteredAt), 0, PaidAmount, 0, 1
              FROM Registrations WHERE PaidAmount > 0) AS X
        GROUP BY X.Y, X.M
        ORDER BY X.Y, X.M
        """
    )


def report_occupancy_by_slot():
    """Report 3: Part A report 1 - workouts held and average active participants per fixed slot."""
    return query(
        """
        SELECT F.Weekday, F.StartTime, F.SlotKind,
               COUNT(*) AS WorkoutsHeld,
               AVG(P.NumParticipants) AS AvgParticipants
        FROM FixedSlots AS F JOIN
             (SELECT W.SlotID, W.WorkoutDate, COUNT(R.TraineeID) AS NumParticipants
              FROM Workouts AS W LEFT JOIN Registrations AS R
                   ON W.SlotID = R.SlotID
                  AND W.WorkoutDate = R.WorkoutDate
                  AND R.CancelledAt IS NULL
              WHERE W.WorkoutDate < CURDATE()
              GROUP BY W.SlotID, W.WorkoutDate) AS P
             ON F.SlotID = P.SlotID
        GROUP BY F.SlotID, F.Weekday, F.StartTime, F.SlotKind
        ORDER BY AvgParticipants DESC
        """
    )


def report_registrations_by_week():
    """Report 4: active and cancelled registrations per week (by workout date)."""
    return query(
        """
        SELECT DATE_SUB(R.WorkoutDate, INTERVAL DAYOFWEEK(R.WorkoutDate) - 1 DAY) AS WeekStart,
               SUM(CASE WHEN R.CancelledAt IS NULL THEN 1 ELSE 0 END) AS ActiveRegs,
               SUM(CASE WHEN R.CancelledAt IS NOT NULL THEN 1 ELSE 0 END) AS CancelledRegs,
               SUM(CASE WHEN F.SlotKind = 'SPECIAL' AND R.CancelledAt IS NULL THEN 1 ELSE 0 END) AS SpecialRegs
        FROM Registrations AS R JOIN FixedSlots AS F ON R.SlotID = F.SlotID
        GROUP BY WeekStart
        ORDER BY WeekStart
        """
    )


def report_coach_activity():
    """Report 5: Part A report 3 - workouts each coach actually gave, regular vs special."""
    return query(
        """
        SELECT C.CoachID, C.FullName, C.RemovedAt,
               SUM(CASE WHEN P.TypeID IS NULL THEN 1 ELSE 0 END) AS RegularWorkouts,
               SUM(CASE WHEN P.TypeID IS NULL THEN P.NumParticipants ELSE 0 END) AS RegularRegs,
               SUM(CASE WHEN P.TypeID IS NOT NULL THEN 1 ELSE 0 END) AS SpecialWorkouts,
               SUM(CASE WHEN P.TypeID IS NOT NULL THEN P.NumParticipants ELSE 0 END) AS SpecialRegs,
               COUNT(*) AS TotalWorkouts
        FROM Coaches AS C JOIN
             (SELECT W.SlotID, W.WorkoutDate, W.CoachID, W.TypeID,
                     COUNT(R.TraineeID) AS NumParticipants
              FROM Workouts AS W LEFT JOIN Registrations AS R
                   ON W.SlotID = R.SlotID
                  AND W.WorkoutDate = R.WorkoutDate
                  AND R.CancelledAt IS NULL
              WHERE W.WorkoutDate < CURDATE()
              GROUP BY W.SlotID, W.WorkoutDate, W.CoachID, W.TypeID) AS P
             ON C.CoachID = P.CoachID
        GROUP BY C.CoachID, C.FullName, C.RemovedAt
        ORDER BY TotalWorkouts DESC
        """
    )
