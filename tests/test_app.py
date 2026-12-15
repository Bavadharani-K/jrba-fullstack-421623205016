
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