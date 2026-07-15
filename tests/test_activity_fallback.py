from __future__ import annotations

import copy
import unittest
from unittest.mock import patch

import main


class FakeNmcClient:
    summaries: list[dict] = []
    details: dict[int, dict] = {}

    def __init__(self, **_: object) -> None:
        pass

    async def __aenter__(self) -> "FakeNmcClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        pass

    async def fetch_list(self) -> list[dict]:
        return copy.deepcopy(self.summaries)

    async def fetch_detail(self, typhoon_id: int) -> dict:
        return copy.deepcopy(self.details[typhoon_id])


class ActivityFallbackTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.original_state = copy.deepcopy(main.STATE)

    async def asyncTearDown(self) -> None:
        main.STATE.clear()
        main.STATE.update(self.original_state)

    async def refresh(self) -> dict:
        with (
            patch.object(main, "NmcClient", FakeNmcClient),
            patch.object(main, "save_cache"),
        ):
            return await main.refresh_from_source()

    async def test_active_details_are_marked_active(self) -> None:
        FakeNmcClient.summaries = [
            {"id": 1, "status": "start"},
            {"id": 2, "status": "stop"},
        ]
        FakeNmcClient.details = {1: {"id": 1, "status": "stop"}}

        snapshot = await self.refresh()

        self.assertEqual(snapshot["active_count"], 1)
        self.assertEqual(snapshot["typhoons"], [{"id": 1, "status": "stop", "is_active": True}])

    async def test_historical_fallback_is_marked_inactive(self) -> None:
        FakeNmcClient.summaries = [{"id": 2, "status": "stop"}]
        FakeNmcClient.details = {2: {"id": 2, "status": "start"}}

        snapshot = await self.refresh()

        self.assertEqual(snapshot["active_count"], 0)
        self.assertEqual(snapshot["typhoons"], [{"id": 2, "status": "start", "is_active": False}])

    async def test_empty_source_returns_no_details(self) -> None:
        FakeNmcClient.summaries = []
        FakeNmcClient.details = {}

        snapshot = await self.refresh()

        self.assertEqual(snapshot["active_count"], 0)
        self.assertEqual(snapshot["typhoons"], [])


if __name__ == "__main__":
    unittest.main()
