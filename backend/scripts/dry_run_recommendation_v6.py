from __future__ import annotations

from pathlib import Path
import sys
import argparse
import itertools
import json
import re
from typing import Dict, List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from config import (
    COMPANION_KEY_MAP,
    COMPANION_LABEL_BY_KEY,
    DURATION_RULES,
    PLACE_COLLECTION,
    RELATION_COLLECTION,
    STYLE_KEY_MAP,
    STYLE_LABEL_BY_KEY,
)
from firestore_v6_repo import FirestoreV6Repo
from geo_utils import distance_between_places, distance_score, split_route_by_day


def split_multi(value: str) -> List[str]:
    raw = str(value or "").strip()
    if not raw:
        return []
    parts = re.split(r"[,，/|+]", raw)
    return [p.strip() for p in parts if p.strip()]


def normalize_one(value: str, mapping: Dict[str, str], label: str) -> str:
    value = str(value).strip()
    if value in mapping.values():
        return value
    if value in mapping:
        return mapping[value]
    compact = value.replace(" ", "")
    for k, v in mapping.items():
        if compact == k.replace(" ", ""):
            return v
    raise ValueError(f"지원하지 않는 {label}: {value}")


def normalize_multi(value: str, mapping: Dict[str, str], label: str) -> List[str]:
    result = []
    for token in split_multi(value):
        key = normalize_one(token, mapping, label)
        if key not in result:
            result.append(key)
    if not result:
        raise ValueError(f"{label} 값이 비어 있습니다.")
    return result


def tag_match_score(place_tags: List[str], selected: List[str]) -> float:
    if not selected:
        return 50.0
    tags = set(place_tags or [])
    if not tags:
        return 50.0
    matched = len(tags.intersection(selected))
    return round(matched / len(selected) * 100.0, 2)


def place_fit_score(place: Dict, style_keys: List[str], companion_keys: List[str]) -> float:
    style_score = tag_match_score(place.get("style_tags") or [], style_keys)
    companion_score = tag_match_score(place.get("companion_tags") or [], companion_keys)
    dmz_bonus = 100.0 if place.get("isDMZ") else 60.0
    score = style_score * 0.45 + companion_score * 0.35 + dmz_bonus * 0.20
    place["_styleMatchScore"] = style_score
    place["_companionMatchScore"] = companion_score
    place["_dmzBonusScore"] = dmz_bonus
    place["_score"] = round(score, 2)
    return place["_score"]


def relation_lookup(relations: List[Dict]) -> Dict[Tuple[str, str], float]:
    lookup: Dict[Tuple[str, str], float] = {}
    for r in relations:
        a = str(r.get("corePlaceContentId") or "")
        b = str(r.get("relatedContentId") or "")
        d = r.get("distanceKm")
        if not a or not b or d is None:
            continue
        try:
            lookup[(a, b)] = float(d)
            lookup[(b, a)] = float(d)
        except (TypeError, ValueError):
            pass
    return lookup


def get_distance(a: Dict, b: Dict, lookup: Dict[Tuple[str, str], float]) -> float | None:
    a_id = str(a.get("contentId"))
    b_id = str(b.get("contentId"))
    if (a_id, b_id) in lookup:
        return lookup[(a_id, b_id)]
    return distance_between_places(a, b)


def order_nearest(places: List[Dict], lookup: Dict[Tuple[str, str], float]) -> List[Dict]:
    if not places:
        return []
    remaining = list(places)
    core = [p for p in remaining if p.get("isDMZ")]
    start = max(core or remaining, key=lambda p: p.get("_score", 0))
    route = [start]
    remaining.remove(start)
    while remaining:
        current = route[-1]
        candidates = []
        for p in remaining:
            d = get_distance(current, p, lookup)
            candidates.append((d if d is not None else 10**9, -p.get("_score", 0), p))
        candidates.sort(key=lambda x: (x[0], x[1]))
        nxt = candidates[0][2]
        route.append(nxt)
        remaining.remove(nxt)
    return route


def total_distance(places: List[Dict], lookup: Dict[Tuple[str, str], float]) -> float | None:
    if len(places) <= 1:
        return 0.0
    total = 0.0
    for a, b in zip(places, places[1:]):
        d = get_distance(a, b, lookup)
        if d is None:
            return None
        total += d
    return round(total, 3)


def core_count_score(core_count: int, min_core: int, target_core: int) -> float:
    if core_count < min_core:
        return 0.0
    if core_count >= target_core:
        return 100.0
    return 70.0


def place_count_score(actual: int, target: int) -> float:
    return round(min(100.0, actual / target * 100.0), 2) if target else 0.0


def build_courses(region: str, style_keys: List[str], companion_keys: List[str], duration: str, top_pool: int = 12) -> List[Dict]:
    repo = FirestoreV6Repo(place_collection=PLACE_COLLECTION, relation_collection=RELATION_COLLECTION)
    rule = DURATION_RULES[duration]
    places = repo.list_places(region=region)
    relations = repo.relation_lookup_by_region(region)
    lookup = relations

    for p in places:
        place_fit_score(p, style_keys, companion_keys)

    core_places = sorted([p for p in places if p.get("isDMZ")], key=lambda p: p.get("_score", 0), reverse=True)
    non_core_places = sorted([p for p in places if not p.get("isDMZ")], key=lambda p: p.get("_score", 0), reverse=True)
    if not core_places:
        return []

    min_core = int(rule["minCorePlaceCount"])
    target_core = int(rule["targetCorePlaceCount"])
    target_count = int(rule["targetPlaceCount"])
    max_distance = float(rule["maxTotalDistanceKm"])

    candidate_courses = []
    core_counts = sorted(set([min_core, min(target_core, len(core_places))]))
    for core_count in core_counts:
        if core_count < min_core or core_count > len(core_places):
            continue
        related_count = max(0, target_count - core_count)
        for core_combo in itertools.combinations(core_places[:max(4, target_core + 2)], core_count):
            # related는 점수 상위 풀에서 조합한다.
            pool = [p for p in non_core_places if p.get("contentId") not in {c.get("contentId") for c in core_combo}]
            pool = pool[:top_pool]
            related_combos = list(itertools.combinations(pool, min(related_count, len(pool)))) if related_count > 0 else [()]
            for rel_combo in related_combos:
                course_places = list(core_combo) + list(rel_combo)
                ordered = order_nearest(course_places, lookup)
                dist = total_distance(ordered, lookup)
                if dist is None or dist > max_distance:
                    continue
                fit = round(sum(float(p.get("_score", 0)) for p in ordered) / len(ordered), 2) if ordered else 0.0
                dist_score = distance_score(dist, max_distance)
                core_score = core_count_score(sum(1 for p in ordered if p.get("isDMZ")), min_core, target_core)
                count_score = place_count_score(len(ordered), target_count)
                final = round(fit * 0.40 + dist_score * 0.40 + core_score * 0.10 + count_score * 0.10, 2)
                candidate_courses.append({
                    "courseScore": final,
                    "placeFitScore": fit,
                    "distanceScore": dist_score,
                    "corePlaceCountScore": core_score,
                    "placeCountScore": count_score,
                    "totalDistanceKm": dist,
                    "maxTotalDistanceKm": max_distance,
                    "places": ordered,
                    "days": split_route_by_day(ordered, rule["dayPlaceCounts"]),
                    "rule": rule,
                    "distanceRelationCount": len(relations),
                })
    candidate_courses.sort(key=lambda c: c["courseScore"], reverse=True)
    return candidate_courses


def to_payload(course: Dict, region: str, style_keys: List[str], companion_keys: List[str], duration: str) -> Dict:
    return {
        "request": {
            "region": region,
            "styles": [STYLE_LABEL_BY_KEY.get(k, k) for k in style_keys],
            "companions": [COMPANION_LABEL_BY_KEY.get(k, k) for k in companion_keys],
            "duration": duration,
        },
        "scoreEvidence": {
            "courseScore": course["courseScore"],
            "placeFitScore": course["placeFitScore"],
            "distanceScore": course["distanceScore"],
            "corePlaceCountScore": course["corePlaceCountScore"],
            "placeCountScore": course["placeCountScore"],
            "totalDistanceKm": course["totalDistanceKm"],
            "maxTotalDistanceKm": course["maxTotalDistanceKm"],
        },
        "places": [
            {
                "order": idx,
                "contentId": p.get("contentId"),
                "name": p.get("name"),
                "category": p.get("category"),
                "region": p.get("region"),
                "isDMZ": p.get("isDMZ"),
                "style_tags": p.get("style_tags"),
                "companion_tags": p.get("companion_tags"),
                "address": p.get("address", ""),
                "rag_text_source": p.get("rag_text_source", ""),
                "score": p.get("_score"),
            }
            for idx, p in enumerate(course["places"], start=1)
        ],
        "days": [
            {
                "day": d["day"],
                "places": [p.get("name") for p in d["places"]],
            }
            for d in course.get("days", [])
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--region", required=True)
    parser.add_argument("--styles", default=None)
    parser.add_argument("--style", default=None)
    parser.add_argument("--companions", default=None)
    parser.add_argument("--companion", default=None)
    parser.add_argument("--duration", required=True, choices=list(DURATION_RULES.keys()))
    parser.add_argument("--print-rag-payload", action="store_true")
    args = parser.parse_args()

    styles_arg = args.styles if args.styles is not None else args.style
    companions_arg = args.companions if args.companions is not None else args.companion
    style_keys = normalize_multi(styles_arg, STYLE_KEY_MAP, "style/styles")
    companion_keys = normalize_multi(companions_arg, COMPANION_KEY_MAP, "companion/companions")

    courses = build_courses(args.region, style_keys, companion_keys, args.duration)
    if not courses:
        print("[NO COURSE] 추천 후보를 만들지 못했습니다.")
        return

    best = courses[0]
    print("[BEST COURSE]")
    print(f"- region: {args.region}")
    print(f"- duration: {args.duration}")
    print(f"- score: {best['courseScore']}")
    print(f"- totalDistanceKm: {best['totalDistanceKm']} / max={best['maxTotalDistanceKm']}")
    print(f"- distance relation count: {best['distanceRelationCount']}")
    for idx, p in enumerate(best["places"], start=1):
        print(f"  {idx}. {p.get('name')} / isDMZ={p.get('isDMZ')} / score={p.get('_score')} / tags={p.get('style_tags')}")

    if args.print_rag_payload:
        print("\n[RAG PAYLOAD]")
        print(json.dumps(to_payload(best, args.region, style_keys, companion_keys, args.duration), ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
