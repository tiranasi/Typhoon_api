from __future__ import annotations

import unittest

from fastapi.testclient import TestClient

from backend.main import (
    STATE,
    TYPHOON_DETAIL_LIMITER,
    TYPHOON_LIST_LIMITER,
    app,
)


class AccessControlTests(unittest.TestCase):
    def setUp(self) -> None:
        TYPHOON_LIST_LIMITER._requests.clear()
        TYPHOON_DETAIL_LIMITER._requests.clear()
        STATE["typhoons"] = [{"id": 1, "name": "test"}]

    def test_typhoon_list_allows_60_requests_per_ip(self) -> None:
        client = TestClient(app, client=("203.0.113.10", 50000))

        for _ in range(60):
            self.assertEqual(client.get("/api/typhoons").status_code, 200)

        response = client.get("/api/typhoons")
        self.assertEqual(response.status_code, 429)
        self.assertIn("Retry-After", response.headers)

    def test_typhoon_detail_allows_20_requests_per_ip(self) -> None:
        client = TestClient(app, client=("203.0.113.11", 50000))

        for _ in range(20):
            self.assertEqual(client.get("/api/typhoons/1").status_code, 200)

        self.assertEqual(client.get("/api/typhoons/1").status_code, 429)

    def test_refresh_rejects_external_clients(self) -> None:
        client = TestClient(app, client=("203.0.113.12", 50000))
        response = client.post(
            "/api/refresh",
            headers={"X-Forwarded-For": "127.0.0.1"},
        )

        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
