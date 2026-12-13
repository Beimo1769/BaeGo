"""Optional TDX MaaS verification for BaeGo's public-transit itineraries.

Uses the existing transport_service.get_routes() (same credentials and caching).
Never asserts an unrecognized TDX response is a verified travel time.
API calls per plan are deliberately capped to avoid flooding MaaS.
"""
from __future__ import annotations

import asyncio
import math
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from fastapi import HTTPException

from transport_service import get_routes

MAX_TDX_CALLS_PER_PLAN = 7
TDX_LEG_TIMEOUT_SECONDS = 4.0


def _minutes(value: Any, unit: str) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and math.isfinite(value) and value >= 0:
        minutes = value / 60 if unit == "seconds" else value
        return math.ceil(minutes) if 0 < minutes <= 24 * 60 else None
    if isinstance(value, str):
        # ISO 8601 duration (PT1H12M20S), or hh:mm:ss (unambiguous units).
        s = value.strip()
        iso = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?", s, re.I)
        if iso and iso.group(0) != "PT":
            seconds = int(iso[1] or 0) * 3600 + int(iso[2] or 0) * 60 + float(iso[3] or 0)
            return math.ceil(seconds / 60) if 0 < seconds <= 86400 else None
        clock = re.fullmatch(r"(\d{1,2}):(\d{2}):(\d{2})", s)
        if clock and int(clock[2]) < 60 and int(clock[3]) < 60:
            seconds = int(clock[1]) * 3600 + int(clock[2]) * 60 + int(clock[3])
            return math.ceil(seconds / 60) if 0 < seconds <= 86400 else None
    return None


def _timestamp_delta(data: dict) -> int | None:
    for depart_key, arrive_key in (
        ("departure_time", "arrival_time"),
        ("departureTime", "arrivalTime"),
        ("start_time", "end_time"),
        ("startTime", "endTime"),
    ):
        a, b = data.get(depart_key), data.get(arrive_key)
        if not isinstance(a, str) or not isinstance(b, str):
            continue
        try:
            d1 = datetime.fromisoformat(a.replace("Z", "+00:00"))
            d2 = datetime.fromisoformat(b.replace("Z", "+00:00"))
            if (d1.tzinfo is None) != (d2.tzinfo is None):
                continue
            seconds = (d2 - d1).total_seconds()
            if 0 < seconds <= 86400:
                return math.ceil(seconds / 60)
        except ValueError:
            pass
    return None


def extract_tdx_minutes(route: dict) -> int | None:
    """Only accept explicit minute/second units or well-formed timestamps.

    A bare numeric `duration` is intentionally NOT interpreted: MaaS schema
    variations may use seconds rather than minutes.
    """
    if not isinstance(route, dict):
        return None
    objects = [route]
    for key in ("summary", "Summary", "route_summary", "routeSummary"):
        v = route.get(key)
        if isinstance(v, dict):
            objects.append(v)
    minute_fields = ("duration_minutes", "durationMinutes", "travel_time_minutes", "travelTimeMinutes", "total_minutes", "totalMinutes", "total_travel_time_minutes")
    second_fields = ("duration_seconds", "durationSeconds", "travel_time_seconds", "travelTimeSeconds", "total_seconds", "totalSeconds")
    for obj in objects:
        for k in minute_fields:
            ans = _minutes(obj.get(k), "minutes")
            if ans is not None:
                return ans
        for k in second_fields:
            ans = _minutes(obj.get(k), "seconds")
            if ans is not None:
                return ans
        for k in ("duration", "travelTime", "travel_time", "total_duration"):
            if isinstance(obj.get(k), str):
                ans = _minutes(obj[k], "seconds")
                if ans is not None:
                    return ans
        ans = _timestamp_delta(obj)
        if ans is not None:
            return ans
    return None


@dataclass
class Leg:
    minutes: int
    source: str


class TransitSession:
    def __init__(self, max_calls: int = MAX_TDX_CALLS_PER_PLAN):
        self.enabled = bool(os.getenv("TDX_CLIENT_ID", "").strip() and os.getenv("TDX_CLIENT_SECRET", "").strip())
        self.max_calls = max_calls
        self.calls = 0
        self.failed = False
        self.unknown_format = False
        self.no_routes = 0
        self.failure_kind: str | None = None
        self.failure_stage: str | None = None
        self.http_status: int | None = None
        self.cache: dict[tuple, Leg | None] = {}

    async def leg(self, origin, destination, when: datetime) -> Leg | None:
        if not self.enabled or self.failed:
            return None
        # A 15-minute bin balances schedule freshness against API pressure.
        moment = when.replace(minute=when.minute // 15 * 15, second=0, microsecond=0)
        key = (round(origin[0], 5), round(origin[1], 5), round(destination[0], 5), round(destination[1], 5), moment.isoformat())
        if key in self.cache:
            return self.cache[key]
        if self.calls >= self.max_calls:
            return None
        self.calls += 1
        try:
            response = await asyncio.wait_for(
                get_routes(
                    origin_lat=origin[0], origin_lon=origin[1],
                    destination_lat=destination[0], destination_lon=destination[1],
                    mode="all", top=3, gc=0.5,
                    depart=moment.replace(tzinfo=None).isoformat(timespec="seconds"),
                ), timeout=TDX_LEG_TIMEOUT_SECONDS,
            )
            alternatives = []
            for route in response.get("routes", []):
                minutes = extract_tdx_minutes(route)
                if minutes is not None:
                    alternatives.append(minutes)
            if alternatives:
                result = Leg(min(alternatives), "tdx_maas")
            else:
                if response.get("routes"):
                    self.unknown_format = True
                else:
                    self.no_routes += 1
                result = None
        except HTTPException as exc:
            self.failed = True
            self.http_status = exc.status_code
            # Proxy status != TDX upstream status. Preserve only safe codes.
            detail = str(exc.detail)
            if "金鑰驗證" in detail or "存取權杖" in detail:
                self.failure_stage = "token_auth"
            elif "拒絕存取" in detail or "權限" in detail:
                self.failure_stage = "permission"
            elif "查詢次數" in detail or "限制查詢頻率" in detail:
                self.failure_stage = "rate_limit"
            elif "逾時" in detail:
                self.failure_stage = "timeout"
            elif "路線查詢失敗" in detail or "MaaS" in detail:
                self.failure_stage = "routing_upstream"
            else:
                self.failure_stage = "proxy_or_unknown"
            self.failure_kind = f"http_{exc.status_code}"
            result = None
        except asyncio.TimeoutError:
            self.failed = True
            self.failure_kind = "timeout"
            self.failure_stage = "timeout"
            result = None
        except (ValueError, TypeError, KeyError):
            self.failed = True
            self.failure_kind = "invalid_response"
            self.failure_stage = "response_parsing"
            result = None
        self.cache[key] = result
        return result


async def improve_public_transit_order(ordered, start, departure, deadline, hints,
                                      session: TransitSession, date_flow=False, endpoint=None):
    """Compare a few plausible orders using all-verifiable MaaS legs.

    Never switch order based on a mix of confirmed and guessed journey times.
    The existing time-window optimizer remains the baseline and fallback.
    """
    if len(ordered) < 2 or not session.enabled:
        return ordered, False
    baseline = list(ordered)
    variants = [baseline]
    # Adjacent exchanges preserve most of the original itinerary.
    for i in range(len(baseline) - 1):
        alternate = baseline.copy()
        alternate[i], alternate[i + 1] = alternate[i + 1], alternate[i]
        variants.append(alternate)
    best_order = baseline
    best_time = None
    baseline_verified = False
    for variant in variants[:3]:
        if date_flow and not (variant[0].get("category") == "cafe" and variant[-1].get("category") == "restaurant"):
            continue
        current = departure
        position = start
        total = 0
        verified = True
        for stop in variant:
            leg = await session.leg(position, (stop["lat"], stop["lon"]), current)
            if leg is None:
                verified = False
                break
            current += timedelta(minutes=leg.minutes)
            # Other validations (opening hours, budgets) are in main.py.
            current += timedelta(minutes=int(hints.get(stop["id"]) or 60))
            total += leg.minutes
            position = (stop["lat"], stop["lon"])
        if verified and endpoint is not None:
            final_leg = await session.leg(position, endpoint, current)
            if final_leg is None:
                verified = False
            else:
                current += timedelta(minutes=final_leg.minutes)
                total += final_leg.minutes
        if verified and current <= deadline:
            if variant == baseline:
                baseline_verified = True
            if best_time is None or total < best_time:
                best_time = total
                best_order = variant
    # If baseline could not be verified, keep original selection rather than
    # comparing it to an unverifiable approximation.
    if not baseline_verified:
        return baseline, False
    return best_order, best_time is not None and best_order != baseline
