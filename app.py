from flask import Flask, render_template, request, redirect, url_for, session
from supabase import create_client
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, date, time, timedelta
import os


# ============================================================
# LOAD ENVIRONMENT VARIABLES
# ============================================================

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    raise ValueError(
        "Supabase URL or key is missing from .env file."
    )


# ============================================================
# SUPABASE
# ============================================================

supabase = create_client(
    SUPABASE_URL,
    SUPABASE_KEY
)


# ============================================================
# FLASK
# ============================================================

app = Flask(__name__)

app.secret_key = "kpr-smart-booking-secret-key"


# ============================================================
# HOME
# ============================================================

@app.route("/")
def home():
    return render_template("index.html")


# ============================================================
# ======================= STUDENT =============================
# ============================================================


# ============================================================
# STUDENT LOGIN
# ============================================================

@app.route("/student", methods=["GET", "POST"])
def student():

    if request.method == "POST":

        college_email = request.form.get(
            "college_email", ""
        ).strip()

        password = request.form.get(
            "password", ""
        )

        response = (
            supabase
            .table("students")
            .select("*")
            .eq("college_email", college_email)
            .execute()
        )

        students = response.data or []

        if not students:
            return "Invalid college email or password."

        student_data = students[0]

        password_hash = student_data.get(
            "password_hash"
        )

        if not password_hash:
            return "Student account password is not configured."

        if not check_password_hash(
            password_hash,
            password
        ):
            return "Invalid college email or password."

        session["student_id"] = student_data["id"]

        session["student_email"] = (
            student_data["college_email"]
        )

        return redirect(
            url_for("student_dashboard")
        )

    return render_template("student.html")


# ============================================================
# STUDENT REGISTER
# ============================================================

@app.route(
    "/student/register",
    methods=["GET", "POST"]
)
def student_register():

    if request.method == "POST":

        college_email = request.form.get(
            "college_email", ""
        ).strip()

        password = request.form.get(
            "password", ""
        )

        confirm_password = request.form.get(
            "confirm_password", ""
        )

        if not college_email:
            return "College email is required."

        if not password:
            return "Password is required."

        if password != confirm_password:
            return "Passwords do not match."

        # Check existing account

        response = (
            supabase
            .table("students")
            .select("id")
            .eq(
                "college_email",
                college_email
            )
            .execute()
        )

        if response.data:
            return (
                "An account with this "
                "college email already exists."
            )

        # Create password hash

        password_hash = generate_password_hash(
            password
        )

        # Create student

        new_student = {
            "college_email": college_email,
            "password_hash": password_hash,
            "current_trip_id": None
        }

        insert_response = (
            supabase
            .table("students")
            .insert(new_student)
            .execute()
        )

        if not insert_response.data:
            return "Unable to create account."

        return redirect(
            url_for("student")
        )

    return render_template(
        "student_register.html"
    )


# ============================================================
# STUDENT DASHBOARD
# ============================================================

@app.route("/student/dashboard")
def student_dashboard():

    if "student_id" not in session:
        return redirect(
            url_for("student")
        )

    student_id = session["student_id"]

    # --------------------------------------------------------
    # GET STUDENT
    # --------------------------------------------------------

    student_response = (
        supabase
        .table("students")
        .select("*")
        .eq("id", student_id)
        .execute()
    )

    if not student_response.data:

        session.clear()

        return redirect(
            url_for("student")
        )

    student_data = student_response.data[0]

    current_trip_id = student_data.get(
        "current_trip_id"
    )

    current_trip = None

    # --------------------------------------------------------
    # GET CURRENT TRIP
    # --------------------------------------------------------

    if current_trip_id:

        trip_response = (
            supabase
            .table("trips")
            .select("*")
            .eq("id", current_trip_id)
            .execute()
        )

        if trip_response.data:

            current_trip = trip_response.data[0]

            driver_id = current_trip.get(
                "driver_id"
            )

            # Driver details are shown only
            # after driver accepts the trip.

            if driver_id:

                driver_response = (
                    supabase
                    .table("drivers")
                    .select(
                        "name, phone, auto_number"
                    )
                    .eq("id", driver_id)
                    .execute()
                )

                if driver_response.data:

                    current_trip["driver"] = (
                        driver_response.data[0]
                    )

    # --------------------------------------------------------
    # GET ALL TRIPS
    # --------------------------------------------------------

    trips_response = (
        supabase
        .table("trips")
        .select("*")
        .order("slot_time")
        .execute()
    )

    all_trips = trips_response.data or []

    # --------------------------------------------------------
    # AVAILABLE TRIPS
    # Show every trip with seats remaining, even if a driver
    # has already accepted it. Hide only trips that are full.
    # --------------------------------------------------------

    available_trips = []

    for trip in all_trips:

        try:
            members_count = int(
                trip.get("members_count", 0)
            )
        except (TypeError, ValueError):
            members_count = 0

        # Hide trips only when all 8 seats are occupied.
        if members_count >= 8:
            continue

        # Don't show the student's own current trip.
        if (
            current_trip_id is not None
            and str(trip.get("id")) == str(current_trip_id)
        ):
            continue

        # Get accepted driver's details for available-trip cards.
        # Driver details are shown only after a driver accepts.
        # The HTML template expects these fields inside trip["driver"].
        trip["driver"] = None
        driver_id = trip.get("driver_id")

        if driver_id is not None and str(driver_id).strip() != "":
            driver_response = (
                supabase
                .table("drivers")
                .select("name, phone, auto_number")
                .eq("id", driver_id)
                .execute()
            )

            if driver_response.data:
                trip["driver"] = driver_response.data[0]

        available_trips.append(trip)

    return render_template(
        "student_dashboard.html",
        student=student_data,
        current_trip=current_trip,
        available_trips=available_trips
    )


# ============================================================
# CREATE TRIP SLOT
# ============================================================

@app.route(
    "/student/create-slot",
    methods=["GET", "POST"]
)
def create_slot():

    if "student_id" not in session:
        return redirect(
            url_for("student")
        )

    if request.method == "POST":

        slot_time = request.form.get(
            "slot_time", ""
        ).strip()

        student_id = session["student_id"]

        if not slot_time:
            return "Please select a time slot."

        # ----------------------------------------------------
        # GET STUDENT
        # ----------------------------------------------------

        student_response = (
            supabase
            .table("students")
            .select("*")
            .eq("id", student_id)
            .execute()
        )

        if not student_response.data:
            return "Student not found."

        student_data = student_response.data[0]

        # ----------------------------------------------------
        # CHECK EXISTING TRIP
        # ----------------------------------------------------

        if student_data.get(
            "current_trip_id"
        ):

            return (
                "You already have a trip. "
                "Please cancel your current trip "
                "before creating another one."
            )

        # ----------------------------------------------------
        # CREATE TRIP
        # ----------------------------------------------------

        new_trip = {
            "slot_time": slot_time,
            "members_count": 1,
            "status": "pending",
            "driver_id": None
        }

        trip_response = (
            supabase
            .table("trips")
            .insert(new_trip)
            .execute()
        )

        if not trip_response.data:
            return "Unable to create slot."

        trip = trip_response.data[0]

        # ----------------------------------------------------
        # CONNECT STUDENT TO TRIP
        # ----------------------------------------------------

        student_update = (
            supabase
            .table("students")
            .update({
                "current_trip_id": trip["id"]
            })
            .eq("id", student_id)
            .execute()
        )

        if not student_update.data:
            return (
                "Trip created but student "
                "could not be connected."
            )

        return redirect(
            url_for("student_dashboard")
        )

    return render_template(
        "create_slot.html"
    )


# ============================================================
# JOIN TRIP
# ============================================================

@app.route(
    "/student/join-trip/<int:trip_id>",
    methods=["POST"]
)
def join_trip(trip_id):

    if "student_id" not in session:
        return redirect(
            url_for("student")
        )

    student_id = session["student_id"]

    # --------------------------------------------------------
    # GET STUDENT
    # --------------------------------------------------------

    student_response = (
        supabase
        .table("students")
        .select("*")
        .eq("id", student_id)
        .execute()
    )

    if not student_response.data:
        return "Student not found."

    student_data = student_response.data[0]

    # --------------------------------------------------------
    # STUDENT ALREADY HAS TRIP
    # --------------------------------------------------------

    if student_data.get(
        "current_trip_id"
    ):

        return (
            "You already have a trip."
        )

    # --------------------------------------------------------
    # GET TRIP
    # --------------------------------------------------------

    trip_response = (
        supabase
        .table("trips")
        .select("*")
        .eq("id", trip_id)
        .execute()
    )

    if not trip_response.data:
        return "Trip not found."

    trip = trip_response.data[0]

    # --------------------------------------------------------
    # CHECK CAPACITY
    # --------------------------------------------------------

    try:
        members_count = int(
            trip.get(
                "members_count",
                0
            )
        )
    except (TypeError, ValueError):
        members_count = 0

    if members_count >= 8:
        return "This trip is full."

    # --------------------------------------------------------
    # UPDATE MEMBER COUNT
    # --------------------------------------------------------

    new_count = members_count + 1

    trip_update = (
        supabase
        .table("trips")
        .update({
            "members_count": new_count
        })
        .eq("id", trip_id)
        .execute()
    )

    if not trip_update.data:
        return "Unable to join this trip."

    # --------------------------------------------------------
    # CONNECT STUDENT
    # --------------------------------------------------------

    student_update = (
        supabase
        .table("students")
        .update({
            "current_trip_id": trip_id
        })
        .eq("id", student_id)
        .execute()
    )

    if not student_update.data:
        return (
            "Trip joined but student "
            "could not be updated."
        )

    return redirect(
        url_for("student_dashboard")
    )


# ============================================================
# CANCEL TRIP
# ============================================================

@app.route(
    "/student/cancel-trip/<int:trip_id>",
    methods=["POST"]
)
def cancel_trip(trip_id):

    if "student_id" not in session:
        return redirect(
            url_for("student")
        )

    student_id = session["student_id"]

    # --------------------------------------------------------
    # GET STUDENT
    # --------------------------------------------------------

    student_response = (
        supabase
        .table("students")
        .select("*")
        .eq("id", student_id)
        .execute()
    )

    if not student_response.data:
        return "Student not found."

    student_data = student_response.data[0]

    # --------------------------------------------------------
    # CHECK CURRENT TRIP
    # --------------------------------------------------------

    if student_data.get(
        "current_trip_id"
    ) != trip_id:

        return (
            "You are not a member "
            "of this trip."
        )

    # --------------------------------------------------------
    # GET TRIP
    # --------------------------------------------------------

    trip_response = (
        supabase
        .table("trips")
        .select("*")
        .eq("id", trip_id)
        .execute()
    )

    if not trip_response.data:
        return "Trip not found."

    trip = trip_response.data[0]

    slot_time_value = trip.get(
        "slot_time"
    )

    if not slot_time_value:
        return "Trip time is missing."

    # --------------------------------------------------------
    # PARSE SUPABASE TIME FIELD
    #
    # Your slot_time column is PostgreSQL TIME,
    # for example:
    #
    # 02:15:00
    #
    # Therefore we must NOT use:
    #
    # datetime.fromisoformat("02:15:00")
    #
    # --------------------------------------------------------

    try:

        if isinstance(
            slot_time_value,
            time
        ):

            trip_time_only = (
                slot_time_value
            )

        else:

            time_string = str(
                slot_time_value
            ).strip()

            # Remove timezone if present

            if "+" in time_string:
                time_string = (
                    time_string.split("+")[0]
                )

            if "Z" in time_string:
                time_string = (
                    time_string.replace(
                        "Z",
                        ""
                    )
                )

            trip_time_only = (
                time.fromisoformat(
                    time_string
                )
            )

    except ValueError:

        return (
            "Invalid trip time format: "
            + str(slot_time_value)
        )

    # --------------------------------------------------------
    # COMBINE TODAY + TRIP TIME
    # --------------------------------------------------------

    trip_datetime = datetime.combine(
        date.today(),
        trip_time_only
    )

    current_datetime = datetime.now()

    # --------------------------------------------------------
    # 15 MINUTE CANCELLATION DEADLINE
    # --------------------------------------------------------

    cancellation_deadline = (
        trip_datetime -
        timedelta(minutes=15)
    )

    # --------------------------------------------------------
    # HANDLE TIME PASSED
    #
    # If the slot time has already passed today,
    # cancellation is not allowed.
    # --------------------------------------------------------

    if current_datetime >= cancellation_deadline:

        return """
        <!DOCTYPE html>
        <html>
        <head>
            <title>Cancellation Not Allowed</title>
        </head>

        <body
            style="
                font-family: Arial;
                text-align: center;
                padding: 60px;
            "
        >

            <h2>
                Cancellation Not Allowed
            </h2>

            <p>
                You can cancel a trip only
                before 15 minutes of the
                trip time.
            </p>

            <br>

            <a href="/student/dashboard">
                Back to Student Dashboard
            </a>

        </body>
        </html>
        """

    # --------------------------------------------------------
    # MEMBER COUNT
    # --------------------------------------------------------

    try:

        current_members = int(
            trip.get(
                "members_count",
                0
            )
        )

    except (TypeError, ValueError):

        current_members = 0

    if current_members <= 0:
        return (
            "This trip has no members."
        )

    new_members_count = (
        current_members - 1
    )

    # --------------------------------------------------------
    # UPDATE TRIP
    # --------------------------------------------------------

    trip_update = {
        "members_count":
            new_members_count
    }

    # If the last student leaves,
    # remove driver assignment.

    if new_members_count == 0:

        trip_update["driver_id"] = None
        trip_update["status"] = "pending"

    trip_update_response = (
        supabase
        .table("trips")
        .update(trip_update)
        .eq("id", trip_id)
        .execute()
    )

    if not trip_update_response.data:
        return "Unable to update trip."

    # --------------------------------------------------------
    # REMOVE STUDENT FROM TRIP
    # --------------------------------------------------------

    student_update_response = (
        supabase
        .table("students")
        .update({
            "current_trip_id": None
        })
        .eq("id", student_id)
        .execute()
    )

    if not student_update_response.data:
        return (
            "Unable to remove student "
            "from trip."
        )

    return redirect(
        url_for("student_dashboard")
    )


# ============================================================
# ========================= ADMIN =============================
# ============================================================


# ============================================================
# ADMIN LOGIN
# ============================================================

@app.route(
    "/admin",
    methods=["GET", "POST"]
)
def admin():

    if request.method == "POST":

        email = request.form.get(
            "email", ""
        ).strip()

        password = request.form.get(
            "password", ""
        )

        response = (
            supabase
            .table("admins")
            .select("*")
            .eq("email", email)
            .execute()
        )

        admins = response.data or []

        if not admins:
            return (
                "Invalid admin email "
                "or password."
            )

        admin_data = admins[0]

        password_hash = admin_data.get(
            "password_hash"
        )

        if not password_hash:
            return (
                "Admin password is not configured."
            )

        if not check_password_hash(
            password_hash,
            password
        ):
            return (
                "Invalid admin email "
                "or password."
            )

        session["admin_id"] = (
            admin_data["id"]
        )

        session["admin_email"] = (
            admin_data["email"]
        )

        return redirect(
            url_for("admin_dashboard")
        )

    return render_template(
        "admin.html"
    )


# ============================================================
# ADMIN DASHBOARD
# ============================================================

@app.route("/admin/dashboard")
def admin_dashboard():

    if "admin_id" not in session:
        return redirect(
            url_for("admin")
        )

    # --------------------------------------------------------
    # STUDENTS
    # --------------------------------------------------------

    students_response = (
        supabase
        .table("students")
        .select("id")
        .execute()
    )

    students = (
        students_response.data or []
    )

    # --------------------------------------------------------
    # DRIVERS
    # --------------------------------------------------------

    drivers_response = (
        supabase
        .table("drivers")
        .select("*")
        .order("id")
        .execute()
    )

    drivers = (
        drivers_response.data or []
    )

    # --------------------------------------------------------
    # TRIPS
    # --------------------------------------------------------

    trips_response = (
        supabase
        .table("trips")
        .select("id")
        .execute()
    )

    trips = (
        trips_response.data or []
    )

    return render_template(
        "admin_dashboard.html",

        admin_email=session[
            "admin_email"
        ],

        student_count=len(
            students
        ),

        driver_count=len(
            drivers
        ),

        trip_count=len(
            trips
        ),

        drivers=drivers
    )


# ============================================================
# ADMIN ADD DRIVER
# ============================================================

@app.route(
    "/admin/add-driver",
    methods=["POST"]
)
def add_driver():

    if "admin_id" not in session:
        return redirect(
            url_for("admin")
        )

    name = request.form.get(
        "name", ""
    ).strip()

    phone = request.form.get(
        "phone", ""
    ).strip()

    auto_number = request.form.get(
        "auto_number", ""
    ).strip()

    password = request.form.get(
        "password", ""
    )

    if not name:
        return "Driver name is required."

    if not phone:
        return "Driver phone number is required."

    if not auto_number:
        return "Auto number is required."

    if not password:
        return "Driver password is required."

    # --------------------------------------------------------
    # CHECK DUPLICATE DRIVER
    # --------------------------------------------------------

    existing_driver = (
        supabase
        .table("drivers")
        .select("id")
        .eq("phone", phone)
        .execute()
    )

    if existing_driver.data:

        return (
            "A driver with this "
            "phone number already exists."
        )

    # --------------------------------------------------------
    # HASH PASSWORD
    # --------------------------------------------------------

    password_hash = (
        generate_password_hash(
            password
        )
    )

    # --------------------------------------------------------
    # CREATE DRIVER
    # --------------------------------------------------------

    new_driver = {

        "name": name,

        "phone": phone,

        "auto_number": auto_number,

        "password_hash":
            password_hash
    }

    response = (
        supabase
        .table("drivers")
        .insert(new_driver)
        .execute()
    )

    if not response.data:
        return "Unable to add driver."

    return redirect(
        url_for("admin_dashboard")
    )


# ============================================================
# ========================= DRIVER ============================
# ============================================================


# ============================================================
# DRIVER LOGIN
# ============================================================

@app.route(
    "/driver",
    methods=["GET", "POST"]
)
def driver():

    if request.method == "POST":

        phone = request.form.get(
            "phone", ""
        ).strip()

        password = request.form.get(
            "password", ""
        )

        response = (
            supabase
            .table("drivers")
            .select("*")
            .eq("phone", phone)
            .execute()
        )

        drivers = (
            response.data or []
        )

        if not drivers:

            return (
                "Invalid phone number "
                "or password."
            )

        driver_data = drivers[0]

        password_hash = (
            driver_data.get(
                "password_hash"
            )
        )

        if not password_hash:

            return (
                "Driver account is "
                "not configured yet."
            )

        if not check_password_hash(
            password_hash,
            password
        ):

            return (
                "Invalid phone number "
                "or password."
            )

        # Save driver login

        session["driver_id"] = (
            driver_data["id"]
        )

        session["driver_phone"] = (
            driver_data["phone"]
        )

        return redirect(
            url_for("driver_dashboard")
        )

    return render_template(
        "driver.html"
    )


# ============================================================
# DRIVER DASHBOARD
# ============================================================

@app.route("/driver/dashboard")
def driver_dashboard():

    # --------------------------------------------------------
    # CHECK LOGIN
    # --------------------------------------------------------

    if "driver_id" not in session:

        return redirect(
            url_for("driver")
        )

    driver_id = session[
        "driver_id"
    ]

    # --------------------------------------------------------
    # GET DRIVER
    # --------------------------------------------------------

    driver_response = (
        supabase
        .table("drivers")
        .select("*")
        .eq("id", driver_id)
        .execute()
    )

    if not driver_response.data:

        session.clear()

        return redirect(
            url_for("driver")
        )

    driver_data = (
        driver_response.data[0]
    )

    # --------------------------------------------------------
    # GET ALL TRIPS
    # --------------------------------------------------------

    trips_response = (
        supabase
        .table("trips")
        .select("*")
        .order("slot_time")
        .execute()
    )

    all_trips = (
        trips_response.data or []
    )

    # --------------------------------------------------------
    # AVAILABLE TRIPS
    
    # and trips already accepted by
    # another driver.
    # --------------------------------------------------------

    pending_trips = []

    for trip in all_trips:

        try:

            members_count = int(
                trip.get(
                    "members_count",
                    0
                )
            )

        except (
            TypeError,
            ValueError
        ):

            members_count = 0

        # Hide full trips

        if members_count >= 8:
            continue

        # Hide trips already accepted

        trip_driver_id = (
            trip.get("driver_id")
        )

        if (
            trip_driver_id is not None
            and str(
                trip_driver_id
            ).strip() != ""
        ):

            continue

        pending_trips.append(
            trip
        )

    # --------------------------------------------------------
    # DRIVER'S ACCEPTED TRIPS
    # --------------------------------------------------------

    accepted_response = (
        supabase
        .table("trips")
        .select("*")
        .eq(
            "driver_id",
            driver_id
        )
        .order("slot_time")
        .execute()
    )

    accepted_trips = (
        accepted_response.data or []
    )

    # --------------------------------------------------------
    # GET STUDENTS IN ACCEPTED TRIPS
    # --------------------------------------------------------

    for trip in accepted_trips:

        students_response = (
            supabase
            .table("students")
            .select(
                "college_email"
            )
            .eq(
                "current_trip_id",
                trip["id"]
            )
            .execute()
        )

        trip["students"] = (
            students_response.data
            or []
        )

    # --------------------------------------------------------
    # SHOW DASHBOARD
    # --------------------------------------------------------

    return render_template(
        "driver_dashboard.html",

        driver=driver_data,

        pending_trips=pending_trips,

        accepted_trips=accepted_trips
    )


# ============================================================
# DRIVER ACCEPT TRIP
# ============================================================

@app.route(
    "/driver/accept-trip/<int:trip_id>",
    methods=["POST"]
)
def accept_trip(trip_id):

    # --------------------------------------------------------
    # CHECK DRIVER LOGIN
    # --------------------------------------------------------

    if "driver_id" not in session:

        return redirect(
            url_for("driver")
        )

    driver_id = session[
        "driver_id"
    ]

    # --------------------------------------------------------
    # GET TRIP
    # --------------------------------------------------------

    trip_response = (
        supabase
        .table("trips")
        .select("*")
        .eq("id", trip_id)
        .execute()
    )

    if not trip_response.data:

        return "Trip not found."

    trip = trip_response.data[0]

    # --------------------------------------------------------
    # CHECK DRIVER
    # --------------------------------------------------------

    existing_driver_id = (
        trip.get("driver_id")
    )

    if (
        existing_driver_id is not None
        and str(
            existing_driver_id
        ).strip() != ""
    ):

        return (
            "This trip has already "
            "been accepted by another driver."
        )

    # --------------------------------------------------------
    # CHECK CAPACITY
    # --------------------------------------------------------

    try:

        members_count = int(
            trip.get(
                "members_count",
                0
            )
        )

    except (
        TypeError,
        ValueError
    ):

        members_count = 0

    if members_count >= 8:

        return (
            "This trip is full."
        )

    # --------------------------------------------------------
    # ACCEPT TRIP
    #
    # Status is updated to accepted,
    # but status is NOT used for
    # availability filtering.
    # --------------------------------------------------------

    update_response = (
        supabase
        .table("trips")
        .update({
            "driver_id": driver_id,
            "status": "accepted"
        })
        .eq("id", trip_id)
        .is_(
            "driver_id",
            "null"
        )
        .execute()
    )

    if not update_response.data:

        return """
        <!DOCTYPE html>

        <html>

        <head>
            <title>Unable to Accept Trip</title>
        </head>

        <body
            style="
                font-family: Arial;
                text-align: center;
                padding: 60px;
            "
        >

            <h2>
                Unable to Accept Trip
            </h2>

            <p>
                This trip may already have
                been accepted by another driver.
            </p>

            <br>

            <a href="/driver/dashboard">
                Back to Driver Dashboard
            </a>

        </body>

        </html>
        """

    return redirect(
        url_for("driver_dashboard")
    )


# ============================================================
# LOGOUT
# ============================================================

@app.route("/logout")
def logout():

    session.clear()

    return redirect(
        url_for("home")
    )


# ============================================================
# RUN APPLICATION
# ============================================================

if __name__ == "__main__":

    app.run(
        debug=True
    )