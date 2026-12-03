"""1.34.2: no rate limit by default, so a whole office behind one address can sign in; each can be set."""

from django.conf import settings
from rest_framework.test import APIClient
from rest_framework.throttling import AnonRateThrottle, ScopedRateThrottle, SimpleRateThrottle, UserRateThrottle
from rest_framework.views import APIView

from .conftest import PASSWORD

USERS = ["admin", "tmo.officer", "ict.team", "hcm.team", "committee.viewer"]


def _real_throttles(monkeypatch, rates):
    # The test settings switch throttling off; put the real classes and the given rates back.
    monkeypatch.setattr(APIView, "throttle_classes", [AnonRateThrottle, UserRateThrottle, ScopedRateThrottle])
    monkeypatch.setattr(SimpleRateThrottle, "THROTTLE_RATES", rates)


def test_defaults_have_no_limit_except_error_reports():
    rates = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
    assert rates["anon"] is None and rates["user"] is None
    assert rates["login"] is None and rates["login_code"] is None
    assert rates["client_errors"]  # browser error reports keep theirs


def test_forty_sign_ins_from_one_address_all_succeed(seeded, monkeypatch):
    from django.core.cache import cache

    cache.clear()
    _real_throttles(monkeypatch, dict(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]))
    for i in range(40):
        c = APIClient(REMOTE_ADDR="10.0.0.1")  # everyone behind one office address
        assert c.get("/api/auth/csrf/").status_code == 200
        r = c.post("/api/auth/login/", {"username": USERS[i % len(USERS)], "password": PASSWORD})
        assert r.status_code == 200, (i, r.status_code)
        assert c.get("/api/auth/me/").status_code == 200


def test_a_limit_set_on_the_server_still_applies(seeded, monkeypatch):
    from django.core.cache import cache

    cache.clear()
    _real_throttles(monkeypatch, {**settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], "login": "3/min"})
    codes = [
        APIClient(REMOTE_ADDR="10.0.0.2")
        .post("/api/auth/login/", {"username": "ict.team", "password": PASSWORD})
        .status_code
        for _ in range(4)
    ]
    assert codes == [200, 200, 200, 429]
