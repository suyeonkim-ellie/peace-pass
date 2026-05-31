from __future__ import annotations

import math
from typing import Dict, List, Optional
from config import REGION_GROUPS, REGIONS


def region_group_of(region: str) -> Optional[str]:
    for group, regions in REGION_GROUPS.items():
        if region in regions:
            return group
    return None


def resolve_regions(region: str | None = None, region_group: str | None = None) -> List[str]:
    if region:
        if region not in REGIONS:
            raise ValueError(f"지원하지 않는 region입니다: {region}")
        return [region]
    if region_group:
        if region_group not in REGION_GROUPS:
            raise ValueError(f"지원하지 않는 regionGroup입니다: {region_group}")
        return list(REGION_GROUPS[region_group])
    return list(REGIONS)


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0088
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return r * c


def place_lat_lng(place: Dict) -> tuple[float, float] | None:
    loc = place.get("location") or {}
    lat = loc.get("lat")
    lng = loc.get("lng")
    try:
        if lat is None or lng is None:
            return None
        return float(lat), float(lng)
    except (TypeError, ValueError):
        return None


def distance_between_places(a: Dict, b: Dict) -> float | None:
    aa = place_lat_lng(a)
    bb = place_lat_lng(b)
    if not aa or not bb:
        return None
    return round(haversine_km(aa[0], aa[1], bb[0], bb[1]), 3)


def distance_score(total_distance_km: float, max_total_distance_km: float) -> float:
    if max_total_distance_km <= 0:
        return 0.0
    if total_distance_km > max_total_distance_km:
        return 0.0
    return round(max(0.0, 100.0 * (1.0 - total_distance_km / max_total_distance_km)), 2)


def split_route_by_day(places: List[Dict], day_place_counts: List[int]) -> List[Dict]:
    days = []
    cursor = 0
    for idx, count in enumerate(day_place_counts, start=1):
        day_places = places[cursor:cursor + count]
        cursor += count
        days.append({"day": idx, "places": day_places})
    if cursor < len(places):
        if days:
            days[-1]["places"].extend(places[cursor:])
        else:
            days.append({"day": 1, "places": places[cursor:]})
    return days


def distance_score_by_max(total_distance_km: float, max_total_distance_km: float) -> float:
    return distance_score(total_distance_km, max_total_distance_km)


def total_route_distance_km(places: List[Dict]) -> Optional[float]:
    if len(places) < 2:
        return 0.0
    total = 0.0
    for i in range(len(places) - 1):
        d = distance_between_places(places[i], places[i + 1])
        if d is None:
            return None
        total += d
    return round(total, 3)


def order_places_by_nearest_neighbor(places: List[Dict]) -> List[Dict]:
    """최근접 이웃 알고리즘으로 이동 거리가 짧은 순서로 정렬."""
    if len(places) <= 1:
        return list(places)

    unvisited = list(places)
    ordered = [unvisited.pop(0)]

    while unvisited:
        last = ordered[-1]
        last_pos = place_lat_lng(last)
        if not last_pos:
            ordered.append(unvisited.pop(0))
            continue

        best_idx = 0
        best_dist = float("inf")
        for i, candidate in enumerate(unvisited):
            pos = place_lat_lng(candidate)
            if pos:
                d = haversine_km(last_pos[0], last_pos[1], pos[0], pos[1])
                if d < best_dist:
                    best_dist = d
                    best_idx = i

        ordered.append(unvisited.pop(best_idx))

    return ordered
