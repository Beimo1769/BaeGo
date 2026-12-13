"""Offline regression tests: no .env, API credentials, database or live network needed."""
import asyncio
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import main
import route_optimizer
from fastapi import HTTPException


class V4Tests(unittest.TestCase):
    def setUp(self):
        self.market = {"id": "market", "name": "第二市場", "category": "restaurant",
                       "city": "臺中市", "lat": 24.14236, "lon": 120.67882,
                       "price_per_person": 100, "service_time_info": None}

    def test_official_market_closes_at_15(self):
        date = datetime(2026, 12, 12, tzinfo=main.TAIPEI_TZ)
        self.assertEqual(main._simple_daily_hours(self.market), (420, 900))
        self.assertEqual(main._opening_status(self.market, date.replace(hour=20), date.replace(hour=21)), "outside_hours")
        self.assertEqual(main._opening_status(self.market, date.replace(hour=9), date.replace(hour=10)), "matches_listed_hours")

    def test_monday_official_market_closed(self):
        date = datetime(2026, 12, 14, 9, tzinfo=main.TAIPEI_TZ)
        self.assertEqual(main._opening_status(self.market, date, date + timedelta(hours=1)), "outside_hours")

    def test_other_market_not_assumed_to_share_hours(self):
        place = {**self.market, "name": "第二市場附近餐廳"}
        self.assertIsNone(main._simple_daily_hours(place))

    def test_route_window_rejects_closed_market(self):
        start = (24.1373, 120.6869)
        depart = datetime(2026, 12, 12, 19, tzinfo=main.TAIPEI_TZ)
        self.assertIsNone(main._route_score_and_schedule(
            [self.market], start, "步行", depart, depart + timedelta(hours=3), [60]))

    def test_tdx_proxy_502_diagnostic_not_claim_upstream_502(self):
        session = route_optimizer.TransitSession()
        session.enabled = True
        async def fail(**kwargs):
            raise HTTPException(502, "TDX 金鑰驗證失敗（HTTP 403）；請確認金鑰及帳號權限。")
        with patch.object(route_optimizer, "get_routes", side_effect=fail):
            result = asyncio.run(session.leg((24.1,120.6),(24.2,120.7),datetime(2026,12,12,17)))
        self.assertIsNone(result)
        self.assertEqual(session.failure_kind, "http_502")
        self.assertEqual(session.failure_stage, "token_auth")
        self.assertEqual(session.http_status, 502) # Proxy response, not TDX origin.

    def test_public_transit_times_are_not_claimed_verified(self):
        s = route_optimizer.TransitSession()
        s.enabled = True
        async def no_routes(**kwargs):
            return {"routes": [], "count": 0}
        with patch.object(route_optimizer, "get_routes", side_effect=no_routes):
            self.assertIsNone(asyncio.run(s.leg((24.1, 120.6), (24.2, 120.7), datetime(2026,12,12,17))))
        self.assertEqual(s.no_routes, 1)
        self.assertFalse(s.unknown_format)

if __name__ == "__main__": unittest.main()
