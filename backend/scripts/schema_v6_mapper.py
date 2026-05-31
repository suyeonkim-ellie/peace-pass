from __future__ import annotations

import html
import re
from typing import Any, Dict, List

from config import (
    COMPANION_TAG_THRESHOLD,
    CONTENT_TYPE_LABELS,
    STYLE_LABEL_BY_KEY,
    STYLE_TAG_THRESHOLD,
)


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = html.unescape(str(value))
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def category_from_content_type(content_type_id: str | None) -> str:
    return CONTENT_TYPE_LABELS.get(str(content_type_id or ""), "관광명소")


def tags_from_score_map(score_map: Dict[str, Any] | None, threshold: int) -> List[str]:
    if not score_map:
        return []
    result = []
    for key, value in score_map.items():
        try:
            if float(value) >= threshold:
                result.append(str(key))
        except (TypeError, ValueError):
            continue
    return sorted(set(result))


def build_checklist(old_place: Dict[str, Any]) -> List[str]:
    checklist: List[str] = []
    constraints = old_place.get("constraints") or {}

    if constraints.get("requiresIdCard") == "YES":
        checklist.append("신분 확인 서류 준비")
    elif constraints.get("requiresIdCard") == "UNKNOWN" and (old_place.get("isCorePlace") or old_place.get("isDMZ")):
        checklist.append("신분 확인 서류 필요 여부 확인")

    if constraints.get("requiresReservation") == "YES":
        checklist.append("사전 예약 여부 확인")
    elif constraints.get("requiresReservation") == "UNKNOWN" and (old_place.get("isCorePlace") or old_place.get("isDMZ")):
        checklist.append("예약 필요 여부 사전 확인")

    if constraints.get("shuttleRequired") == "YES":
        checklist.append("셔틀버스 운행 시간 확인")

    checklist.extend(["운영 여부 사전 확인", "편한 신발 준비"])
    # 중복 제거, 순서 유지
    seen = set()
    final = []
    for item in checklist:
        if item not in seen:
            seen.add(item)
            final.append(item)
    return final


def accessibility_sentence(old_place: Dict[str, Any]) -> str:
    accessibility = old_place.get("accessibility") or {}
    if not isinstance(accessibility, dict) or not accessibility:
        return ""
    yes_items = []
    labels = {
        "wheelchair": "휠체어 접근",
        "disabledParking": "장애인 주차",
        "disabledRestroom": "장애인 화장실",
        "stroller": "유모차 이동",
        "slope": "경사로",
        "elevator": "엘리베이터",
    }
    for key, label in labels.items():
        if accessibility.get(key) == "YES":
            yes_items.append(label)
    if not yes_items:
        return ""
    return "무장애 관련 정보로 " + ", ".join(yes_items) + " 가능성이 확인됩니다."


def build_rag_text_source(place_doc: Dict[str, Any], old_place: Dict[str, Any]) -> str:
    name = place_doc.get("name") or ""
    region = place_doc.get("region") or ""
    category = place_doc.get("category") or "관광명소"
    overview = clean_text(old_place.get("overview"))
    style_tags = place_doc.get("style_tags") or []
    companion_tags = place_doc.get("companion_tags") or []
    operating = clean_text(place_doc.get("operatingHours"))
    closed = clean_text(place_doc.get("closedDays"))
    checklist = place_doc.get("checklist") or []

    style_labels = [STYLE_LABEL_BY_KEY.get(t, t) for t in style_tags]

    parts = [f"{name}은(는) {region}에 위치한 {category}입니다."]
    if overview:
        parts.append(overview)
    if style_labels:
        parts.append("추천 스타일 태그: " + ", ".join(style_labels) + ".")
    if companion_tags:
        parts.append("동행자 적합 태그: " + ", ".join(companion_tags) + ".")
    if operating and operating != "정보확인필요":
        parts.append(f"운영시간: {operating}.")
    if closed and closed != "정보확인필요":
        parts.append(f"휴무일: {closed}.")
    acc = accessibility_sentence(old_place)
    if acc:
        parts.append(acc)
    if checklist:
        parts.append("방문 전 확인사항: " + ", ".join(checklist) + ".")
    return clean_text(" ".join(parts))


def build_v6_place_from_old(old_place: Dict[str, Any]) -> Dict[str, Any] | None:
    content_id = clean_text(old_place.get("contentId") or old_place.get("_id"))
    name = clean_text(old_place.get("name"))
    region = clean_text(old_place.get("region"))
    loc = old_place.get("location") or {}
    lat = loc.get("lat")
    lng = loc.get("lng")
    if not content_id or not name or not region or lat is None or lng is None:
        return None

    content_type_id = clean_text(old_place.get("contentTypeId"))
    category = clean_text(old_place.get("category")) or category_from_content_type(content_type_id)

    style_tags = tags_from_score_map(old_place.get("styleScores"), STYLE_TAG_THRESHOLD)
    companion_tags = tags_from_score_map(old_place.get("companionScores"), COMPANION_TAG_THRESHOLD)

    # 기존 CORE_PLACE를 새 구조에서는 isDMZ=True로 사용한다.
    is_dmz = bool(old_place.get("isDMZ") or old_place.get("isCorePlace") or old_place.get("placeRole") == "CORE_PLACE")
    if is_dmz and "historyPeace" not in style_tags:
        style_tags.append("historyPeace")
    if not style_tags:
        style_tags = ["historyPeace"] if is_dmz else ["natureEco"]
    if not companion_tags:
        companion_tags = ["family", "friend"]

    doc = {
        "contentId": content_id,
        "name": name,
        "category": category,
        "region": region,
        "isDMZ": is_dmz,
        "estimatedVisitMinutes": int(old_place.get("estimatedVisitMinutes") or 60),
        "imageUrl": clean_text(old_place.get("imageUrl")),
        "companion_tags": sorted(set(companion_tags)),
        "style_tags": sorted(set(style_tags)),
        "location": {"lat": float(lat), "lng": float(lng)},
        "operatingHours": clean_text(old_place.get("operatingHours")) or "정보확인필요",
        "closedDays": clean_text(old_place.get("closedDays")) or "정보확인필요",
        "checklist": build_checklist(old_place),
    }
    doc["rag_text_source"] = build_rag_text_source(doc, old_place)
    return doc


def build_relation_doc(from_place: Dict[str, Any], to_place: Dict[str, Any], distance_km: float) -> Dict[str, Any]:
    from_id = str(from_place["contentId"])
    to_id = str(to_place["contentId"])
    return {
        "relationId": f"{from_id}_{to_id}",
        "corePlaceContentId": from_id,
        "relatedContentId": to_id,
        "corePlaceName": from_place.get("name"),
        "relatedName": to_place.get("name"),
        "distanceKm": round(float(distance_km), 3),
        "isSameRegion": from_place.get("region") == to_place.get("region"),
    }
