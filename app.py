
import os
import re
import sqlite3
from datetime import datetime
from functools import wraps

from flask import Flask, jsonify, request, session
from werkzeug.security import generate_password_hash, check_password_hash

import pricing


# ==========================================
# APPLICATION CONFIGURATION
# ==========================================

APP_ENV = os.environ.get("APP_ENV", "development")
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-secret")
DATABASE_PATH = os.environ.get("DATABASE_PATH", "arena.db")

if APP_ENV == "production":
    if not os.environ.get("SECRET_KEY") or SECRET_KEY == "dev-only-secret":
        raise RuntimeError("SECRET_KEY must be set in production")

app = Flask(__name__)

app.config["SECRET_KEY"] = SECRET_KEY
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = APP_ENV == "production"


# ==========================================
# DATABASE
# ==========================================

def get_db():
    db = sqlite3.connect(DATABASE_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


SEED_PASSWORDS = {
    "nandhini@aadukalam.in": "Staff@2026",
    "arun@example.com": "Arun@2026",
    "divya@example.com": "Divya@2026",
    "farhan@example.com": "Farhan@2026",
}


def init_db():
    db = get_db()

    with open("schema.sql", "r", encoding="utf-8") as file:
        db.executescript(file.read())

    with open("seed.sql", "r", encoding="utf-8") as file:
        db.executescript(file.read())

    for email, password in SEED_PASSWORDS.items():
        password_hash = generate_password_hash(password)
        db.execute(
            "UPDATE users SET password_hash = ? WHERE email = ?",
            (password_hash, email)
        )

    db.commit()
    db.close()


if not os.path.exists(DATABASE_PATH):
    init_db()


# ==========================================
# COMMON HELPERS
# ==========================================

def get_request_data():
    if not request.is_json:
        return None

    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def valid_date(value):
    if not isinstance(value, str):
        return False

    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def get_current_user():
    user_id = session.get("user_id")

    if user_id is None:
        return None

    db = get_db()

    user = db.execute(
        "SELECT id, name, email, role FROM users WHERE id = ?",
        (user_id,)
    ).fetchone()

    db.close()
    return user


def user_response(user):
    return {
        "id": user["id"],
        "name": user["name"],
        "email": user["email"],
        "role": user["role"]
    }


def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        user = get_current_user()

        if user is None:
            return jsonify({"error": "Login required"}), 401

        return function(*args, **kwargs)

    return wrapper


def staff_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        user = get_current_user()

        if user is None:
            return jsonify({"error": "Login required"}), 401

        if user["role"] != "staff":
            return jsonify({"error": "Staff only"}), 403

        return function(*args, **kwargs)

    return wrapper


def get_booking(booking_id):
    db = get_db()

    booking = db.execute(
        """
        SELECT b.id, b.user_id, b.court_id,
               c.name AS court_name,
               b.play_date, b.start_hour, b.hours,
               b.amount, b.status
        FROM bookings AS b
        JOIN courts AS c ON b.court_id = c.id
        WHERE b.id = ?
        """,
        (booking_id,)
    ).fetchone()

    db.close()
    return booking


def booking_response(booking):
    return {
        "id": booking["id"],
        "user_id": booking["user_id"],
        "court_id": booking["court_id"],
        "court_name": booking["court_name"],
        "play_date": booking["play_date"],
        "start_hour": booking["start_hour"],
        "hours": booking["hours"],
        "amount": booking["amount"],
        "status": booking["status"]
    }


# ==========================================
# HOME PAGE
# ==========================================

@app.route("/", methods=["GET"])
def home():
    return app.send_static_file("index.html")


# ==========================================
# TASK 1 - HEALTH API
# ==========================================

@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({
        "status": "ok",
        "env": APP_ENV
    }), 200


# ==========================================
# TASK 1 - GET ALL ACTIVE COURTS
# ==========================================

@app.route("/api/courts", methods=["GET"])
def get_courts():
    sport = request.args.get("sport")
    db = get_db()

    if sport:
        rows = db.execute(
            """
            SELECT id, name, sport, price_per_hour
            FROM courts
            WHERE is_active = 1
            AND LOWER(sport) = LOWER(?)
            ORDER BY id
            """,
            (sport,)
        ).fetchall()
    else:
        rows = db.execute(
            """
            SELECT id, name, sport, price_per_hour
            FROM courts
            WHERE is_active = 1
            ORDER BY id
            """
        ).fetchall()

    db.close()
    courts = [dict(row) for row in rows]

    return jsonify({
        "count": len(courts),
        "courts": courts
    }), 200


# ==========================================
# TASK 1 - GET SINGLE COURT
# ==========================================

@app.route("/api/courts/<int:court_id>", methods=["GET"])
def get_court(court_id):
    db = get_db()

    court = db.execute(
        """
        SELECT id, name, sport, price_per_hour
        FROM courts
        WHERE id = ? AND is_active = 1
        """,
        (court_id,)
    ).fetchone()

    db.close()

    if court is None:
        return jsonify({"error": "Court not found"}), 404

    return jsonify(dict(court)), 200


# ==========================================
# TASK 1 - GET AVAILABLE SLOTS
# ==========================================

@app.route("/api/courts/<int:court_id>/slots", methods=["GET"])
def get_court_slots(court_id):
    play_date = request.args.get("date")

    if not valid_date(play_date):
        return jsonify({
            "error": "Validation failed",
            "details": {"date": "A valid date is required"}
        }), 400

    db = get_db()

    court = db.execute(
        "SELECT id FROM courts WHERE id = ? AND is_active = 1",
        (court_id,)
    ).fetchone()

    if court is None:
        db.close()
        return jsonify({"error": "Court not found"}), 404

    bookings = db.execute(
        """
        SELECT start_hour, hours
        FROM bookings
        WHERE court_id = ?
        AND play_date = ?
        AND status = 'booked'
        """,
        (court_id, play_date)
    ).fetchall()

    db.close()

    slots = []

    for hour in range(6, 22):
        available = not any(
            booking["start_hour"] <= hour <
            booking["start_hour"] + booking["hours"]
            for booking in bookings
        )

        slots.append({
            "hour": hour,
            "available": available
        })

    return jsonify({
        "date": play_date,
        "slots": slots
    }), 200


# ==========================================
# TASK 4 - GET PRICE QUOTE
# ==========================================

@app.route("/api/quote", methods=["GET"])
def get_quote():
    court_id_value = request.args.get("court_id")
    play_date = request.args.get("date")
    start_hour_value = request.args.get("start_hour")
    hours_value = request.args.get("hours")

    details = {}

    try:
        court_id = int(court_id_value)
        if court_id <= 0:
            raise ValueError
    except (TypeError, ValueError):
        details["court_id"] = "Court ID must be a positive number"

    if not valid_date(play_date):
        details["date"] = "A valid date is required"

    try:
        start_hour = int(start_hour_value)
        if start_hour < 6 or start_hour >= 22:
            raise ValueError
    except (TypeError, ValueError):
        details["start_hour"] = "Start hour must be between 6 and 21"

    try:
        hours = int(hours_value)
        if hours < 1 or hours > 3:
            raise ValueError
    except (TypeError, ValueError):
        details["hours"] = "Hours must be between 1 and 3"

    if details:
        return jsonify({
            "error": "Validation failed",
            "details": details
        }), 400

    slot_error = pricing.check_slot(start_hour, hours)

    if slot_error:
        return jsonify({
            "error": "Validation failed",
            "details": {"slot": slot_error}
        }), 400

    db = get_db()

    court = db.execute(
        """
        SELECT id, price_per_hour
        FROM courts
        WHERE id = ? AND is_active = 1
        """,
        (court_id,)
    ).fetchone()

    db.close()

    if court is None:
        return jsonify({"error": "Court not found"}), 404

    quote = pricing.quote(
        court["price_per_hour"],
        play_date,
        start_hour,
        hours
    )

    return jsonify({
        "court_id": court_id,
        "date": play_date,
        "start_hour": start_hour,
        "hours": hours,
        "lines": quote["lines"],
        "subtotal": quote["subtotal"],
        "gst": quote["gst"],
        "total": quote["total"]
    }), 200


# ==========================================
# TASK 2 - REGISTER
# ==========================================

@app.route("/api/auth/register", methods=["POST"])
def register():
    data = get_request_data()

    if data is None:
        return jsonify({"error": "Request body must be JSON"}), 400

    name = data.get("name")
    email = data.get("email")
    password = data.get("password")

    details = {}

    if not isinstance(name, str) or not 2 <= len(name.strip()) <= 60:
        details["name"] = "Name must be 2 to 60 characters"

    if (
        not isinstance(email, str)
        or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip())
    ):
        details["email"] = "A valid email is required"

    if (
        not isinstance(password, str)
        or len(password) < 8
        or not re.search(r"[A-Za-z]", password)
        or not re.search(r"\d", password)
    ):
        details["password"] = "Password must be 8+ characters with a letter and a digit"

    if details:
        return jsonify({
            "error": "Validation failed",
            "details": details
        }), 400

    name = name.strip()
    email = email.strip().lower()
    password_hash = generate_password_hash(password)

    db = get_db()

    existing = db.execute(
        "SELECT id FROM users WHERE email = ?",
        (email,)
    ).fetchone()

    if existing:
        db.close()
        return jsonify({"error": "Email already registered"}), 409

    cursor = db.execute(
        """
        INSERT INTO users (name, email, password_hash, role)
        VALUES (?, ?, ?, 'customer')
        """,
        (name, email, password_hash)
    )

    user_id = cursor.lastrowid
    db.commit()

    user = db.execute(
        "SELECT id, name, email, role FROM users WHERE id = ?",
        (user_id,)
    ).fetchone()

    db.close()

    session.clear()
    session["user_id"] = user_id

    return jsonify({"user": user_response(user)}), 201


# ==========================================
# TASK 2 - LOGIN
# ==========================================

@app.route("/api/auth/login", methods=["POST"])
def login():
    data = get_request_data()

    if data is None:
        return jsonify({"error": "Request body must be JSON"}), 400

    email = data.get("email")
    password = data.get("password")

    details = {}

    if not isinstance(email, str) or not email.strip():
        details["email"] = "Email is required"

    if not isinstance(password, str) or not password:
        details["password"] = "Password is required"

    if details:
        return jsonify({
            "error": "Validation failed",
            "details": details
        }), 400

    email = email.strip().lower()

    db = get_db()

    user = db.execute(
        "SELECT * FROM users WHERE email = ?",
        (email,)
    ).fetchone()

    db.close()

    if user is None or not check_password_hash(user["password_hash"], password):
        return jsonify({
            "error": "Invalid email or password"
        }), 401

    session.clear()
    session["user_id"] = user["id"]

    return jsonify({"user": user_response(user)}), 200


# ==========================================
# TASK 2 - LOGOUT
# ==========================================

@app.route("/api/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"status": "logged out"}), 200


# ==========================================
# TASK 2 - CURRENT USER
# ==========================================

@app.route("/api/auth/me", methods=["GET"])
@login_required
def me():
    user = get_current_user()
    return jsonify({"user": user_response(user)}), 200


# ==========================================
# TASK 2 - CREATE BOOKING
# ==========================================

@app.route("/api/bookings", methods=["POST"])
@login_required
def create_booking():
    data = get_request_data()

    if data is None:
        return jsonify({"error": "Request body must be JSON"}), 400

    court_id = data.get("court_id")
    play_date = data.get("date")
    start_hour = data.get("start_hour")
    hours = data.get("hours")

    details = {}

    if type(court_id) is not int or court_id <= 0:
        details["court_id"] = "Court ID must be a JSON number"

    if not valid_date(play_date):
        details["date"] = "A valid date is required"

    if type(start_hour) is not int:
        details["start_hour"] = "Start hour must be a JSON number"
    elif start_hour < 6 or start_hour >= 22:
        details["start_hour"] = "Start hour must be between 6 and 21"

    if type(hours) is not int:
        details["hours"] = "Hours must be a JSON number"
    elif hours < 1 or hours > 3:
        details["hours"] = "Hours must be between 1 and 3"

    if details:
        return jsonify({
            "error": "Validation failed",
            "details": details
        }), 400

    slot_error = pricing.check_slot(start_hour, hours)

    if slot_error:
        return jsonify({
            "error": "Validation failed",
            "details": {"slot": slot_error}
        }), 400

    db = get_db()

    court = db.execute(
        """
        SELECT id, name, price_per_hour
        FROM courts
        WHERE id = ? AND is_active = 1
        """,
        (court_id,)
    ).fetchone()

    if court is None:
        db.close()
        return jsonify({"error": "Court not found"}), 404

    overlap = db.execute(
        """
        SELECT id FROM bookings
        WHERE court_id = ?
        AND play_date = ?
        AND status = 'booked'
        AND start_hour < ?
        AND start_hour + hours > ?
        """,
        (court_id, play_date, start_hour + hours, start_hour)
    ).fetchone()

    if overlap:
        db.close()
        return jsonify({"error": "Slot already booked"}), 409

    # Server-side price calculation
    amount = pricing.quote(
        court["price_per_hour"],
        play_date,
        start_hour,
        hours
    )["total"]

    user = get_current_user()

    cursor = db.execute(
        """
        INSERT INTO bookings
        (user_id, court_id, play_date, start_hour, hours, amount, status)
        VALUES (?, ?, ?, ?, ?, ?, 'booked')
        """,
        (
            user["id"],
            court_id,
            play_date,
            start_hour,
            hours,
            amount
        )
    )

    booking_id = cursor.lastrowid
    db.commit()

    booking = db.execute(
        """
        SELECT b.id, b.user_id, b.court_id,
               c.name AS court_name,
               b.play_date, b.start_hour, b.hours,
               b.amount, b.status
        FROM bookings AS b
        JOIN courts AS c ON b.court_id = c.id
        WHERE b.id = ?
        """,
        (booking_id,)
    ).fetchone()

    db.close()

    return jsonify(booking_response(booking)), 201


# ==========================================
# TASK 2 - MY BOOKINGS
# ==========================================

@app.route("/api/bookings/mine", methods=["GET"])
@login_required
def my_bookings():
    user = get_current_user()

    db = get_db()

    rows = db.execute(
        """
        SELECT b.id, b.user_id, b.court_id,
               c.name AS court_name,
               b.play_date, b.start_hour, b.hours,
               b.amount, b.status
        FROM bookings AS b
        JOIN courts AS c ON b.court_id = c.id
        WHERE b.user_id = ?
        ORDER BY b.play_date, b.start_hour
        """,
        (user["id"],)
    ).fetchall()

    db.close()

    bookings = [booking_response(row) for row in rows]

    return jsonify({
        "count": len(bookings),
        "bookings": bookings
    }), 200


# ==========================================
# TASK 2 - CANCEL BOOKING
# ==========================================

@app.route("/api/bookings/<int:booking_id>/cancel", methods=["POST"])
@login_required
def cancel_booking(booking_id):
    user = get_current_user()

    db = get_db()

    booking = db.execute(
        "SELECT * FROM bookings WHERE id = ?",
        (booking_id,)
    ).fetchone()

    if booking is None:
        db.close()
        return jsonify({"error": "Booking not found"}), 404

    if booking["user_id"] != user["id"] and user["role"] != "staff":
        db.close()
        return jsonify({"error": "Not your booking"}), 403

    if booking["status"] == "cancelled":
        db.close()
        return jsonify({"error": "Booking already cancelled"}), 409

    db.execute(
        "UPDATE bookings SET status = 'cancelled' WHERE id = ?",
        (booking_id,)
    )

    db.commit()

    updated = db.execute(
        """
        SELECT b.id, b.user_id, b.court_id,
               c.name AS court_name,
               b.play_date, b.start_hour, b.hours,
               b.amount, b.status
        FROM bookings AS b
        JOIN courts AS c ON b.court_id = c.id
        WHERE b.id = ?
        """,
        (booking_id,)
    ).fetchone()

    db.close()

    return jsonify(booking_response(updated)), 200


# ==========================================
# TASK 2 - STAFF ADMIN BOOKINGS
# ==========================================

@app.route("/api/admin/bookings", methods=["GET"])
@staff_required
def admin_bookings():
    play_date = request.args.get("date")

    if not valid_date(play_date):
        return jsonify({
            "error": "Validation failed",
            "details": {"date": "A valid date is required"}
        }), 400

    db = get_db()

    rows = db.execute(
        """
        SELECT b.id, b.user_id, b.court_id,
               c.name AS court_name,
               u.name AS customer_name,
               b.play_date, b.start_hour, b.hours,
               b.amount, b.status
        FROM bookings AS b
        JOIN courts AS c ON b.court_id = c.id
        JOIN users AS u ON b.user_id = u.id
        WHERE b.play_date = ?
        ORDER BY b.court_id, b.start_hour
        """,
        (play_date,)
    ).fetchall()

    db.close()

    bookings = []

    for row in rows:
        item = booking_response(row)
        item["customer_name"] = row["customer_name"]
        bookings.append(item)

    return jsonify({
        "count": len(bookings),
        "bookings": bookings
    }), 200


# ==========================================
# GLOBAL ERROR HANDLERS
# ==========================================

@app.errorhandler(404)
def not_found(error):
    return jsonify({"error": "Not found"}), 404


@app.errorhandler(405)
def method_not_allowed(error):
    return jsonify({"error": "Method not allowed"}), 405


@app.errorhandler(500)
def internal_server_error(error):
    return jsonify({"error": "Internal server error"}), 500


# ==========================================
# RUN APPLICATION
# ==========================================

if __name__ == "__main__":
    app.run(debug=(APP_ENV != "production"))
