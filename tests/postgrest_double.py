"""A minimal PostgREST stand-in for the workflow tests.

It answers the HTTP requests the real Supabase REST API would, so the tests
exercise ``backend.app.supabase_client``, the routers and the scan worker
together. It is test-only: the application never falls back to a local store.
"""

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx
from jwt import api_jws

_OWNER_COLUMN = "owner_id"
_RESERVED_PARAMS = {"order", "limit", "offset", "select"}

# PostgREST returns every column of a row, so nullable columns that were not
# written come back as null rather than being absent.
_NULLABLE_COLUMNS = {
    "scans": ("project_id", "summary"),
    "jobs": ("scan_id", "target", "project_id", "error", "started_at", "finished_at"),
    "projects": (),
}


def _error(status: int, code: str, message: str) -> httpx.Response:
    return httpx.Response(
        status,
        json={"code": code, "message": message, "details": None, "hint": None},
    )


def _token_owner(headers: Optional[Dict[str, str]]) -> Optional[str]:
    authorization = (headers or {}).get("Authorization", "")
    token = authorization.removeprefix("Bearer ")
    try:
        # The API has already verified the token. This only reads who it is
        # for, the way PostgREST reads the claims of a request it is given.
        payload = api_jws.decode_complete(token, options={"verify_signature": False})["payload"]
        return json.loads(payload).get("sub")
    except Exception:
        return None


class FakePostgrest:
    """In-memory tables behind the subset of PostgREST the client uses.

    With ``rls=True`` every request only sees the rows owned by the caller's
    token, the way Supabase row level security behaves. With ``rls=False`` all
    rows are visible, which is what the API's own ownership checks defend
    against.
    """

    def __init__(self, rls: bool = True):
        self.rls = rls
        self.tables: Dict[str, List[Dict[str, Any]]] = {
            "scans": [],
            "jobs": [],
            "projects": [],
        }
        self.requests: List[Dict[str, Any]] = []
        self.next_response: Optional[httpx.Response] = None
        self._ids_issued = 0
        self._clock = 0

    # Installed in place of httpx.Client, so it must be callable and a
    # context manager.
    def __call__(self, *args, **kwargs):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def seed(self, table: str, **row: Any) -> Dict[str, Any]:
        """Insert a row directly, bypassing RLS."""
        row.setdefault("id", self._new_id())
        row.setdefault("created_at", self._next_created_at())
        self.tables[table].append(self._with_defaults(table, row))
        return row

    @staticmethod
    def _with_defaults(table: str, row: Dict[str, Any]) -> Dict[str, Any]:
        for column in _NULLABLE_COLUMNS.get(table, ()):
            row.setdefault(column, None)
        return row

    def _new_id(self) -> str:
        """Return a UUID whose sort order is the reverse of insertion order.

        The real primary keys are random UUIDs, so their order carries no
        information about age. These are deterministic and deliberately
        anti-chronological: a query that sorts by id instead of created_at
        returns the oldest row first and fails every time, instead of passing
        by luck.
        """
        self._ids_issued += 1
        return str(uuid.UUID(int=(2**128 - 1) - self._ids_issued, version=4))

    def _next_created_at(self) -> str:
        """Return an increasing current timestamp, like the database default does.

        The value must be "now": code that treats an old unfinished job as
        stale has to see a freshly created job as young.
        """
        self._clock += 1
        moment = datetime.now(timezone.utc).replace(microsecond=0)
        return (moment + timedelta(microseconds=self._clock)).isoformat()

    def request(self, method, url, headers=None, json=None, params=None):
        method = method.upper()
        self.requests.append(
            {
                "method": method,
                "url": url,
                "params": dict(params or {}),
                "json": json,
                "headers": dict(headers or {}),
            }
        )
        if self.next_response is not None:
            response, self.next_response = self.next_response, None
            return response

        table = urlparse(url).path.rsplit("/", 1)[-1]
        if table not in self.tables:
            return _error(
                404,
                "PGRST205",
                f"Could not find the table 'public.{table}' in the schema cache",
            )

        owner = _token_owner(headers)

        if method == "POST":
            row = dict(json or {})
            if self.rls:
                if row.get(_OWNER_COLUMN) not in (None, owner):
                    return _error(
                        403,
                        "42501",
                        f'new row violates row-level security policy for table "{table}"',
                    )
                row[_OWNER_COLUMN] = owner
            row.setdefault("id", self._new_id())
            row.setdefault("created_at", self._next_created_at())
            self.tables[table].append(self._with_defaults(table, row))
            return httpx.Response(201, json=[row])

        rows, error = self._select(table, params, owner)
        if error is not None:
            return error

        if method == "GET":
            return httpx.Response(200, json=rows)
        if method == "PATCH":
            changes = {
                key: value
                for key, value in (json or {}).items()
                if key != _OWNER_COLUMN
            }
            for row in rows:
                row.update(changes)
            return httpx.Response(200, json=rows)
        if method == "DELETE":
            for row in rows:
                self.tables[table].remove(row)
            return httpx.Response(204)
        return _error(405, "PGRST117", f"Unsupported method {method}")

    def _select(
        self,
        table: str,
        params: Optional[Dict[str, Any]],
        owner: Optional[str],
    ) -> Tuple[List[Dict[str, Any]], Optional[httpx.Response]]:
        params = params or {}
        rows = self.tables[table]
        if self.rls:
            rows = [row for row in rows if row.get(_OWNER_COLUMN) == owner]
        for key, value in params.items():
            if key in _RESERVED_PARAMS:
                continue
            text = str(value)
            if text.startswith("in.(") and text.endswith(")"):
                wanted = {item.strip() for item in text[4:-1].split(",") if item.strip()}
                rows = [row for row in rows if str(row.get(key)) in wanted]
                continue
            if not text.startswith("eq."):
                return [], _error(400, "PGRST100", f'Unknown filter for "{key}"')
            wanted = text[3:]
            rows = [row for row in rows if str(row.get(key)) == wanted]
        order = params.get("order")
        if order:
            # PostgREST accepts several terms, applied left to right.
            for term in reversed(str(order).split(",")):
                column, _, direction = term.strip().partition(".")
                rows = sorted(
                    rows,
                    # A nullable column can hold None; comparing two of them
                    # would raise, so nulls sort together after the values.
                    key=lambda row, column=column: (
                        row.get(column) is not None,
                        str(row.get(column)),
                    ),
                    reverse=direction == "desc",
                )
        limit = params.get("limit")
        if limit is not None:
            rows = rows[: int(limit)]
        return list(rows), None
