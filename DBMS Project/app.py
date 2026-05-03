import os
import subprocess
import sys
from functools import wraps
from pathlib import Path


def use_project_venv():
    """Relaunch with the project virtual environment when using global Python."""
    project_python = Path(__file__).resolve().parent / "venv" / "Scripts" / "python.exe"
    current_python = Path(sys.executable).resolve()
    if project_python.exists() and current_python != project_python.resolve():
        os.environ["PYTHONUNBUFFERED"] = "1"
        completed = subprocess.run(
            [str(project_python), str(Path(__file__).resolve()), *sys.argv[1:]],
            check=False,
        )
        sys.exit(completed.returncode)


use_project_venv()

from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from db_config import DatabaseConfigError, get_supabase_client


app = Flask(__name__)
app.secret_key = "event-management-secret-key"


# ---------------------------------------------------------------------------
# Supabase helper layer  –  replaces the old raw-SQL fetch_all / fetch_one /
# execute_query / execute_many functions with the Supabase REST API.
# ---------------------------------------------------------------------------

def supabase():
    """Shortcut that returns a ready-to-use Supabase client."""
    return get_supabase_client()


def get_database_error_message(error):
    """Return a student-friendly message for common Supabase setup errors."""
    if isinstance(error, DatabaseConfigError):
        return str(error)
    msg = str(error)
    if "Invalid API key" in msg or "apikey" in msg.lower():
        return (
            "Supabase API key is invalid. Check SUPABASE_ANON_KEY or "
            "SUPABASE_SERVICE_ROLE_KEY in your .env file."
        )
    if "FetchError" in msg or "ConnectionError" in msg or "connect" in msg.lower():
        return (
            "Cannot connect to Supabase. Check SUPABASE_URL in your .env file "
            "and make sure the Supabase project is running."
        )
    return f"Database error: {msg}"


@app.errorhandler(DatabaseConfigError)
def handle_database_error(error):
    message = get_database_error_message(error)
    return render_template("db_error.html", message=message), 500


def _is_supabase_error(error):
    """Check if an error originates from Supabase operations."""
    module = getattr(type(error), "__module__", "") or ""
    return (
        isinstance(error, DatabaseConfigError)
        or "supabase" in module.lower()
        or "postgrest" in module.lower()
        or "APIError" in type(error).__name__
    )


def is_blank(*values):
    """Check if any required form value is empty."""
    return any(not value or not value.strip() for value in values)


def current_user():
    """Return the logged-in user stored in the session."""
    if "user_id" not in session:
        return None
    return {
        "user_id": session["user_id"],
        "name": session["name"],
        "email": session["email"],
        "phone": session.get("phone", ""),
        "role": session["role"],
    }


@app.context_processor
def inject_user():
    user = current_user()
    if user and user["role"] == "admin":
        fallback_url = url_for("admin_dashboard")
    elif user:
        fallback_url = url_for("user_dashboard")
    else:
        fallback_url = url_for("login")
    return {
        "current_user": user,
        "back_url": request.referrer or fallback_url,
    }


def login_required(view_function):
    """Allow only logged-in users."""
    @wraps(view_function)
    def wrapped_view(*args, **kwargs):
        if not current_user():
            flash("Please login first.")
            return redirect(url_for("login"))
        return view_function(*args, **kwargs)
    return wrapped_view


def admin_required(view_function):
    """Allow only admin users."""
    @wraps(view_function)
    def wrapped_view(*args, **kwargs):
        user = current_user()
        if not user:
            flash("Please login first.")
            return redirect(url_for("login"))
        if user["role"] != "admin":
            flash("Admin access required.")
            return redirect(url_for("user_dashboard"))
        return view_function(*args, **kwargs)
    return wrapped_view


def save_user_to_session(user):
    session["user_id"] = user["user_id"]
    session["name"] = user["name"]
    session["email"] = user["email"]
    session["phone"] = user.get("phone") or ""
    session["role"] = user["role"]


# ===================================================================
#  ROUTES  –  Every SQL query has been replaced with Supabase calls
# ===================================================================

@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user():
        if session["role"] == "admin":
            return redirect(url_for("admin_dashboard"))
        return redirect(url_for("user_dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if is_blank(email, password):
            flash("Please enter email and password.")
            return redirect(url_for("login"))

        sb = supabase()
        result = sb.table("users").select("*").eq("email", email).execute()

        if not result.data:
            flash("Invalid email or password.")
            return redirect(url_for("login"))

        user = result.data[0]
        if not check_password_hash(user["password_hash"], password):
            flash("Invalid email or password.")
            return redirect(url_for("login"))

        save_user_to_session(user)
        flash("Login successful.")
        if user["role"] == "admin":
            return redirect(url_for("admin_dashboard"))
        return redirect(url_for("user_dashboard"))

    return render_template("login.html")


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if current_user():
        return redirect(url_for("index"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        role = request.form.get("role", "user")
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if is_blank(name, email, password, confirm_password):
            flash("Please fill all signup fields.")
            return redirect(url_for("signup"))
        if role not in ("admin", "user"):
            flash("Please select a valid account type.")
            return redirect(url_for("signup"))
        if password != confirm_password:
            flash("Passwords do not match.")
            return redirect(url_for("signup"))
        if len(password) < 4:
            flash("Password must be at least 4 characters.")
            return redirect(url_for("signup"))

        sb = supabase()
        existing = sb.table("users").select("user_id").eq("email", email).execute()
        if existing.data:
            flash("This email is already registered.")
            return redirect(url_for("signup"))

        sb.table("users").insert({
            "name": name,
            "email": email,
            "phone": phone,
            "password_hash": generate_password_hash(password),
            "role": role,
        }).execute()

        flash("Signup successful. Please login.")
        return redirect(url_for("login"))

    return render_template("signup.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.")
    return redirect(url_for("login"))


@app.route("/account/delete", methods=["POST"])
@login_required
def delete_account():
    user = current_user()
    sb = supabase()

    # Delete participant row (cascades to registrations & feedback via FK).
    sb.table("participants").delete().eq("email", user["email"]).execute()
    # Delete the user account.
    sb.table("users").delete().eq("user_id", user["user_id"]).execute()

    session.clear()
    flash("Account and related details deleted successfully.")
    return redirect(url_for("signup"))


@app.route("/")
@login_required
def index():
    if session["role"] == "admin":
        return redirect(url_for("admin_dashboard"))
    return redirect(url_for("user_dashboard"))


@app.route("/admin")
@admin_required
def admin_dashboard():
    sb = supabase()

    # Fetch all events.
    events_result = sb.table("events").select("*").order("event_date").execute()
    events = events_result.data or []

    # Enrich each event with registration and feedback counts.
    for event in events:
        eid = event["event_id"]

        reg_result = sb.table("registrations").select("registration_id", count="exact").eq("event_id", eid).execute()
        event["total_registrations"] = reg_result.count if reg_result.count is not None else 0

        fb_result = sb.table("feedback").select("feedback_id", count="exact").eq("event_id", eid).execute()
        event["total_feedback"] = fb_result.count if fb_result.count is not None else 0

    return render_template("admin_dashboard.html", events=events)


@app.route("/user")
@login_required
def user_dashboard():
    if session["role"] == "admin":
        return redirect(url_for("admin_dashboard"))

    sb = supabase()

    # All events.
    events_result = sb.table("events").select("*").order("event_date").execute()
    events = events_result.data or []

    # My registrations – join through participants to match the logged-in user.
    participant_result = sb.table("participants").select("participant_id").eq("email", session["email"]).execute()

    my_registrations = []
    if participant_result.data:
        pid = participant_result.data[0]["participant_id"]
        reg_result = (
            sb.table("registrations")
            .select("attendance_status, event_id, events(event_id, event_name, event_date, location)")
            .eq("participant_id", pid)
            .execute()
        )
        for r in (reg_result.data or []):
            ev = r.get("events") or {}
            my_registrations.append({
                "event_id": ev.get("event_id", r["event_id"]),
                "event_name": ev.get("event_name", ""),
                "event_date": ev.get("event_date", ""),
                "location": ev.get("location", ""),
                "attendance_status": r["attendance_status"],
            })

    return render_template(
        "user_dashboard.html",
        events=events,
        my_registrations=my_registrations,
    )


@app.route("/events/add", methods=["GET", "POST"])
@admin_required
def add_event():
    if request.method == "POST":
        name = request.form.get("event_name", "")
        event_date = request.form.get("event_date", "")
        location = request.form.get("location", "")
        description = request.form.get("description", "")

        if is_blank(name, event_date, location, description):
            flash("Please fill all event fields.")
            return redirect(url_for("add_event"))

        sb = supabase()
        sb.table("events").insert({
            "event_name": name,
            "event_date": event_date,
            "location": location,
            "description": description,
        }).execute()

        flash("Event added successfully.")
        return redirect(url_for("index"))

    return render_template("add_event.html")


@app.route("/events/<int:event_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_event(event_id):
    sb = supabase()

    event_result = sb.table("events").select("*").eq("event_id", event_id).execute()
    if not event_result.data:
        flash("Event not found.")
        return redirect(url_for("index"))
    event = event_result.data[0]

    if request.method == "POST":
        name = request.form.get("event_name", "")
        event_date = request.form.get("event_date", "")
        location = request.form.get("location", "")
        description = request.form.get("description", "")

        if is_blank(name, event_date, location, description):
            flash("Please fill all event fields.")
            return redirect(url_for("edit_event", event_id=event_id))

        sb.table("events").update({
            "event_name": name,
            "event_date": event_date,
            "location": location,
            "description": description,
        }).eq("event_id", event_id).execute()

        flash("Event updated successfully.")
        return redirect(url_for("event_detail", event_id=event_id))

    return render_template("edit_event.html", event=event)


@app.route("/events/<int:event_id>/delete", methods=["POST"])
@admin_required
def delete_event(event_id):
    sb = supabase()

    event_result = sb.table("events").select("event_id").eq("event_id", event_id).execute()
    if not event_result.data:
        flash("Event not found.")
        return redirect(url_for("index"))

    # Delete cascades to registrations, schedule, and feedback via FK.
    sb.table("events").delete().eq("event_id", event_id).execute()

    flash("Event deleted successfully.")
    return redirect(url_for("admin_dashboard"))


@app.route("/events/<int:event_id>")
@login_required
def event_detail(event_id):
    sb = supabase()

    # Event
    event_result = sb.table("events").select("*").eq("event_id", event_id).execute()
    if not event_result.data:
        flash("Event not found.")
        return redirect(url_for("index"))
    event = event_result.data[0]

    # Schedule
    schedule_result = (
        sb.table("schedule")
        .select("*")
        .eq("event_id", event_id)
        .order("activity_time")
        .execute()
    )
    schedules = schedule_result.data or []

    # Registrations with participant info (foreign key join).
    reg_result = (
        sb.table("registrations")
        .select("registration_id, attendance_status, participants(name, email, phone)")
        .eq("event_id", event_id)
        .execute()
    )
    registrations = []
    for r in (reg_result.data or []):
        p = r.get("participants") or {}
        registrations.append({
            "registration_id": r["registration_id"],
            "attendance_status": r["attendance_status"],
            "name": p.get("name", ""),
            "email": p.get("email", ""),
            "phone": p.get("phone", ""),
        })
    # Sort by name
    registrations.sort(key=lambda x: x["name"].lower())

    # Feedback with participant name.
    fb_result = (
        sb.table("feedback")
        .select("rating, comments, participants(name)")
        .eq("event_id", event_id)
        .order("feedback_id", desc=True)
        .execute()
    )
    feedbacks = []
    for f in (fb_result.data or []):
        p = f.get("participants") or {}
        feedbacks.append({
            "rating": f["rating"],
            "comments": f["comments"],
            "name": p.get("name", ""),
        })

    return render_template(
        "event_detail.html",
        event=event,
        schedules=schedules,
        registrations=registrations,
        feedbacks=feedbacks,
    )


@app.route("/events/<int:event_id>/register", methods=["GET", "POST"])
@login_required
def register(event_id):
    sb = supabase()

    event_result = sb.table("events").select("*").eq("event_id", event_id).execute()
    if not event_result.data:
        flash("Event not found.")
        return redirect(url_for("index"))
    event = event_result.data[0]

    if request.method == "POST":
        user = current_user()
        name = request.form.get("name", user["name"]).strip()
        email = request.form.get("email", user["email"]).strip().lower()
        phone = request.form.get("phone", user["phone"]).strip()

        if user["role"] != "admin":
            name = user["name"]
            email = user["email"]
            phone = user["phone"]

        if is_blank(name, email):
            flash("Please fill all required participant fields.")
            return redirect(url_for("register", event_id=event_id))

        # Reuse existing participant or create a new one.
        participant_result = (
            sb.table("participants").select("participant_id").eq("email", email).execute()
        )
        if participant_result.data:
            participant_id = participant_result.data[0]["participant_id"]
        else:
            new_participant = (
                sb.table("participants")
                .insert({"name": name, "email": email, "phone": phone})
                .execute()
            )
            participant_id = new_participant.data[0]["participant_id"]

        # Check for duplicate registration.
        dup_check = (
            sb.table("registrations")
            .select("registration_id")
            .eq("event_id", event_id)
            .eq("participant_id", participant_id)
            .execute()
        )
        if dup_check.data:
            flash("This participant is already registered for the event.")
        else:
            sb.table("registrations").insert({
                "event_id": event_id,
                "participant_id": participant_id,
            }).execute()
            flash("Participant registered successfully.")

        return redirect(url_for("event_detail", event_id=event_id))

    return render_template("register.html", event=event)


@app.route("/events/<int:event_id>/schedule/add", methods=["GET", "POST"])
@admin_required
def add_schedule(event_id):
    sb = supabase()

    event_result = sb.table("events").select("*").eq("event_id", event_id).execute()
    if not event_result.data:
        flash("Event not found.")
        return redirect(url_for("index"))
    event = event_result.data[0]

    if request.method == "POST":
        activity_name = request.form.get("activity_name", "")
        activity_time = request.form.get("activity_time", "")

        if is_blank(activity_name, activity_time):
            flash("Please fill all schedule fields.")
            return redirect(url_for("add_schedule", event_id=event_id))

        sb.table("schedule").insert({
            "event_id": event_id,
            "activity_name": activity_name,
            "activity_time": activity_time,
        }).execute()

        flash("Schedule activity added successfully.")
        return redirect(url_for("event_detail", event_id=event_id))

    return render_template("add_schedule.html", event=event)


@app.route("/events/<int:event_id>/attendance", methods=["GET", "POST"])
@admin_required
def attendance(event_id):
    sb = supabase()

    event_result = sb.table("events").select("*").eq("event_id", event_id).execute()
    if not event_result.data:
        flash("Event not found.")
        return redirect(url_for("index"))
    event = event_result.data[0]

    if request.method == "POST":
        # Fetch all registration IDs for this event.
        reg_result = (
            sb.table("registrations")
            .select("registration_id")
            .eq("event_id", event_id)
            .execute()
        )
        for reg in (reg_result.data or []):
            registration_id = reg["registration_id"]
            status = request.form.get(f"attendance_{registration_id}", "Absent")
            if status not in ("Present", "Absent"):
                status = "Absent"
            sb.table("registrations").update({
                "attendance_status": status,
            }).eq("registration_id", registration_id).execute()

        flash("Attendance updated successfully.")
        return redirect(url_for("event_detail", event_id=event_id))

    # GET – show the attendance form.
    reg_result = (
        sb.table("registrations")
        .select("registration_id, attendance_status, participants(name, email)")
        .eq("event_id", event_id)
        .execute()
    )
    registrations = []
    for r in (reg_result.data or []):
        p = r.get("participants") or {}
        registrations.append({
            "registration_id": r["registration_id"],
            "attendance_status": r["attendance_status"],
            "name": p.get("name", ""),
            "email": p.get("email", ""),
        })
    registrations.sort(key=lambda x: x["name"].lower())

    return render_template("attendance.html", event=event, registrations=registrations)


@app.route("/events/<int:event_id>/feedback", methods=["GET", "POST"])
@login_required
def feedback(event_id):
    sb = supabase()

    event_result = sb.table("events").select("*").eq("event_id", event_id).execute()
    if not event_result.data:
        flash("Event not found.")
        return redirect(url_for("index"))
    event = event_result.data[0]

    if request.method == "POST":
        email = request.form.get("email", session["email"]).strip().lower()
        rating = request.form.get("rating", "")
        comments = request.form.get("comments", "")

        if session["role"] != "admin":
            email = session["email"]

        if is_blank(email, rating, comments):
            flash("Please fill all feedback fields.")
            return redirect(url_for("feedback", event_id=event_id))

        # Find participant who is registered for this event.
        participant_result = sb.table("participants").select("participant_id").eq("email", email).execute()
        if not participant_result.data:
            flash("Only registered participants can submit feedback.")
            return redirect(url_for("feedback", event_id=event_id))

        pid = participant_result.data[0]["participant_id"]

        # Verify this participant is registered for this event.
        reg_check = (
            sb.table("registrations")
            .select("registration_id")
            .eq("event_id", event_id)
            .eq("participant_id", pid)
            .execute()
        )
        if not reg_check.data:
            flash("Only registered participants can submit feedback.")
            return redirect(url_for("feedback", event_id=event_id))

        try:
            rating_value = int(rating)
        except ValueError:
            flash("Rating must be a number between 1 and 5.")
            return redirect(url_for("feedback", event_id=event_id))

        if rating_value < 1 or rating_value > 5:
            flash("Rating must be between 1 and 5.")
            return redirect(url_for("feedback", event_id=event_id))

        sb.table("feedback").insert({
            "event_id": event_id,
            "participant_id": pid,
            "rating": rating_value,
            "comments": comments,
        }).execute()

        flash("Feedback submitted successfully.")
        return redirect(url_for("event_detail", event_id=event_id))

    return render_template("feedback.html", event=event)


@app.route("/reports")
@admin_required
def reports():
    sb = supabase()

    events_result = sb.table("events").select("event_id, event_name").order("event_name").execute()
    report_rows = []

    for ev in (events_result.data or []):
        eid = ev["event_id"]
        fb_result = sb.table("feedback").select("rating", count="exact").eq("event_id", eid).execute()
        total_feedback = fb_result.count if fb_result.count is not None else 0

        if total_feedback > 0 and fb_result.data:
            avg_rating = round(sum(f["rating"] for f in fb_result.data) / total_feedback, 2)
        else:
            avg_rating = None

        report_rows.append({
            "event_id": eid,
            "event_name": ev["event_name"],
            "total_feedback": total_feedback,
            "average_rating": avg_rating,
        })

    return render_template("reports.html", report_rows=report_rows)


if __name__ == "__main__":
    app.run(debug=True)
