from __future__ import annotations

# 실행 위치가 프로젝트 루트이든 backend/scripts이든 import가 깨지지 않게 한다.
from pathlib import Path
import sys
_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import html
import re
from typing import Any, Dict, Iterable, List, Optional

from config import (
    ALLOWED_CONTENT_TYPE_IDS,
    COMPANION_KEY_MAP,
    CONTENT_TYPE_LABELS,
    PLACE_NAME_KEEP_KEYWORDS,
    PLACE_ROLE_CORE,
    PLACE_ROLE_RELATED,
    REGIONS,
    TITLE_HARD_REJECT_PHRASES,
    TITLE_REJECT_KEYWORDS,
)
from geo_utils import infer_region_from_address, region_group_of

TAG_KEYWORDS = {
    "DMZ": ["dmz", "디엠지", "비무장", "민통선", "전망대", "땅굴", "통일", "평화"],
    "역사": ["역사", "전적", "전쟁", "유적", "성", "박물관", "기념", "호국", "노동당사"],
    "평화": ["평화", "통일", "접경", "전망대"],
    "자연": ["생태", "숲", "호수", "강", "산", "폭포", "습지", "용늪", "둘레길"],
    "체험": ["체험", "케이블카", "레일", "전시", "탐방"],
    "사진명소": ["전망", "출렁", "공원", "호수", "풍경", "사진", "야경"],
}


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value)
    text = html.unescape(text)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def get_any(*maps: Dict[str, Any], keys: Iterable[str], default: Any = "") -> Any:
    for m in maps:
        if not m:
            continue
        for key in keys:
            value = m.get(key)
            if value not in (None, "", [], {}):
                return value
    return default


def to_float(value: Any) -> Optional[float]:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def title_of(row: Dict[str, Any]) -> str:
    return clean_text(get_any(row, keys=["title", "name", "facltNm", "rlteTatsNm", "rlteTarNm"], default=""))


def content_type_id_of(row: Dict[str, Any]) -> str:
    return str(get_any(row, keys=["contenttypeid", "contentTypeId", "contenttypeId"], default="")).strip()


def looks_like_course_or_article_title(name: str) -> bool:
    name = clean_text(name)
    if not name:
        return True

    lower_name = name.lower()

    # 아래 문구는 실제 장소명보다 코스/기사형 제목일 가능성이 매우 높다.
    if any(phrase.lower() in lower_name for phrase in TITLE_HARD_REJECT_PHRASES):
        return True

    # 제목이 길어도 실제 관광지명에서 자주 쓰이는 단어가 있으면 보존한다.
    # 예: "철원 평화전망대 (한탄강 유네스코 세계지질공원)", "대암산 용늪 (강원평화지역 국가지질공원)"
    if any(keyword in name for keyword in PLACE_NAME_KEEP_KEYWORDS):
        return False

    # 명확한 코스/기사형 제목 제거
    if any(keyword.lower() in lower_name for keyword in TITLE_REJECT_KEYWORDS):
        if len(name) >= 12 or " " in name:
            return True

    # 문장형 제목 패턴: 공백이 많고 조사/동사가 섞인 경우
    word_count = len(name.split())
    sentence_markers = ["에서", "으로", "만나는", "즐기는", "둘러보는", "떠나는", "따라"]
    if word_count >= 4 and any(marker in name for marker in sentence_markers):
        return True

    # 너무 긴 제목은 실제 관광지명보다 코스명/콘텐츠명일 가능성이 높다.
    # 단, 위의 PLACE_NAME_KEEP_KEYWORDS를 통과한 실제 장소명은 여기까지 오지 않는다.
    if len(name) >= 34 and word_count >= 5:
        return True

    return False


def is_actual_place_candidate(row: Dict[str, Any]) -> bool:
    content_type_id = content_type_id_of(row)
    name = title_of(row)
    if content_type_id and content_type_id not in ALLOWED_CONTENT_TYPE_IDS:
        return False
    if looks_like_course_or_article_title(name):
        return False
    return True


def has_location(row: Dict[str, Any]) -> bool:
    lat = to_float(get_any(row, keys=["mapy", "lat", "latitude"], default=None))
    lng = to_float(get_any(row, keys=["mapx", "lng", "lon", "longitude"], default=None))
    return lat is not None and lng is not None



def extract_tags(name: str, overview: str) -> List[str]:
    base = f"{name} {overview}".lower()
    tags = []
    for tag, keywords in TAG_KEYWORDS.items():
        if any(keyword.lower() in base for keyword in keywords):
            tags.append(tag)
    return tags or ["관광"]


def style_scores(name: str, overview: str, place_role: str, core_type: str | None = None) -> Dict[str, int]:
    text = f"{name} {overview}".lower()
    score = {
        "historyPeace": 45,
        "natureEco": 45,
        "quiet": 45,
        "experience": 45,
        "photo": 45,
    }
    if any(k in text for k in ["dmz", "비무장", "민통선", "땅굴", "전망대", "통일", "평화", "전적", "전쟁", "유적", "성"]):
        score["historyPeace"] += 35
        score["photo"] += 10
    if any(k in text for k in ["생태", "숲", "호수", "강", "산", "폭포", "습지", "용늪", "공원", "둘레길"]):
        score["natureEco"] += 35
        score["quiet"] += 15
        score["photo"] += 15
    if any(k in text for k in ["체험", "케이블카", "레일", "전시", "박물관", "탐방"]):
        score["experience"] += 25
    if any(k in text for k in ["전망", "출렁", "사진", "야경", "풍경"]):
        score["photo"] += 25
    if place_role == PLACE_ROLE_CORE:
        score["historyPeace"] += 10
        if core_type == "BORDER_ECO":
            score["natureEco"] += 15
    return {k: max(0, min(100, v)) for k, v in score.items()}


def companion_scores(name: str, overview: str) -> Dict[str, int]:
    text = f"{name} {overview}".lower()
    score = {
        "solo": 55,
        "family": 60,
        "friend": 60,
        "couple": 55,
        "senior": 55,
        "child": 55,
    }
    if any(k in text for k in ["박물관", "전시", "공원", "체험", "생태", "평화", "통일"]):
        score["family"] += 15
        score["child"] += 10
    if any(k in text for k in ["전망", "사진", "카페", "호수", "공원"]):
        score["couple"] += 15
        score["friend"] += 10
    if any(k in text for k in ["산", "등산", "트레킹", "둘레길"]):
        score["senior"] -= 10
        score["child"] -= 10
        score["friend"] += 10
    if any(k in text for k in ["주차", "전망대", "박물관", "공원"]):
        score["senior"] += 10
    return {k: max(0, min(100, v)) for k, v in score.items()}


def estimate_visit_minutes(content_type_id: str, name: str, overview: str) -> int:
    text = f"{name} {overview}"
    if content_type_id == "14":
        return 90
    if any(k in text for k in ["땅굴", "박물관", "전망대", "케이블카", "체험", "전시"]):
        return 90
    if any(k in text for k in ["둘레길", "트레킹", "산", "습지", "용늪"]):
        return 120
    return 60


def build_constraints(name: str, overview: str, intro: Dict[str, Any]) -> Dict[str, Any]:
    text = f"{name} {overview} {clean_text(intro)}"
    requires_id = "YES" if any(k in text for k in ["신분증", "신분 확인", "출입신청", "민통선"]) else "UNKNOWN"
    requires_res = "YES" if any(k in text for k in ["예약", "사전 신청", "출입신청"]) else "UNKNOWN"
    shuttle = "YES" if any(k in text for k in ["셔틀", "안보관광버스"]) else "UNKNOWN"
    military = "YES" if any(k in text for k in ["민통선", "군사", "출입통제", "통제구역"]) else "UNKNOWN"
    return {
        "requiresIdCard": requires_id,
        "requiresReservation": requires_res,
        "shuttleRequired": shuttle,
        "militaryRestriction": military,
        "reservationUrl": None,
    }


def image_urls(common: Dict[str, Any], image_rows: List[Dict[str, Any]]) -> tuple[str, List[str]]:
    urls: List[str] = []
    for key in ["firstimage", "firstimage2"]:
        val = clean_text(common.get(key))
        if val and val not in urls:
            urls.append(val)
    for row in image_rows or []:
        for key in ["originimgurl", "smallimageurl", "imgurl"]:
            val = clean_text(row.get(key))
            if val and val not in urls:
                urls.append(val)
    image_url = urls[0] if urls else ""
    return image_url, urls


def build_place_doc(
    raw: Dict[str, Any],
    common: Dict[str, Any],
    intro: Dict[str, Any],
    image_rows: List[Dict[str, Any]],
    region: str,
    place_role: str,
    core_type: str | None = None,
) -> Optional[Dict[str, Any]]:
    merged = {**raw, **common}
    if not is_actual_place_candidate(merged):
        return None

    content_id = clean_text(get_any(merged, keys=["contentid", "contentId"], default=""))
    content_type_id = content_type_id_of(merged)
    name = title_of(merged)
    address = clean_text(get_any(merged, keys=["addr1", "addr", "address"], default=""))
    overview = clean_text(get_any(common, raw, keys=["overview"], default=""))
    lat = to_float(get_any(merged, keys=["mapy", "lat", "latitude"], default=None))
    lng = to_float(get_any(merged, keys=["mapx", "lng", "lon", "longitude"], default=None))

    if not content_id or not name or lat is None or lng is None:
        return None

    # 실제 검색 결과 주소가 요청 region과 맞지 않으면 저장하지 않는다.
    inferred_region = infer_region_from_address(address)
    if inferred_region and inferred_region != region:
        return None

    img, imgs = image_urls(common, image_rows)
    tags = extract_tags(name, overview)

    operating_hours = clean_text(get_any(
        intro,
        keys=["usetime", "usetimeculture", "usetimeleports", "opentime", "playtime", "useTime"],
        default="정보확인필요",
    )) or "정보확인필요"
    closed_days = clean_text(get_any(
        intro,
        keys=["restdate", "restdateculture", "restdateleports", "restDate"],
        default="정보확인필요",
    )) or "정보확인필요"
    parking = clean_text(get_any(
        intro,
        keys=["parking", "parkingculture", "parkingleports", "parkinginfo"],
        default="정보확인필요",
    )) or "정보확인필요"
    tel = clean_text(get_any(common, raw, keys=["tel", "telname"], default=""))
    homepage = clean_text(get_any(common, keys=["homepage"], default=""))

    return {
        "contentId": content_id,
        "contentTypeId": content_type_id,
        "name": name,
        "region": region,
        "regionGroup": region_group_of(region),
        "address": address,
        "location": {"lat": lat, "lng": lng},
        "imageUrl": img,
        "images": imgs,
        "overview": overview,
        "placeRole": place_role,
        "coreType": core_type if place_role == PLACE_ROLE_CORE else None,
        "isCorePlace": place_role == PLACE_ROLE_CORE,
        "isRelatedPlace": place_role == PLACE_ROLE_RELATED,
        "tags": tags,
        "operatingHours": operating_hours,
        "closedDays": closed_days,
        "parking": parking,
        "tel": tel,
        "homepage": homepage,
        "constraints": build_constraints(name, overview, intro),
        "styleScores": style_scores(name, overview, place_role, core_type),
        "companionScores": companion_scores(name, overview),
        "estimatedVisitMinutes": estimate_visit_minutes(content_type_id, name, overview),
    }


def extract_related_name(raw_relation: Dict[str, Any]) -> str:
    return clean_text(get_any(
        raw_relation,
        keys=[
            "rlteTatsNm",
            "rlteTatsName",
            "rlteTarNm",
            "rltePlaceNm",
            "rlteNm",
            "rlteTitle",
            "rlteTatsTitle",
            "title",
            "name",
        ],
        default="",
    ))


def extract_relation_rank(raw_relation: Dict[str, Any], fallback_rank: int) -> int:
    value = get_any(raw_relation, keys=["rank", "rlteRank", "relationRank", "rnum", "num"], default=None)
    try:
        return int(value)
    except (TypeError, ValueError):
        return fallback_rank


def extract_relation_type(raw_relation: Dict[str, Any]) -> str:
    return clean_text(get_any(raw_relation, keys=["rlteCtgryNm", "relationType", "contentType", "rlteType"], default="관광지")) or "관광지"


def build_relation_doc(core_place: Dict[str, Any], related_place: Dict[str, Any], raw_relation: Dict[str, Any], distance_km: float, relation_rank: int) -> Dict[str, Any]:
    relation_id = f"{core_place['contentId']}_{related_place['contentId']}"
    return {
        "relationId": relation_id,
        "corePlaceContentId": core_place["contentId"],
        "corePlaceName": core_place["name"],
        "corePlaceRegion": core_place["region"],
        "corePlaceRegionGroup": core_place.get("regionGroup"),
        "relatedContentId": related_place["contentId"],
        "relatedName": related_place["name"],
        "relatedRegion": related_place["region"],
        "relatedRegionGroup": related_place.get("regionGroup"),
        "relationRank": relation_rank,
        "relationType": extract_relation_type(raw_relation),
        "distanceKm": round(float(distance_km), 3),
        "isSameRegion": core_place["region"] == related_place["region"],
        "isSameRegionGroup": core_place.get("regionGroup") == related_place.get("regionGroup"),
    }


def relation_rank_score(rank: int | None) -> float:
    if rank is None:
        return 60.0
    try:
        rank = int(rank)
    except (TypeError, ValueError):
        return 60.0
    if rank <= 1:
        return 100.0
    if rank == 2:
        return 90.0
    if rank == 3:
        return 80.0
    if rank == 4:
        return 70.0
    return 60.0
