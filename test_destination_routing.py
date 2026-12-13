"""Run without DB, keys or network: python -m unittest test_destination_routing.py"""
import asyncio
import os
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import main


class DestinationRoutingTests(unittest.TestCase):
    def setUp(self):
        self.start = (24.1373, 120.6869)
        self.dest = (24.1511, 120.6636)
        self.now = datetime.now(main.TAIPEI_TZ) + timedelta(hours=1)

    def test_short_transit_leg_is_walk(self):
        self.assertEqual(main.leg_mode(0.14, "大眾運輸"), "步行")
        self.assertEqual(main.leg_cost(0.14, "大眾運輸"), 0)
        self.assertGreaterEqual(main.estimate_travel_minutes(0.14, "大眾運輸"), 2)

    def test_final_leg_included_in_time_and_cost(self):
        a = {"id": "a", "lat": 24.1392, "lon": 120.683, "category": "shopping",
             "price_per_person": 20}
        self.assertGreater(main.transport_cost([a], self.start, "大眾運輸", self.dest),
                           main.transport_cost([a], self.start, "大眾運輸"))
        without = main._route_score_and_schedule([a], self.start, "大眾運輸", self.now,
                                                  self.now + timedelta(hours=3), [60])
        with_end = main._route_score_and_schedule([a], self.start, "大眾運輸", self.now,
                                                  self.now + timedelta(hours=3), [60], self.dest)
        self.assertGreater(with_end[0], without[0])
        self.assertGreater(with_end[2], without[2])

    def test_too_short_cannot_claim_arrival(self):
        result = main._route_score_and_schedule([], self.start, "步行", self.now,
                                                 self.now + timedelta(minutes=5), [], self.dest)
        self.assertIsNone(result)

    def test_short_endpoint_leg_is_walk_estimate(self):
        session = main.TransitSession(max_calls=0)
        result = asyncio.run(main.destination_transfer(self.start, (24.1377, 120.6869),
                                                       "大眾運輸", self.now, session))
        self.assertEqual(result["leg_transport_mode"], "步行")
        self.assertEqual(result["travel_time_source"], "estimated")
        self.assertEqual(session.calls, 0)

    def test_plan_contains_end_destination_and_arrival(self):
        spots = []
        for i, (name, cat, lat, lon) in enumerate([
            ("測試咖啡", "cafe", 24.1420, 120.6820),
            ("測試商店", "shopping", 24.1460, 120.6720),
            ("測試餐廳", "restaurant", 24.1490, 120.6660),
        ]):
            spots.append({"id": f"test{i}", "name": name, "category": cat,
                          "lat": lat, "lon": lon, "city": "臺中市", "indoor": True,
                          "price_per_person": 10, "price_is_estimate": True,
                          "source_type": "gov_attraction", "source": "government",
                          "service_time_info": None})
        req = main.PlanRequest(start_location="台中車站", destination="勤美",
                               transport="大眾運輸", budget="NT$ 2000", duration="6 小時",
                               preferences=["咖啡廳"], ai_mode="route", seed=3,
                               departure_time=self.now)
        with patch.object(main, 'refresh_government_places', return_value=spots), \
             patch.object(main, 'GEMINI_API_KEY', ''), \
             patch.dict(os.environ, {'TDX_CLIENT_ID':'', 'TDX_CLIENT_SECRET':''}):
            result = asyncio.run(main.create_plan(req))
        self.assertTrue(result['destination_reached'])
        self.assertIsNotNone(result['destination_leg'])
        self.assertEqual(result['destination_leg']['travel_time_source'], 'estimated')
        self.assertEqual(result['destination_mode'], 'area')
        self.assertEqual(result['destination_stay_minutes'], 45)
        self.assertGreater(datetime.fromisoformat(result['estimated_finish_time']),
                           datetime.fromisoformat(result['estimated_destination_arrival_time']))
        self.assertLessEqual(datetime.fromisoformat(result['estimated_finish_time']),
                             datetime.fromisoformat(result['requested_end_time']))
        self.assertGreater(result['cost_breakdown']['transport'], 0)
        self.assertEqual(result['destination']['name'], '勤美')
        for stop in result['stops']:
            if stop['leg_transport_mode'] == '步行':
                self.assertIn('步行約', stop['travel'])


    def test_endpoint_mode_does_not_add_dwell(self):
        req = main.PlanRequest(destination="勤美", destination_mode="endpoint")
        self.assertEqual(main._destination_mode(req, True), "endpoint")
        self.assertEqual(main._destination_mode(req, False), "explore")

    def test_night_markets_are_same_experience(self):
        self.assertEqual(main._experience_repeats([
            {"name": "忠孝路夜市", "category": "restaurant"},
            {"name": "中華路夜市", "category": "restaurant"},
        ]), 1)

    def test_preference_coverage_in_route_mode(self):
        def place(pid, name, cat, lat, lon):
            return {"id": pid, "name": name, "category": cat, "lat": lat, "lon": lon,
                    "price_per_person": 50, "fit": 1, "service_time_info": None}
        night1 = place("1", "忠孝路夜市", "restaurant", 24.131, 120.683)
        night2 = place("2", "中華路夜市", "restaurant", 24.142, 120.675)
        cafe = place("3", "咖啡館", "cafe", 24.145, 120.671)
        shop = place("4", "選物商店", "shopping", 24.148, 120.665)
        extra = place("5", "另一餐廳", "restaurant", 24.140, 120.680)
        result, _ = main._best_order_within_window(
            [night1, night2, extra], self.start, "大眾運輸", self.now,
            self.now + timedelta(hours=6), {}, alternatives=[cafe, shop],
            budget=2000, desired={"restaurant", "cafe", "shopping"},
            ai_mode="route", endpoint=self.dest,
        )
        self.assertEqual({p["category"] for p in result}, {"restaurant", "cafe", "shopping"})
        self.assertEqual(main._experience_repeats(result), 0)


if __name__ == '__main__':
    unittest.main()
