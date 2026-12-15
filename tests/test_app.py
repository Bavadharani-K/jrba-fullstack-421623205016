
import os

os.environ["DATABASE_PATH"] = "test_arena.db"

import pytest
import app as arena
import pricing


@pytest.fixture
def client():
    arena.init_db()
    return arena.app.test_client()


def login(client, email, password):
    return client.post(
        "/api/auth/login",
        json={"email": email, "password": password}
    )


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"


def test_quote_weekday_morning():
    assert pricing.quote(400, "2026-12-14", 7, 1)["total"] == 472


def test_saturday_6pm_is_peak():
    assert pricing.hourly_rate(1200, "2026-12-12", 18) == 1600


def test_9pm_one_hour_booking_is_allowed():
    assert pricing.check_slot(21, 1) is None


def test_cricket_net_gst_rounds_half_up():
    result = pricing.quote(300, "2026-12-14", 19, 1)

    assert result["subtotal"] == 375
    assert result["gst"] == 68
    assert result["total"] == 443


def test_quote_saturday_peak_api(client):
    response = client.get(
        "/api/quote?court_id=1&date=2026-12-12&start_hour=18&hours=2"
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["subtotal"] == 3200
    assert data["gst"] == 576
    assert data["total"] == 3776


def test_quote_9pm_one_hour_api(client):
    response = client.get(
        "/api/quote?court_id=4&date=2026-12-15&start_hour=21&hours=1"
    )

    assert response.status_code == 200
    assert response.get_json()["total"] == 590


def test_quote_invalid_closing_time(client):
    response = client.get(
        "/api/quote?court_id=3&date=2026-12-14&start_hour=20&hours=3"
    )

    assert response.status_code == 400


def test_quote_unknown_court(client):
    response = client.get(
        "/api/quote?court_id=999&date=2026-12-14&start_hour=10&hours=1"
    )

    assert response.status_code == 404


def test_customer_login_success(client):
    response = login(client, "arun@example.com", "Arun@2026")

    assert response.status_code == 200


def test_my_bookings_requires_login(client):
    response = client.get("/api/bookings/mine")

    assert response.status_code == 401


def test_customer_cannot_access_admin_bookings(client):
    login(client, "arun@example.com", "Arun@2026")

    response = client.get("/api/admin/bookings")

    assert response.status_code == 403
