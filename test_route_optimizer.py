import asyncio
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from route_optimizer import extract_tdx_minutes, TransitSession, improve_public_transit_order


class RouteOptimizerTests(unittest.TestCase):
    def test_duration_parsing(self):
        self.assertEqual(extract_tdx_minutes({"duration_minutes": 38}), 38)
        self.assertEqual(extract_tdx_minutes({"summary": {"duration_seconds": 1201}}), 21)
        self.assertEqual(extract_tdx_minutes({"duration": "PT1H10M"}), 70)
        self.assertEqual(extract_tdx_minutes({"departure_time": "2026-12-12T08:00:00+08:00", "arrival_time": "2026-12-12T08:25:00+08:00"}), 25)
        self.assertIsNone(extract_tdx_minutes({"duration": 1800}))  # unknown unit
        self.assertIsNone(extract_tdx_minutes({"duration_minutes": -1}))
        self.assertIsNone(extract_tdx_minutes({"duration_minutes": "900"}))

    def test_leg_caching_and_failure(self):
        with patch.dict(os.environ, {"TDX_CLIENT_ID": "fake", "TDX_CLIENT_SECRET": "fake"}):
            session = TransitSession(max_calls=2)
            async def fake_routes(**kwargs):
                return {"routes": [{"duration_minutes": 32}]}
            with patch("route_optimizer.get_routes", new=fake_routes):
                now = datetime(2026, 12, 12, 12, 1, tzinfo=timezone(timedelta(hours=8)))
                a = asyncio.run(session.leg((25.0, 121.0), (25.1, 121.1), now))
                b = asyncio.run(session.leg((25.0, 121.0), (25.1, 121.1), now + timedelta(minutes=5)))
                self.assertEqual(a.minutes, 32)
                self.assertEqual(b.minutes, 32)
                self.assertEqual(session.calls, 1)

    def test_no_wrong_order_without_complete_tdx(self):
        a={"id":"a","lat":25.0,"lon":121.0,"category":"cafe"}
        b={"id":"b","lat":25.2,"lon":121.2,"category":"restaurant"}
        with patch.dict(os.environ, {"TDX_CLIENT_ID":"fake", "TDX_CLIENT_SECRET":"fake"}):
            s=TransitSession()
            async def missing(**kwargs): return {"routes": [{"duration": 1234}]}
            with patch("route_optimizer.get_routes",new=missing):
                start=datetime(2026,12,12,12,0,tzinfo=timezone(timedelta(hours=8)))
                order, improved=asyncio.run(improve_public_transit_order([a,b], (24.9,120.9), start, start+timedelta(hours=4), {"a":60,"b":60},s))
                self.assertEqual([p["id"] for p in order], ["a","b"])
                self.assertFalse(improved)
                self.assertTrue(s.unknown_format)

if __name__ == "__main__": unittest.main()
