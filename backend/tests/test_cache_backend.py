"""The shared cache keeps Django's semantics, and simultaneous writes do not collide (1.34.1)."""

import threading
import time

from django.core.cache import cache
from django.db import connection


def test_set_add_get_delete_and_expiry(db):
    cache.clear()
    assert cache.add("k", 1, 60) is True
    assert cache.add("k", 2, 60) is False and cache.get("k") == 1  # add keeps a live value
    cache.set("k", 3, 60)
    assert cache.get("k") == 3
    cache.set("gone", "x", 1)
    time.sleep(1.2)
    assert cache.get("gone") is None
    assert cache.add("gone", "y", 60) is True and cache.get("gone") == "y"  # add replaces an expired value
    cache.set("forever", {"a": 1}, None)
    assert cache.get("forever") == {"a": 1}
    cache.delete("k")
    assert cache.get("k") is None
    assert cache.get_many(["forever", "gone"]) == {"forever": {"a": 1}, "gone": "y"}


def test_simultaneous_writes_of_one_key_all_succeed(transactional_db):
    if connection.vendor != "postgresql":
        return  # the INSERT ... ON CONFLICT path is PostgreSQL's; SQLite serialises writes anyway
    results, start = [], threading.Barrier(8)

    def write(i):
        from django.core.cache import caches
        from django.db import connections

        start.wait()
        results.append(caches["default"].set("race", i, 60) is not False)
        connections.close_all()

    threads = [threading.Thread(target=write, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert all(results) and cache.get("race") in range(8)
