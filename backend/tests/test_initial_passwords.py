"""1.36: the initial password from the settings for everyone who has not signed in yet; changed at the
first sign-in for the person's own strong password."""

from django.contrib.auth import get_user_model
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.accounts import initial_passwords
from apps.accounts.models import AccountSecurity
from apps.masterdata import initial

from .conftest import PASSWORD

STRONG = "Mine#Strong2027x"


def sign_in(username, password):
    c = APIClient()
    return c, c.post("/api/auth/login/", {"username": username, "password": password})


def test_new_members_and_never_signed_in_accounts_get_123_and_must_change_it(seeded, monkeypatch):
    User = get_user_model()
    # A member account created without an initial password has none (as before 1.36).
    member = User.objects.create(username="new.member")
    member.set_unusable_password()
    member.save()
    monkeypatch.delenv("INITIAL_USER_PASSWORD", raising=False)
    monkeypatch.setenv("DEMO_USER_PASSWORD", "123")
    call_command("apply_initial_passwords")

    c, r = sign_in("new.member", "123")
    assert r.status_code == 200
    me = c.get("/api/auth/me/").json()
    assert me["password"]["required"] is True
    assert c.get("/api/tasks/").json()["code"] == "password_change_required"
    assert c.post("/api/auth/password/", {"current_password": "123", "new_password": "1234"}).status_code == 400
    assert c.post("/api/auth/password/", {"current_password": "123", "new_password": STRONG}).status_code == 204
    assert c.get("/api/tasks/").status_code == 200

    # Every trial account that has not signed in yet also takes 123 (and must change it).
    _, r = sign_in("committee.viewer", "123")
    assert r.status_code == 200


def test_people_who_signed_in_keep_their_password_and_restarts_do_not_repeat(seeded, monkeypatch):
    sign_in("ict.team", PASSWORD)  # has signed in: keeps their own password
    monkeypatch.setenv("INITIAL_USER_PASSWORD", "123")
    first = initial_passwords.apply()
    assert first > 0 and initial_passwords.apply() == 0  # the same value is not applied again
    assert sign_in("ict.team", PASSWORD)[1].status_code == 200
    assert sign_in("ict.team", "123")[1].status_code != 200
    # The administrator account is create_admin's (ADMIN_PASSWORD), not this.
    assert sign_in("admin", PASSWORD)[1].status_code == 200

    # A new value reaches everyone who has still not signed in.
    monkeypatch.setenv("INITIAL_USER_PASSWORD", "abc")
    assert initial_passwords.apply() > 0
    assert sign_in("hcm.team", "abc")[1].status_code == 200


def test_a_password_set_on_user_access_is_not_replaced(client_for, monkeypatch):
    monkeypatch.setenv("INITIAL_USER_PASSWORD", "123")
    initial_passwords.apply()
    user = get_user_model().objects.get(username="hcm.team")
    temp = client_for("admin").post(f"/api/auth/users/{user.pk}/reset-password/").json()["temporary_password"]
    assert initial_passwords.apply() == 0
    assert sign_in("hcm.team", temp)[1].status_code == 200


def test_initial_load_gives_new_accounts_the_initial_password(db, monkeypatch):
    call_command("setup_roles", verbosity=0)
    initial.load(users=True, password="123")
    user = get_user_model().objects.filter(last_login__isnull=True).exclude(username="admin").first()
    assert user.check_password("123") and AccountSecurity.of(user).must_change_password


def test_no_microsoft_sign_in_any_more(db):
    body = APIClient().get("/api/auth/csrf/").json()
    assert "oidc_enabled" not in body
    assert APIClient().get("/oidc/authenticate/").status_code == 404
