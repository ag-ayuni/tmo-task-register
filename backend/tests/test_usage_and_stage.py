"""1.34: requiring new passwords at the next sign-in, the project stage, usage & adoption."""

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.accounts.models import AccountSecurity, SecuritySettings, UserActivity

from .conftest import PASSWORD

REQUIRE = "/api/auth/users/require-password-change/"


def login(username):
    c = APIClient()
    assert c.post("/api/auth/login/", {"username": username, "password": PASSWORD}).status_code == 200
    return c


def must_change(username) -> bool:
    return AccountSecurity.of(get_user_model().objects.get(username=username)).must_change_password


def test_require_new_passwords_for_everyone_but_me(client_for):
    assert client_for("tmo.officer").post(REQUIRE, {"scope": "all"}, format="json").status_code == 403
    signed_in = login("ict.team")
    assert signed_in.get("/api/tasks/").status_code == 200
    r = client_for("admin").post(REQUIRE, {"scope": "all"}, format="json")
    assert r.status_code == 200 and r.json()["marked"] >= 5
    assert must_change("ict.team") and must_change("tmo.officer") and not must_change("admin")
    # Someone already signed in is held back at their next action, and asked at the next sign-in.
    r = signed_in.get("/api/tasks/")
    assert r.status_code == 403 and r.json()["code"] == "password_change_required"
    me = login("hcm.team").get("/api/auth/me/").json()
    assert me["password"]["required"] is True and me["password"]["reason"] == "reset"
    # Changing it lifts the hold.
    c = login("ict.team")
    new = "Brand#NewPass2027"
    assert c.post("/api/auth/password/", {"current_password": PASSWORD, "new_password": new}).status_code == 204
    assert not must_change("ict.team") and c.get("/api/tasks/").status_code == 200


def test_selected_accounts_without_a_password_skipped_and_cancel(client_for):
    User = get_user_model()
    sso = User.objects.get(username="hcm.team")
    sso.set_unusable_password()
    sso.save()
    ids = list(User.objects.filter(username__in=["ict.team", "hcm.team"]).values_list("pk", flat=True))
    admin = client_for("admin")
    assert admin.post(REQUIRE, {"scope": "selected", "ids": []}, format="json").status_code == 400
    r = admin.post(REQUIRE, {"scope": "selected", "ids": ids}, format="json").json()
    assert r == {"marked": 1, "cancelled": 0, "skipped_no_password": 1}
    assert must_change("ict.team") and not must_change("tmo.officer")
    r = admin.post(REQUIRE, {"scope": "cancel"}, format="json").json()
    assert r["cancelled"] >= 1 and not must_change("ict.team")


def test_project_stage_is_a_setting_everyone_sees(client_for):
    admin = client_for("admin")
    assert admin.get("/api/auth/me/").json()["app_stage"] == "development"
    assert admin.patch("/api/auth/settings/", {"app_stage": "nonsense"}, format="json").status_code == 400
    r = admin.patch("/api/auth/settings/", {"app_stage": "uat"}, format="json")
    assert r.status_code == 200 and r.json()["app_stage"] == "uat"
    SecuritySettings.objects.filter(pk=1).update(app_stage="hypercare")
    assert client_for("committee.viewer").get("/api/auth/me/").json()["app_stage"] == "hypercare"
    assert APIClient().get("/api/auth/csrf/").json()["app_stage"] == "hypercare"
    assert (
        client_for("tmo.officer").patch("/api/auth/settings/", {"app_stage": "go_live"}, format="json").status_code
        == 403
    )


def test_usage_and_adoption(client_for):
    assert client_for("tmo.officer").get("/api/auth/usage/").status_code == 403
    login("ict.team").get("/api/tasks/")
    login("ict.team")
    login("tmo.officer")
    admin = client_for("admin")
    body = admin.get("/api/auth/usage/").json()
    s = body["summary"]
    assert s["end_users"] >= 5 and s["signed_in_ever"] >= 2 and s["online_now"] >= 2
    assert 0 < s["adoption_rate"] <= 100 and s["active_7"] >= 2
    rows = {r["username"]: r for r in body["users"]}
    ict = rows["ict.team"]
    assert ict["online"] and ict["sessions"] == 2 and ict["sign_ins_30"] == 2 and ict["last_login"]
    assert ict["groups"] == ["ICT"] and ict["active_30"]
    assert rows["admin"]["admin"] is True
    assert not rows["committee.viewer"]["last_login"] and not rows["committee.viewer"]["online"]
    assert len(body["daily"]) == 30 and body["daily"][-1]["users"] >= 2 and body["daily"][-1]["sign_ins"] >= 3
    ict_group = next(g for g in body["by_group"] if g["code"] == "ICT")
    assert ict_group["signed_in_ever"] >= 1 and ict_group["accounts"] >= 1
    assert UserActivity.objects.filter(user__username="ict.team").count() == 1


def test_signing_out_leaves_the_online_list(client_for):
    c = login("tmo.officer")
    c.post("/api/auth/logout/")
    rows = {r["username"]: r for r in client_for("admin").get("/api/auth/usage/").json()["users"]}
    assert rows["tmo.officer"]["online"] is False and rows["tmo.officer"]["last_login"]
