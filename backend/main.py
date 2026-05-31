from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware

SCRIPTS_DIR = Path(__file__).resolve().parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

load_dotenv(SCRIPTS_DIR / ".env")
load_dotenv()


def _enrich_with_gemini(places: List[Dict], region: str, companion: str, style: str, duration: str) -> List[Dict]:
    """Gemini로 각 장소의 reason, visitTip을 생성해서 places에 주입."""
    try:
        from google import genai

        api_key = os.getenv("GEMINI_API_KEY")
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        if not api_key:
            return places

        client = genai.Client(api_key=api_key)

        place_list = "\n".join(
            f"{i+1}. {p['name']} ({p['category']}, {'DMZ 명소' if p.get('isDMZ') else '연관 관광지'})"
            for i, p in enumerate(places)
        )

        prompt = f"""당신은 DMZ 여행 전문가입니다.
아래 여행 조건과 코스 장소에 대해 각 장소별로 JSON을 작성해주세요.

여행 조건:
- 지역: {region}
- 동행자: {companion}
- 스타일: {style}
- 기간: {duration}

코스 장소:
{place_list}

각 장소에 대해 아래 형식으로 JSON 배열을 반환하세요. 반드시 JSON만 반환하세요.
[
  {{
    "name": "장소명",
    "reason": "이 코스에서 이 장소를 선택한 이유 (2문장, {companion} 동행자와 {style} 테마에 맞게)",
    "visitTip": "방문 시 유용한 팁 (1~2문장)"
  }},
  ...
]"""

        response = client.models.generate_content(
            model=model,
            contents=prompt,
        )
        raw = response.text.strip()
        # 마크다운 코드블록 제거
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        raw = raw.strip()

        enriched = json.loads(raw)
        name_to_info = {item["name"]: item for item in enriched}

        for place in places:
            info = name_to_info.get(place["name"], {})
            if info.get("reason"):
                place["reason"] = info["reason"]
            if info.get("visitTip"):
                place["visitTip"] = info["visitTip"]

    except Exception as exc:
        print(f"[WARN] Gemini 생성 실패: {exc}")

    return places

app = FastAPI(title="DMZ Travel API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

SAMPLE_PLACES = [
    {
        "id": 1,
        "name": "오두산 통일전망대",
        "category": "관광명소",
        "region": "파주",
        "reason": "북한 땅을 가장 가까이서 볼 수 있는 DMZ 대표 전망대",
        "address": "경기도 파주시 탄현면 필승로 369",
        "operatingHours": "매일 09:00 - 17:00",
        "closedDays": "매주 월요일",
        "imageUrl": "",
        "isDMZ": True,
        "style_tags": ["historyPeace", "photo"],
        "companion_tags": ["family", "friend", "couple"],
        "checklist": ["신분 확인 서류 확인", "운영 여부 사전 확인"],
        "location": {"lat": 37.8028, "lng": 126.6793},
    },
    {
        "id": 2,
        "name": "임진각 평화누리",
        "category": "관광명소",
        "region": "파주",
        "reason": "평화와 통일을 상징하는 DMZ 대표 관광지",
        "address": "경기도 파주시 문산읍 임진각로 177",
        "operatingHours": "매일 09:00 - 18:00",
        "closedDays": "연중무휴",
        "imageUrl": "",
        "isDMZ": True,
        "style_tags": ["historyPeace", "quiet"],
        "companion_tags": ["family", "senior", "child"],
        "checklist": ["운영 여부 사전 확인", "편한 신발 준비"],
        "location": {"lat": 37.8855, "lng": 126.7317},
    },
    {
        "id": 3,
        "name": "헤이리 예술마을",
        "category": "문화시설",
        "region": "파주",
        "reason": "DMZ 인근 복합 문화예술 공간",
        "address": "경기도 파주시 탄현면 헤이리마을길 82",
        "operatingHours": "매일 10:00 - 18:00",
        "closedDays": "매주 월요일",
        "imageUrl": "",
        "isDMZ": False,
        "style_tags": ["experience", "photo"],
        "companion_tags": ["couple", "friend", "family"],
        "checklist": ["운영 여부 사전 확인"],
        "location": {"lat": 37.7784, "lng": 126.6938},
    },
    {
        "id": 4,
        "name": "국립민속박물관 파주",
        "category": "문화시설",
        "region": "파주",
        "reason": "한국 민속 문화를 체험할 수 있는 대형 박물관",
        "address": "경기도 파주시 탄현면 헤이리마을길 130",
        "operatingHours": "10:00 - 18:00 (토·일 17:00)",
        "closedDays": "매주 화요일",
        "imageUrl": "",
        "isDMZ": False,
        "style_tags": ["historyPeace", "experience"],
        "companion_tags": ["family", "child", "senior"],
        "checklist": ["운영 여부 사전 확인"],
        "location": {"lat": 37.7831, "lng": 126.6951},
    },
]


def _place_to_response(idx: int, place: Dict, style: str, companion: str) -> Dict:
    tags = place.get("style_tags") or []
    tag_labels = {
        "historyPeace": "역사·평화", "natureEco": "자연·생태",
        "quiet": "조용한 여행", "experience": "체험형", "photo": "사진 명소",
    }
    points = ", ".join(tag_labels.get(t, t) for t in tags) or "DMZ 관광"

    is_dmz = place.get("isDMZ", False)
    role = "DMZ 핵심 명소" if is_dmz else "연관 관광지"

    return {
        "id": idx,
        "name": place.get("name", ""),
        "category": place.get("category", "관광명소"),
        "region": place.get("region", ""),
        "reason": place.get("rag_text_source", "").split("추천 스타일 태그")[0].strip() or f"{style} 스타일 · {companion} 동행 추천 장소",
        "visitTip": place.get("visitTip", ""),
        "roleInCourse": role,
        "address": place.get("address", ""),
        "operatingHours": place.get("operatingHours", "운영 시간 사전 확인 필요"),
        "closedDays": place.get("closedDays", ""),
        "points": points,
        "imageUrl": place.get("imageUrl", ""),
        "isDMZ": is_dmz,
        "style_tags": place.get("style_tags", []),
        "companion_tags": place.get("companion_tags", []),
        "checklist": place.get("checklist", ["운영 여부 사전 확인", "편한 신발 준비"]),
        "location": place.get("location", {}),
        "score": round(float(place.get("_score", 0)), 1),
    }


def _recommend(region: str, companion: str, style: str, duration: str) -> Optional[List[Dict]]:
    try:
        from config import STYLE_KEY_MAP, COMPANION_KEY_MAP
        from dry_run_recommendation_v6 import build_courses, normalize_multi

        style_keys = normalize_multi(style, STYLE_KEY_MAP, "style")
        companion_keys = normalize_multi(companion, COMPANION_KEY_MAP, "companion")

        courses = build_courses(region, style_keys, companion_keys, duration)
        if not courses:
            return None

        best = courses[0]
        places = [_place_to_response(i + 1, p, style, companion) for i, p in enumerate(best["places"])]
        places = _enrich_with_gemini(places, region, companion, style, duration)
        course_title = f"{region} {style} {companion} 여행 ({duration})"
        summary = (
            f"{region} DMZ 일대의 {style} 명소와 {companion}이(가) 함께 즐길 수 있는 "
            f"{duration} 코스입니다. 총 이동거리 {best.get('totalDistanceKm', 0):.1f}km의 "
            f"효율적인 동선으로 구성되었습니다."
        )
        return {"courseTitle": course_title, "summary": summary, "places": places}
    except Exception as exc:
        print(f"[WARN] 추천 실패: {exc}")
        return None


@app.get("/")
def root():
    return {"service": "DMZ Travel API", "status": "running", "docs": "/docs"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/recommend")
def recommend(
    region: str = Query(default="파주"),
    companion: str = Query(default="가족"),
    style: str = Query(default="역사·평화"),
    duration: str = Query(default="당일"),
):
    result = _recommend(region, companion, style, duration)

    if result:
        return {
            "count": len(result["places"]),
            "courseTitle": result["courseTitle"],
            "summary": result["summary"],
            "places": result["places"],
            "source": "firestore",
        }

    # Firestore 실패 시 샘플 데이터 반환
    sample = [_place_to_response(i + 1, p, style, companion) for i, p in enumerate(SAMPLE_PLACES)]
    for p in sample:
        p["region"] = region
    return {
        "count": len(sample),
        "courseTitle": f"{region} {style} {companion} 여행 ({duration})",
        "summary": f"{region} DMZ 일대의 {style} 명소를 둘러보는 {companion} {duration} 코스입니다.",
        "places": sample,
        "source": "sample",
    }


@app.get("/api/place")
def get_places(region: Optional[str] = Query(default=None)):
    try:
        from firestore_v6_repo import FirestoreV6Repo
        repo = FirestoreV6Repo()
        places = repo.list_places(region=region)
        return {"count": len(places), "places": places}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc))
