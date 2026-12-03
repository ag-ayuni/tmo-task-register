import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

PASSWORD = "Test#Password2026"


@pytest.fixture(autouse=True)
def _fast_hashing(settings, monkeypatch):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_CLASSES": []}
    # APIView reads its throttles once, when rest_framework.views is first imported: switch them off on the
    # class too, so the order in which test modules import it does not matter.
    from rest_framework.views import APIView

    monkeypatch.setattr(APIView, "throttle_classes", [])


@pytest.fixture(autouse=True)
def _fresh_settings(monkeypatch):
    # The system settings are cached per process for a few seconds; tests change them freely.
    from apps.accounts import policy

    monkeypatch.setattr(policy, "CACHE_SECONDS", -1)
    policy.forget()
    yield
    policy.forget()


@pytest.fixture
def seeded(db, monkeypatch, _fast_hashing):
    monkeypatch.setenv("DEMO_USER_PASSWORD", PASSWORD)
    # The tests are written against the first part of the sample (the 20 prototype tasks);
    # tests/test_demo_sample.py loads the whole sample.
    call_command("seed_demo", "--core-only", verbosity=0)


@pytest.fixture
def client_for(seeded):
    from django.contrib.auth import get_user_model

    def make(username: str) -> APIClient:
        client = APIClient()
        client.force_authenticate(get_user_model().objects.get(username=username))
        return client

    return make
