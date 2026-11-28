"""CRM sandbox client. Reads are used by the pipeline. Only apply.py calls writes."""

from __future__ import annotations

import json
from pathlib import Path

import requests

from .config import API_BASE, PAGE_SIZE, api_token

REQUIRED_ACCOUNT_FIELDS = {
    "account_id",
    "name",
    "parent_id",
    "billing_street",
    "billing_city",
    "billing_state",
    "billing_zip",
    "status",
    "lifetime_revenue",
    "outstanding_ar",
    "chow_current_account",
    "duplicate_of_account",
}


class CrmError(RuntimeError):
    pass


class CrmClient:
    def __init__(self, token: str | None = None, base: str = API_BASE, session: requests.Session | None = None):
        self.base = base.rstrip("/")
        self._token = token if token is not None else api_token()
        self.session = session or requests.Session()

    def _request(self, method: str, path: str, **kwargs):
        headers = dict(kwargs.pop("headers", {}))
        headers["Authorization"] = f"Bearer {self._token}"
        headers.setdefault("Accept", "application/json")
        url = f"{self.base}{path}"
        try:
            response = self.session.request(
                method,
                url,
                headers=headers,
                timeout=kwargs.pop("timeout", 30),
                allow_redirects=False,
                **kwargs,
            )
        except requests.RequestException as exc:
            raise CrmError(f"{method} {path} failed: {type(exc).__name__}: {exc}") from exc
        if 300 <= response.status_code < 400:
            raise CrmError(f"{method} {path} returned redirect {response.status_code}; not followed")
        if response.status_code >= 400:
            raise CrmError(f"{method} {path} -> {response.status_code}: {response.text[:500]}")
        try:
            return response.json()
        except ValueError as exc:
            raise CrmError(f"{method} {path} -> {response.status_code}: response is not JSON") from exc

    def _list(self, path: str, **filters) -> tuple[list[dict], int]:
        rows: list[dict] = []
        page = 1
        total = None
        while page <= 100:
            body = self._request(
                "GET",
                path,
                params={**filters, "page": page, "page_size": PAGE_SIZE},
            )
            if not isinstance(body, dict) or not isinstance(body.get("data"), list) or not isinstance(body.get("total"), int):
                raise CrmError(f"GET {path}: unexpected list shape")
            if total is None:
                total = body["total"]
            elif total != body["total"]:
                raise CrmError(f"GET {path}: total changed from {total} to {body['total']} while paging")
            batch = body["data"]
            rows.extend(batch)
            if len(rows) >= total or not batch:
                break
            page += 1
        if total is None or len(rows) != total:
            raise CrmError(f"GET {path}: read {len(rows)} rows, API total is {total}")
        # Contacts also carry account_id. Identity is contact_id on that list.
        ids = [row.get("contact_id") or row.get("account_id") for row in rows]
        if len(ids) != len(set(ids)):
            raise CrmError(f"GET {path}: duplicate ids in paged results")
        return rows, total

    def list_accounts(self) -> list[dict]:
        rows, _total = self._list("/accounts")
        missing = [row.get("account_id") for row in rows if not REQUIRED_ACCOUNT_FIELDS.issubset(row)]
        if missing:
            raise CrmError(f"account schema missing required fields on {missing[:3]}")
        return rows

    def list_contacts(self) -> list[dict]:
        rows, _total = self._list("/contacts")
        return rows

    def get_account(self, account_id: str) -> dict:
        body = self._request("GET", f"/accounts/{account_id}")
        if isinstance(body, dict) and "account_id" not in body and isinstance(body.get("data"), dict):
            body = body["data"]
        if not isinstance(body, dict) or body.get("account_id") != account_id:
            raise CrmError(f"GET /accounts/{account_id} did not return that account")
        return body

    def create_account(self, payload: dict) -> dict:
        return self._request("POST", "/accounts", json=payload)

    def update_account(self, account_id: str, payload: dict) -> dict:
        return self._request("PATCH", f"/accounts/{account_id}", json=payload)


class FixtureCrm:
    """Read-only accounts loaded from a local JSON file. Writes always fail."""

    def __init__(self, path: str | Path):
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        rows = raw["data"] if isinstance(raw, dict) else raw
        self.accounts = [dict(row) for row in rows]
        self.contacts: list[dict] = []
        self.source = f"fixture:{path}"

    def list_accounts(self) -> list[dict]:
        return [dict(row) for row in self.accounts]

    def list_contacts(self) -> list[dict]:
        return [dict(row) for row in self.contacts]

    def get_account(self, account_id: str) -> dict:
        for row in self.accounts:
            if row["account_id"] == account_id:
                return dict(row)
        raise CrmError(f"fixture has no account {account_id}")

    def create_account(self, payload: dict) -> dict:
        raise CrmError("fixture mode cannot create CRM accounts")

    def update_account(self, account_id: str, payload: dict) -> dict:
        raise CrmError("fixture mode cannot update CRM accounts")
