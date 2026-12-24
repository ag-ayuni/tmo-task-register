"""Malformed input gets a 4xx with a message, never a server error (1.32)."""

import pytest

GETS = [
    "/api/tasks/", "/api/tasks/master-plan/", "/api/tasks/directory/", "/api/tmo-desk/",
    "/api/partners/",
    "/api/activities/", "/api/members/", "/api/directions/", "/api/lookups/", "/api/audit/",
    "/api/system-events/", "/api/auth/users/", "/api/notifications/", "/api/work-groups/",
    "/api/backup/restore-points/", "/api/auth/delegations/",
]  # fmt: skip
BAD_QUERIES = [
    "?work_group=abc", "?task=abc", "?status=zzz", "?page=abc", "?page=99999", "?ordering=nonsense",
    "?q=%00", "?work_group=-1&all=x", "?task__work_group=x", "?since=notadate", "?limit=abc&offset=-5",
    "?entity=" + "x" * 5000,
]  # fmt: skip
POSTS = [
    ("/api/tasks/", {"title": "x" * 5000, "work_group": "abc"}),
    ("/api/tasks/check-draft/", {"id": "abc"}),
    ("/api/tasks/check-draft/", {"partners": "notalist"}),
    ("/api/tasks/check-draft/", {"partners": [{"work_group": "x"}]}),
    ("/api/activities/", {"task": "abc", "start_date": "nope"}),
    ("/api/members/", {"work_group": "abc"}),
    ("/api/auth/users/", {"group_roles": ["x"]}),
    ("/api/auth/users/", {"group_roles": [{"work_group": "a"}], "username": "a b"}),
    ("/api/auth/settings/test-email/", {"to": "not-an-email"}),
    ("/api/auth/login/", {"username": ["a"], "password": {"x": 1}}),
    ("/api/client-errors/", {"message": "x" * 100_000}),
    ("/api/backup/restore/", {"confirm": 5}),
    ("/api/tasks/1/transition/", {"status": None}),
    ("/api/tasks/1/approval/", {"decision": "zzz"}),
    ("/api/auth/authenticator/confirm/", {"code": ["1"]}),
    ("/api/auth/login/verify/", {"code": {"a": 1}}),
]
PATCHES = [
    ("/api/auth/settings/", {"lockout_attempts": "abc", "session_idle_minutes": -5}),
    ("/api/work-groups/1/", {"leader": "abc"}),
    ("/api/tasks/1/", {"planned_start": "2026-13-45", "partners": [{"slot": "x"}]}),
    ("/api/tasks/1/", []),
]


@pytest.fixture
def admin(client_for):
    c = client_for("admin")
    c.raise_request_exception = False
    return c


@pytest.mark.parametrize("url", GETS)
def test_bad_query_parameters_and_ids(admin, url):
    for target in [url + q for q in BAD_QUERIES] + [url + "abc/", url + "999999/"]:
        assert admin.get(target).status_code < 500, target


@pytest.mark.parametrize(("url", "body"), POSTS)
def test_bad_bodies(admin, url, body):
    r = admin.post(url, body, format="json")
    assert r.status_code < 500, r.content[:300]


@pytest.mark.parametrize(("url", "body"), PATCHES)
def test_bad_changes(admin, url, body):
    r = admin.patch(url, body, format="json")
    assert r.status_code < 500, r.content[:300]


def test_unreadable_json(admin):
    assert admin.post("/api/tasks/", "not json{", content_type="application/json").status_code == 400


def test_a_partner_row_without_its_group_says_so(admin):
    from apps.register.models import Task

    # A real task id: on Postgres the ids keep counting from one test to the next.
    task_id = Task.objects.order_by("pk").values_list("pk", flat=True).first()
    r = admin.patch(f"/api/tasks/{task_id}/", {"partners": [{"slot": 1, "need": "Data"}]}, format="json")
    assert r.status_code in (400, 403)
    if r.status_code == 400:
        assert "partner group" in str(r.json()).lower()
