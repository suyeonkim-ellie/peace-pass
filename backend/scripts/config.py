from __future__ import annotations

from pathlib import Path
import os
import sys
from typing import Dict, List, Set
from dotenv import load_dotenv

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

load_dotenv(SCRIPT_DIR / ".env")
load_dotenv()

PROJECT_ID = os.getenv("PROJECT_ID", "knu-jerry-bangjeongho833")
FIRESTORE_DATABASE = os.getenv("FIRESTORE_DATABASE", "dmz-store")

# v6 최종 컬렉션명
PLACE_COLLECTION = os.getenv("PLACE_COLLECTION", "places")
RELATION_COLLECTION = os.getenv("RELATION_COLLECTION", "placeRelations")

# 기존 v5 컬렉션에서 v6로 마이그레이션할 때 사용
OLD_PLACE_COLLECTION = os.getenv("OLD_PLACE_COLLECTION", "place")
OLD_RELATION_COLLECTION = os.getenv("OLD_RELATION_COLLECTION", "placeRelation")

# Vertex AI / Agent Platform embedding
VERTEX_LOCATION = os.getenv("VERTEX_LOCATION", "global")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001")
EMBEDDING_DIMENSION = int(os.getenv("EMBEDDING_DIMENSION", "768"))
EMBEDDING_TASK_TYPE = os.getenv("EMBEDDING_TASK_TYPE", "RETRIEVAL_DOCUMENT")
EMBEDDING_BATCH_SIZE = int(os.getenv("EMBEDDING_BATCH_SIZE", "16"))

REGION_GROUPS: Dict[str, List[str]] = {
    "경기서북권": ["파주", "연천", "김포", "고양"],
    "강원접경권": ["철원", "화천", "양구", "인제", "고성"],
}
REGIONS: List[str] = [r for values in REGION_GROUPS.values() for r in values]

STYLE_KEY_MAP = {
    "역사·평화": "historyPeace",
    "역사평화": "historyPeace",
    "역사": "historyPeace",
    "평화": "historyPeace",
    "자연·생태": "natureEco",
    "자연생태": "natureEco",
    "자연": "natureEco",
    "생태": "natureEco",
    "조용한 여행": "quiet",
    "조용한": "quiet",
    "체험형": "experience",
    "체험": "experience",
    "사진 명소": "photo",
    "사진명소": "photo",
    "사진": "photo",
}

COMPANION_KEY_MAP = {
    "혼자": "solo",
    "솔로": "solo",
    "가족": "family",
    "친구": "friend",
    "연인": "couple",
    "커플": "couple",
    "시니어": "senior",
    "어르신": "senior",
    "아이": "child",
    "아이 동반": "child",
    "아동": "child",
}

STYLE_LABEL_BY_KEY = {
    "historyPeace": "역사·평화",
    "natureEco": "자연·생태",
    "quiet": "조용한 여행",
    "experience": "체험형",
    "photo": "사진 명소",
}

COMPANION_LABEL_BY_KEY = {
    "solo": "혼자",
    "family": "가족",
    "friend": "친구",
    "couple": "연인",
    "senior": "시니어",
    "child": "아이",
}

CONTENT_TYPE_LABELS = {
    "12": "관광명소",
    "14": "문화시설",
    "15": "행사",
    "25": "여행코스",
    "28": "레포츠",
    "32": "숙박",
    "38": "쇼핑",
    "39": "음식점",
}

# score map을 tag 배열로 바꿀 때 기준. 너무 높이면 후보가 줄어들고, 너무 낮으면 필터가 약해진다.
STYLE_TAG_THRESHOLD = int(os.getenv("STYLE_TAG_THRESHOLD", "60"))
COMPANION_TAG_THRESHOLD = int(os.getenv("COMPANION_TAG_THRESHOLD", "60"))

# 추천 로직. maxCorePlaceCount, recommendedTotalDistanceKm는 사용하지 않는다.
DURATION_RULES = {
    "반나절": {
        "durationKey": "halfDay",
        "targetPlaceCount": 2,
        "minCorePlaceCount": 1,
        "targetCorePlaceCount": 1,
        "maxTotalDistanceKm": 15.0,
        "dayPlaceCounts": [2],
    },
    "당일": {
        "durationKey": "oneDay",
        "targetPlaceCount": 4,
        "minCorePlaceCount": 1,
        "targetCorePlaceCount": 2,
        "maxTotalDistanceKm": 45.0,
        "dayPlaceCounts": [4],
    },
    "1박 2일": {
        "durationKey": "twoDays",
        "targetPlaceCount": 6,
        "minCorePlaceCount": 1,
        "targetCorePlaceCount": 2,
        "maxTotalDistanceKm": 100.0,
        "dayPlaceCounts": [3, 3],
    },
}

DEFAULT_MAX_RELATION_DISTANCE_KM = float(os.getenv("DEFAULT_MAX_RELATION_DISTANCE_KM", "60"))

# 장소 역할
PLACE_ROLE_CORE = "CORE_PLACE"
PLACE_ROLE_RELATED = "RELATED_PLACE"

# coreType별 기본 점수 (높을수록 핵심 DMZ 명소)
CORE_TYPE_SCORES: Dict[str, int] = {
    "DMZ_MAIN": 90,
    "BORDER_ECO": 80,
    "BORDER_HIST": 80,
    "GENERAL_CORE": 65,
}

# 허용 콘텐츠 타입 ID (TourAPI 기준)
ALLOWED_CONTENT_TYPE_IDS: Set[str] = {"12", "14", "28", "32", "39"}

# 이름에 이 키워드가 있으면 코스/기사 제목 필터링을 면제
PLACE_NAME_KEEP_KEYWORDS = [
    "DMZ", "비무장지대", "전망대", "땅굴", "평화누리", "통일대교",
    "용늪", "두루미", "임진각", "도라산", "한탄강",
]

# 이 구절이 포함된 이름은 무조건 제외 (코스/기사형 제목)
TITLE_HARD_REJECT_PHRASES = [
    "당일치기", "1박2일", "드라이브코스", "여행코스",
    "여행지 추천", "가볼만한", "떠나는 여행", "로드트립",
]

# 이 키워드가 포함되고 길이/공백 조건 충족 시 제외
TITLE_REJECT_KEYWORDS = ["코스", "여행", "추천", "관광", "명소", "둘러보기"]

# 시딩 관련 환경 변수
DEBUG_RAW_KEYS: bool = os.getenv("DEBUG_RAW_KEYS", "false").lower() == "true"
RELATION_STORE_MAX_DISTANCE_KM: float = float(os.getenv("RELATION_STORE_MAX_DISTANCE_KM", "60"))
ENABLE_DISTANCE_FALLBACK: bool = os.getenv("ENABLE_DISTANCE_FALLBACK", "true").lower() == "true"
DISTANCE_FALLBACK_MAX_KEYWORDS: int = int(os.getenv("DISTANCE_FALLBACK_MAX_KEYWORDS", "6"))
DISTANCE_FALLBACK_MAX_CANDIDATES: int = int(os.getenv("DISTANCE_FALLBACK_MAX_CANDIDATES", "80"))
MAX_RELATED_PER_REGION: int = int(os.getenv("MAX_RELATED_PER_REGION", "10"))

# 지역별 관련 장소 fallback 검색 키워드
REGION_RELATED_FALLBACK_KEYWORDS: Dict[str, List[str]] = {
    "파주": ["파주", "임진각", "DMZ", "평화"],
    "연천": ["연천", "한탄강", "DMZ"],
    "철원": ["철원", "한탄강", "DMZ", "평화전망대"],
    "화천": ["화천", "평화의댐", "DMZ"],
    "양구": ["양구", "두타연", "DMZ"],
    "인제": ["인제", "DMZ"],
    "고성": ["고성", "DMZ", "통일전망대"],
    "김포": ["김포", "애기봉", "DMZ"],
    "고양": ["고양", "행주산성"],
}

# 지역별 핵심 장소 씨앗 (TourAPI contentId 목록)
# 실제 운영 시 각 지역의 대표 DMZ 명소 contentId를 등록
CORE_PLACE_SEEDS: Dict[str, List[Dict]] = {
    "파주": [],
    "연천": [],
    "철원": [],
    "화천": [],
    "양구": [],
    "인제": [],
    "고성": [],
    "김포": [],
    "고양": [],
}
