"""1.45: API access — clients with an ID and a secret, one-hour Bearer tokens, admin-only management."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from apps.integrations.models import ApiClient, ApiToken


def _create(admin, **extra):
    user = get_user_model().objects.get(username="committee.viewer")
    body = {"name": "Power BI", "user": user.id, "access": "read",
            "expires_on": str(timezone.localdate() + timedelta(days=90)), **extra}  # fmt: skip
    return admin.post("/api/integrations/clients/", body, format="json")


def _token(cid, secret):
    return APIClient().post("/api/integrations/token/", {"client_id": cid, "client_secret": secret}, format="json")


def test_admin_creates_a_client_and_the_other_system_reads_with_a_token(client_for):
    admin = client_for("admin")
    r = _create(admin)
    assert r.status_code == 201, r.content
    cid, secret = r.json()["client_id"], r.json()["client_secret"]
    assert cid.startswith("trc_") and len(secret) > 30
    c = ApiClient.objects.get(client_id=cid)
    assert secret not in c.secret_hash and c.check_secret(secret)
    assert "client_secret" not in str(admin.get("/api/integrations/clients/").json())  # never shown again
    t = _token(cid, secret)
    assert t.status_code == 200 and t.json()["token_type"] == "Bearer" and t.json()["expires_in"] <= 3600
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {t.json()['access_token']}")
    assert api.get("/api/tasks/").status_code == 200
    assert api.post("/api/tasks/", {}, format="json").status_code == 403  # read only
    assert api.get("/api/auth/me/").status_code == 403  # never the sign-in or account endpoints
    assert api.get("/api/integrations/clients/").status_code == 403
    c.refresh_from_db()
    assert c.last_used_at is not None


def test_wrong_secret_expired_revoked_and_new_secret(client_for):
    admin = client_for("admin")
    r = _create(admin).json()
    assert _token(r["client_id"], "wrong").status_code == 401
    assert _token("trc_unknown", "x").status_code == 401
    tok = _token(r["client_id"], r["client_secret"]).json()["access_token"]
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {tok}")
    new = admin.post(f"/api/integrations/clients/{r['id']}/new-secret/").json()["client_secret"]
    assert api.get("/api/tasks/").status_code == 401  # old tokens stop
    assert _token(r["client_id"], r["client_secret"]).status_code == 401
    tok2 = _token(r["client_id"], new).json()["access_token"]
    ApiToken.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {tok2}")
    assert api.get("/api/tasks/").status_code == 401  # expired token
    assert admin.post(f"/api/integrations/clients/{r['id']}/revoke/").status_code == 200
    assert _token(r["client_id"], new).status_code == 401
    assert admin.delete(f"/api/integrations/clients/{r['id']}/").status_code == 204


def test_rules_admin_only_no_admin_account_dates_and_ips(client_for):
    assert client_for("tmo.officer").get("/api/integrations/clients/").status_code == 403
    admin = client_for("admin")
    as_admin = get_user_model().objects.get(username="admin")
    assert _create(admin, user=as_admin.id).status_code == 400
    assert _create(admin, expires_on=str(timezone.localdate())).status_code == 400
    assert _create(admin, expires_on=str(timezone.localdate() + timedelta(days=400))).status_code == 400
    assert _create(admin, allowed_ips="10.0.0.5, nope").status_code == 400
    r = _create(admin, name="Locked", allowed_ips="10.9.9.9").json()
    assert _token(r["client_id"], r["client_secret"]).status_code == 401  # test client is 127.0.0.1
    active = ApiClient.objects.get(pk=r["id"])
    assert admin.delete(f"/api/integrations/clients/{active.id}/").status_code == 400  # revoke first


@pytest.mark.parametrize("header", ["Bearer", "Bearer a b", "Bearer nope"])
def test_bad_headers_are_refused(seeded, header):
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=header)
    assert api.get("/api/tasks/").status_code == 401
