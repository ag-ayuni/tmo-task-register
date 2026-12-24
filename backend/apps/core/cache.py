"""
The shared cache (sign-in lockout counters, settings, rate limits, usage tracking) lives in the database table
app_cache, so every server worker sees the same values.

Django's DatabaseCache writes a key by reading it first and then inserting or updating it. When two workers
write the same key at the same moment (several calls right after a sign-in), both find it missing, both
insert, and PostgreSQL rejects the second with "duplicate key value violates unique constraint
app_cache_pkey". Django ignores that failure, but the database logs it as an ERROR on every busy sign-in.

On PostgreSQL this backend writes with one atomic statement instead (INSERT ... ON CONFLICT), so concurrent
writes never collide and nothing is logged. Other databases (SQLite in development) use Django's own code.
"""

from __future__ import annotations

import base64
import pickle
from datetime import UTC, datetime

from django.conf import settings
from django.core.cache.backends.base import DEFAULT_TIMEOUT
from django.core.cache.backends.db import DatabaseCache
from django.db import DatabaseError, connections, router
from django.utils.timezone import now as tz_now


class UpsertDatabaseCache(DatabaseCache):
    def _base_set(self, mode, key, value, timeout=DEFAULT_TIMEOUT):
        db = router.db_for_write(self.cache_model_class)
        connection = connections[db]
        if connection.vendor != "postgresql" or mode == "touch":
            return super()._base_set(mode, key, value, timeout)

        timeout = self.get_backend_timeout(timeout)
        quote_name = connection.ops.quote_name
        table = quote_name(self._table)
        key_col, value_col, expires_col = (quote_name(c) for c in ("cache_key", "value", "expires"))
        now = tz_now().replace(microsecond=0)
        tz = UTC if settings.USE_TZ else None
        exp = datetime.max if timeout is None else datetime.fromtimestamp(timeout, tz=tz)
        exp = connection.ops.adapt_datetimefield_value(exp.replace(microsecond=0))
        encoded = base64.b64encode(pickle.dumps(value, self.pickle_protocol)).decode("latin1")
        # "set" always replaces; "add" replaces only a value that has expired (as Django's own add does).
        condition = "" if mode == "set" else f" WHERE {table}.{expires_col} < %s"
        # Only quoted column and table names are formatted in; every value is a query parameter.
        sql = (
            f"INSERT INTO {table} ({key_col}, {value_col}, {expires_col}) VALUES (%s, %s, %s) "  # noqa: S608  # nosec B608
            f"ON CONFLICT ({key_col}) DO UPDATE SET {value_col} = EXCLUDED.{value_col}, "
            f"{expires_col} = EXCLUDED.{expires_col}{condition}"
        )
        params = [key, encoded, exp] + ([] if mode == "set" else [connection.ops.adapt_datetimefield_value(now)])
        try:
            with connection.cursor() as cursor:
                cursor.execute(f"SELECT COUNT(*) FROM {table}")  # noqa: S608  # nosec B608
                num = cursor.fetchone()[0]
                if num > self._max_entries:
                    self._cull(db, cursor, now, num)
                cursor.execute(sql, params)
                return cursor.rowcount == 1
        except DatabaseError:
            return False
