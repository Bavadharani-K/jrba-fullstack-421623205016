import os
import uuid

os.environ["DATABASE_PATH"] = "test_arena.db"

import pytest
import app as arena


@pytest.fixture
def client():
    arena.init_db()
    return arena.app.test_client()


def unique_email():
    return f"flow_{uuid.uuid4().hex[:10]}@example.com"


def register(client, name, email, password="TestPass123"):
    return client.post(
        "/api/auth/register",
        json={"name": name, "email": email, "password": password}
    )


def login(client, email, password="TestPass123"):
    return client.post(
        "/api/auth/login",
        json={"email": email, "password": password}
    )


def test_customer_booking_cancellation_flow(client):
    email = unique_email()

    # Register a new customer; registration also creates a login session.
    response = register(client, "Flow Customer", email)
    assert response.status_code == 201

    # Confirm the logged-in user.
    response = client.get("/api/auth/me")
    assert response.status_code == 200
    assert response.get_json()["user"]["email"] == email

    # Check available courts and slots.
    response = client.get("/api/courts")
    assert response.status_code == 200
    assert response.get_json()["count"] >= 1

    court_id = 1
    play_date = "2030-01-15"
    start_hour = 10

    response = client.get(
        f"/api/courts/{court_id}/slots?date={play_date}"
    )
    assert response.status_code == 200
    slot = next(
        item for item in response.get_json()["slots"]
        if item["hour"] == start_hour
    )
    assert slot["available"] is True

    # Create a booking.
    response = client.post(
        "/api/bookings",
        json={
            "court_id": court_id,
            "date": play_date,
            "start_hour": start_hour,
            "hours": 1
        }
    )
    assert response.status_code == 201
    booking_id = response.get_json()["id"]

    # The same slot must now be unavailable.
    response = client.get(
        f"/api/courts/{court_id}/slots?date={play_date}"
    )
    assert response.status_code == 200
    slot = next(
        item for item in response.get_json()["slots"]
        if item["hour"] == start_hour
    )
    assert slot["available"] is False

    # The booking must appear in My Bookings.
    response = client.get("/api/bookings/mine")
    assert response.status_code == 200
    assert any(
        item["id"] == booking_id
        for item in response.get_json()["bookings"]
    )

    # Cancel the booking.
    response = client.post(f"/api/bookings/{booking_id}/cancel")
    assert response.status_code == 200
    assert response.get_json()["status"] == "cancelled"

    # The cancelled slot must become available again.
    response = client.get(
        f"/api/courts/{court_id}/slots?date={play_date}"
    )
    assert response.status_code == 200
    slot = next(
        item for item in response.get_json()["slots"]
        if item["hour"] == start_hour
    )
    assert slot["available"] is True

    # Log out and verify protected My Bookings returns 401.
    response = client.post("/api/auth/logout")
    assert response.status_code == 200

    response = client.get("/api/bookings/mine")
    assert response.status_code == 401


def test_customer_cannot_cancel_another_customers_booking(client):
    owner_client = arena.app.test_client()
    other_client = arena.app.test_client()

    owner_email = unique_email()
    other_email = unique_email()

    # Register the booking owner and create a booking.
    response = register(owner_client, "Booking Owner", owner_email)
    assert response.status_code == 201

    response = owner_client.post(
        "/api/bookings",
        json={
            "court_id": 1,
            "date": "2030-01-16",
            "start_hour": 11,
            "hours": 1
        }
    )
    assert response.status_code == 201
    booking_id = response.get_json()["id"]

    # Register a different customer and attempt to cancel the owner's booking.
    response = register(other_client, "Other Customer", other_email)
    assert response.status_code == 201

    response = other_client.post(
        f"/api/bookings/{booking_id}/cancel"
    )
    assert response.status_code == 403
