"""A service has only its own named operations and binding credential."""

import os

import httpx

from services.queries import QUERIES


class StoreError(Exception):
    pass


class Store:
    def __init__(self, role, db):
        self.role = role
        self.db = db
        self.url = os.getenv("D1_GATEWAY_URL")
        # One client per service: TLS setup is expensive on a fractional CPU.
        self.http = httpx.AsyncClient(trust_env=False, timeout=8) if self.url else None

    async def run(self, operation, *params):
        sql = QUERIES[self.role][operation]
        if not self.url:
            with self.db:
                return self.db.execute(sql, params).fetchone()
        try:
            response = await self.http.post(
                self.url,
                headers={"Authorization": "Bearer " + os.environ["D1_ROLE_KEY"]},
                json={"role": self.role, "operation": operation, "params": params},
            )
            row = response.raise_for_status().json()["row"]
            if row is not None and not isinstance(row, dict):
                raise ValueError("Invalid row")
            return row
        except (httpx.HTTPError, TypeError, ValueError, KeyError):
            raise StoreError("D1 operation unavailable") from None
