"""
No N+1 queries (1.32): each page runs the same number of queries with 20 tasks as with the whole sample
(55 tasks, 70+ accounts). A query per row would show as growth.
"""

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from .conftest import PASSWORD

URLS = [
    "/api/tasks/",
    "/api/tasks/master-plan/?all=1",
    "/api/notifications/",
    "/api/tmo-desk/",
    "/api/partners/",
    "/api/activities/",
    "/api/work-groups/",
    "/api/members/",
    "/api/auth/users/",
]
SLACK = 2


def _counts(username: str) -> dict[str, int]:
    client = APIClient()
    client.force_authenticate(get_user_model().objects.get(username=username))
    for url in URLS:  # warm the per-process caches (content types, settings) first
        client.get(url)
    out = {}
    for url in URLS:
        with CaptureQueriesContext(connection) as q:
            r = client.get(url)
        assert r.status_code == 200, (url, r.content[:200])
        out[url] = len(q)
    return out


def test_queries_do_not_grow_with_the_data(db, monkeypatch):
    monkeypatch.setenv("DEMO_USER_PASSWORD", PASSWORD)
    call_command("seed_demo", "--core-only", verbosity=0)
    # One task waiting for the TMO, with activities, so TMO review runs the same lookups in the small sample.
    from apps.register.models import Task

    first = Task.objects.filter(activities__isnull=False).order_by("pk").values("pk")[:1]
    Task.objects.filter(pk__in=first).update(status="leader_approved")
    small = _counts("admin")
    call_command("seed_demo", "--reset", verbosity=0)
    large = _counts("admin")
    grown = {u: (small[u], large[u]) for u in URLS if large[u] > small[u] + SLACK}
    assert not grown, f"queries that grow with the rows (small, full sample): {grown}"
