from __future__ import annotations

from pathlib import Path
import sys
from typing import Any, Dict, List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from config import (
    COMPANION_LABEL_BY_KEY,
    DURATION_RULES,
    PLACE_COLLECTION,
    RELATION_COLLECTION,
    STYLE_LABEL_BY_KEY,
)
from dry_run_recommendation_v6 import place_fit_score
from firestore_v6_repo import FirestoreV6Repo
from geo_utils import distance_between_places


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _truncate(text: str, max_chars: int) -> str:
    text = str(text or "").strip()
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 1].rstrip() + "…"


def _unique_by_content_id(places: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    result = []
    for p in places:
        cid = str(p.get("contentId") or "")
        if not cid or cid in seen:
            continue
        seen.add(cid)
        result.append(p)
    return result


def _bidirectional_lookup(raw_lookup: Dict[Tuple[str, str], float]) -> Dict[Tuple[str, str], float]:
    result: Dict[Tuple[str, str], float] = {}
    for (a, b), d in raw_lookup.items():
        if not a or not b:
            continue
        result[(str(a), str(b))] = float(d)
        result[(str(b), str(a))] = float(d)
    return result


def _distance(a: Dict[str, Any], b: Dict[str, Any], lookup: Dict[Tuple[str, str], float]) -> float | None:
    a_id = str(a.get("contentId") or "")
    b_id = str(b.get("contentId") or "")
    if (a_id, b_id) in lookup:
        return round(float(lookup[(a_id, b_id)]), 3)
    return distance_between_places(a, b)


def _candidate_record(
    place: Dict[str, Any],
    candidate_type: str,
    selected_styles: List[str],
    selected_companions: List[str],
    max_text_chars: int,
    nearest_seed_distance_km: float | None = None,
) -> Dict[str, Any]:
    style_tags = place.get("style_tags") or []
    companion_tags = place.get("companion_tags") or []
    style_match_count = len(set(style_tags).intersection(selected_styles))
    companion_match_count = len(set(companion_tags).intersection(selected_companions))

    return {
        "contentId": str(place.get("contentId") or ""),
        "name": place.get("name") or "",
        "category": place.get("category") or "",
        "region": place.get("region") or "",
        "isDMZ": bool(place.get("isDMZ")),
        "candidateType": candidate_type,
        "fitScore": _as_float(place.get("_score")),
        "styleMatchScore": _as_float(place.get("_styleMatchScore")),
        "companionMatchScore": _as_float(place.get("_companionMatchScore")),
        "styleMatchCount": style_match_count,
        "companionMatchCount": companion_match_count,
        "style_tags": style_tags,
        "companion_tags": companion_tags,
        "estimatedVisitMinutes": int(_as_float(place.get("estimatedVisitMinutes"), 60.0)),
        "imageUrl": place.get("imageUrl") or "",
        "operatingHours": place.get("operatingHours") or "",
        "closedDays": place.get("closedDays") or "",
        "checklist": place.get("checklist") or [],
        "rag_text_source": _truncate(place.get("rag_text_source") or "", max_text_chars),
        "nearestSeedDistanceKm": nearest_seed_distance_km,
    }


def build_hybrid_candidate_context(
    region: str,
    style_keys: List[str],
    companion_keys: List[str],
    duration: str,
    max_core_candidates: int = 5,
    max_theme_candidates: int = 10,
    max_filler_candidates: int = 8,
    filler_radius_km: float = 8.0,
    max_total_candidates: int = 20,
    max_text_chars: int = 500,
) -> Dict[str, Any]:
    """
    Gemini가 코스를 직접 조합할 수 있도록 제한된 후보군과 거리 행렬을 만든다.

    후보 종류:
    - CORE_DMZ: isDMZ=True인 핵심 장소
    - THEME_MATCH: 사용자 style/companion 조건과 잘 맞는 장소
    - FILLER_NEARBY: 테마 점수는 낮을 수 있지만 핵심/테마 후보와 가까운 경유 후보
    """
    if duration not in DURATION_RULES:
        raise ValueError(f"지원하지 않는 duration입니다: {duration}")

    repo = FirestoreV6Repo(place_collection=PLACE_COLLECTION, relation_collection=RELATION_COLLECTION)
    places = repo.list_places(region=region)
    if not places:
        raise RuntimeError(f"places에 해당 region 데이터가 없습니다: {region}")

    relation_lookup = _bidirectional_lookup(repo.relation_lookup_by_region(region))

    # 점수 계산은 기존 v6 추천 로직과 동일하게 맞춘다.
    for p in places:
        place_fit_score(p, style_keys, companion_keys)

    with_location = [p for p in places if p.get("location") and p.get("location", {}).get("lat") is not None and p.get("location", {}).get("lng") is not None]
    if not with_location:
        raise RuntimeError(f"location이 있는 places가 없습니다: {region}")

    core_pool = sorted([p for p in with_location if p.get("isDMZ")], key=lambda p: p.get("_score", 0), reverse=True)
    non_core = [p for p in with_location if not p.get("isDMZ")]
    theme_pool = sorted(non_core, key=lambda p: (p.get("_score", 0), p.get("_styleMatchScore", 0)), reverse=True)

    core_candidates = core_pool[:max_core_candidates]
    theme_candidates = [p for p in theme_pool if p.get("contentId") not in {c.get("contentId") for c in core_candidates}][:max_theme_candidates]

    seed_places = _unique_by_content_id(core_candidates + theme_candidates[: max(3, min(6, len(theme_candidates)))])
    filler_scored = []
    used = {str(p.get("contentId")) for p in core_candidates + theme_candidates}
    for p in non_core:
        cid = str(p.get("contentId") or "")
        if not cid or cid in used:
            continue
        distances = []
        for seed in seed_places:
            d = _distance(p, seed, relation_lookup)
            if d is not None:
                distances.append(d)
        if not distances:
            continue
        min_d = min(distances)
        if min_d <= filler_radius_km:
            filler_scored.append((min_d, -float(p.get("_score", 0)), p))
    filler_scored.sort(key=lambda x: (x[0], x[1]))
    filler_candidates = [p for _, _, p in filler_scored[:max_filler_candidates]]

    candidate_places = _unique_by_content_id(core_candidates + theme_candidates + filler_candidates)

    # 후보가 너무 적으면 같은 region 내 점수 상위 장소로 채운다.
    if len(candidate_places) < min(max_total_candidates, int(DURATION_RULES[duration]["targetPlaceCount"]) + 4):
        existing = {str(p.get("contentId")) for p in candidate_places}
        for p in sorted(with_location, key=lambda x: x.get("_score", 0), reverse=True):
            if str(p.get("contentId")) in existing:
                continue
            candidate_places.append(p)
            existing.add(str(p.get("contentId")))
            if len(candidate_places) >= max_total_candidates:
                break

    candidate_places = candidate_places[:max_total_candidates]
    candidate_ids = {str(p.get("contentId")) for p in candidate_places}

    # candidateType 및 nearestSeedDistance 계산
    core_ids = {str(p.get("contentId")) for p in core_candidates}
    theme_ids = {str(p.get("contentId")) for p in theme_candidates}
    filler_ids = {str(p.get("contentId")) for p in filler_candidates}
    candidate_records = []
    for p in candidate_places:
        cid = str(p.get("contentId"))
        if cid in core_ids:
            ctype = "CORE_DMZ"
        elif cid in theme_ids:
            ctype = "THEME_MATCH"
        elif cid in filler_ids:
            ctype = "FILLER_NEARBY"
        else:
            ctype = "REGION_BACKFILL"
        nearest = None
        if ctype == "FILLER_NEARBY" and seed_places:
            distances = [_distance(p, s, relation_lookup) for s in seed_places]
            distances = [d for d in distances if d is not None]
            nearest = round(min(distances), 3) if distances else None
        candidate_records.append(_candidate_record(p, ctype, style_keys, companion_keys, max_text_chars, nearest))

    # 후보들 사이의 거리 행렬. Firestore relation이 있으면 사용하고, 없으면 location으로 보완한다.
    distance_matrix = []
    place_by_id = {str(p.get("contentId")): p for p in candidate_places}
    ids = list(place_by_id.keys())
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a = place_by_id[ids[i]]
            b = place_by_id[ids[j]]
            d = _distance(a, b, relation_lookup)
            if d is None:
                continue
            distance_matrix.append({
                "fromContentId": ids[i],
                "toContentId": ids[j],
                "fromName": a.get("name") or "",
                "toName": b.get("name") or "",
                "distanceKm": round(float(d), 3),
            })

    rule = DURATION_RULES[duration]
    return {
        "request": {
            "region": region,
            "styles": [STYLE_LABEL_BY_KEY.get(k, k) for k in style_keys],
            "styleKeys": style_keys,
            "companions": [COMPANION_LABEL_BY_KEY.get(k, k) for k in companion_keys],
            "companionKeys": companion_keys,
            "duration": duration,
        },
        "durationRule": {
            "targetPlaceCount": int(rule["targetPlaceCount"]),
            "minCorePlaceCount": int(rule["minCorePlaceCount"]),
            "targetCorePlaceCount": int(rule["targetCorePlaceCount"]),
            "maxTotalDistanceKm": float(rule["maxTotalDistanceKm"]),
            "dayPlaceCounts": list(rule["dayPlaceCounts"]),
        },
        "candidatePolicy": {
            "candidateTypes": {
                "CORE_DMZ": "DMZ/평화 핵심 장소. 최소 1개 이상 포함해야 한다.",
                "THEME_MATCH": "사용자가 선택한 style/companion 조건과 잘 맞는 장소.",
                "FILLER_NEARBY": "테마 일치도는 낮을 수 있지만 동선 효율을 높이는 가까운 경유 후보.",
                "REGION_BACKFILL": "후보 수 부족을 막기 위한 같은 지역 보조 후보.",
            },
            "tradeoffRule": "테마 적합도와 이동거리 사이에서 절충한다. 다만 region, 장소 수, 최소 DMZ, 최대 이동거리 조건은 반드시 지킨다.",
            "costHint": "낮을수록 좋음: routeCost = totalDistanceKm * 2 + fillerCount * 5 - themeStrongCount * 4 - dmzCount * 6",
            "backendValidation": "Gemini 결과는 백엔드에서 장소 ID, 장소 수, DMZ 포함, 거리 조건을 다시 검증한다.",
        },
        "candidates": candidate_records,
        "distanceMatrix": distance_matrix,
        "candidateStats": {
            "totalRegionPlacesWithLocation": len(with_location),
            "coreCandidates": len([c for c in candidate_records if c["candidateType"] == "CORE_DMZ"]),
            "themeCandidates": len([c for c in candidate_records if c["candidateType"] == "THEME_MATCH"]),
            "fillerCandidates": len([c for c in candidate_records if c["candidateType"] == "FILLER_NEARBY"]),
            "distanceEdges": len(distance_matrix),
        },
    }


def _matrix_lookup(context: Dict[str, Any]) -> Dict[Tuple[str, str], float]:
    lookup: Dict[Tuple[str, str], float] = {}
    for edge in context.get("distanceMatrix") or []:
        a = str(edge.get("fromContentId") or "")
        b = str(edge.get("toContentId") or "")
        d = edge.get("distanceKm")
        if not a or not b or d is None:
            continue
        lookup[(a, b)] = float(d)
        lookup[(b, a)] = float(d)
    return lookup


def validate_gemini_plan(plan: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
    """
    Gemini가 만든 코스를 백엔드에서 검증한다.
    검증 실패 시 프론트/서비스에서는 이 결과를 그대로 쓰지 말고 재시도 또는 규칙 기반 fallback을 사용한다.
    """
    candidates = {str(c["contentId"]): c for c in context.get("candidates") or []}
    rule = context["durationRule"]
    errors: List[str] = []

    selected_ids = [str(x) for x in (plan.get("selectedPlaceIds") or [])]
    if not selected_ids:
        # selectedPlaceIds가 비어 있으면 dayPlans에서 복구 시도
        for day in plan.get("dayPlans") or []:
            for pid in day.get("placeIds") or []:
                selected_ids.append(str(pid))

    if len(selected_ids) != len(set(selected_ids)):
        errors.append("selectedPlaceIds에 중복 장소가 있습니다.")

    unknown = [pid for pid in selected_ids if pid not in candidates]
    if unknown:
        errors.append(f"후보에 없는 contentId가 포함되었습니다: {unknown}")

    target_count = int(rule["targetPlaceCount"])
    if len(selected_ids) != target_count:
        errors.append(f"장소 수가 duration 목표와 다릅니다. expected={target_count}, actual={len(selected_ids)}")

    core_count = sum(1 for pid in selected_ids if candidates.get(pid, {}).get("isDMZ"))
    min_core = int(rule["minCorePlaceCount"])
    if core_count < min_core:
        errors.append(f"isDMZ=true 장소가 부족합니다. min={min_core}, actual={core_count}")

    expected_day_counts = list(rule.get("dayPlaceCounts") or [])
    day_plans = plan.get("dayPlans") or []
    if expected_day_counts and day_plans:
        actual_day_counts = [len(day.get("placeIds") or []) for day in day_plans]
        if actual_day_counts != expected_day_counts:
            errors.append(f"day별 장소 수가 다릅니다. expected={expected_day_counts}, actual={actual_day_counts}")

    lookup = _matrix_lookup(context)
    total_distance = 0.0
    missing_edges = []
    for a, b in zip(selected_ids, selected_ids[1:]):
        d = lookup.get((a, b))
        if d is None:
            missing_edges.append(f"{a}->{b}")
        else:
            total_distance += float(d)
    total_distance = round(total_distance, 3)
    if missing_edges:
        errors.append(f"거리 데이터가 없는 구간이 있습니다: {missing_edges}")

    max_dist = float(rule["maxTotalDistanceKm"])
    if total_distance > max_dist:
        errors.append(f"총 이동거리가 maxTotalDistanceKm를 초과했습니다. {total_distance} > {max_dist}")

    return {
        "isValid": len(errors) == 0,
        "errors": errors,
        "computedTotalDistanceKm": total_distance,
        "corePlaceCount": core_count,
        "selectedPlaceIds": selected_ids,
    }
