from __future__ import annotations

from pathlib import Path
import json
import os
import re
import sys
from typing import Any, Dict

from dotenv import load_dotenv
from google import genai
from google.genai import types

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

load_dotenv(SCRIPT_DIR / ".env")
load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
GEMINI_TEMPERATURE = float(os.getenv("GEMINI_TEMPERATURE", "0.25"))

HYBRID_PLAN_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "courseTitle": {"type": "string"},
        "plannerSummary": {"type": "string"},
        "selectedPlaceIds": {
            "type": "array",
            "items": {"type": "string"},
        },
        "dayPlans": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "day": {"type": "integer"},
                    "title": {"type": "string"},
                    "placeIds": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["day", "title", "placeIds"],
            },
        },
        "tradeoffExplanation": {
            "type": "array",
            "items": {"type": "string"},
        },
        "placeExplanations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "contentId": {"type": "string"},
                    "name": {"type": "string"},
                    "roleInCourse": {"type": "string"},
                    "reason": {"type": "string"},
                    "visitTip": {"type": "string"},
                },
                "required": ["contentId", "name", "roleInCourse", "reason", "visitTip"],
            },
        },
        "estimatedRoute": {
            "type": "object",
            "properties": {
                "totalDistanceKm": {"type": "number"},
                "distanceReason": {"type": "string"},
            },
            "required": ["totalDistanceKm", "distanceReason"],
        },
        "cautions": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "courseTitle",
        "plannerSummary",
        "selectedPlaceIds",
        "dayPlans",
        "tradeoffExplanation",
        "placeExplanations",
        "estimatedRoute",
        "cautions",
    ],
}


def _strip_code_fence(text: str) -> str:
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text, flags=re.IGNORECASE).strip()
        text = re.sub(r"```$", "", text).strip()
    return text


def _safe_json_loads(text: str) -> Dict[str, Any]:
    cleaned = _strip_code_fence(text)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Gemini hybrid plan JSON 파싱 실패: {exc}\n원문:\n{cleaned[:3000]}") from exc


def build_hybrid_planner_prompt(context: Dict[str, Any]) -> str:
    return f"""
너는 DMZ 여행 코스를 조합하는 여행 플래너다.
아래 JSON은 백엔드가 Firestore places/placeRelations에서 검색한 제한된 후보군과 장소 간 거리 데이터다.

목표:
- 사용자의 선호 스타일과 동행자 조건을 최대한 만족시키면서,
- 이동거리가 지나치게 길지 않은 현실적인 코스를 직접 조합한다.

절대 규칙:
1. candidates 배열에 있는 장소만 사용한다. 없는 장소를 추가하지 마라.
2. selectedPlaceIds에는 candidates의 contentId만 넣어라.
3. 같은 장소를 중복 선택하지 마라.
4. durationRule.targetPlaceCount와 정확히 같은 개수의 장소를 선택하라.
5. isDMZ=true 장소는 durationRule.minCorePlaceCount 이상 포함하라.
6. 선택한 장소 순서의 총 이동거리는 durationRule.maxTotalDistanceKm를 넘지 않아야 한다.
7. dayPlans의 day별 placeIds 개수는 durationRule.dayPlaceCounts와 정확히 맞춰라.
8. 지역은 request.region 안에서만 구성한다.
9. distanceMatrix에 있는 거리만 근거로 동선을 설명한다.
10. 답변은 반드시 한국어 JSON만 출력한다.

절충 규칙:
- CORE_DMZ 후보는 DMZ/평화 정체성을 만드는 핵심 장소다.
- THEME_MATCH 후보는 사용자가 선택한 테마와 동행자 조건에 잘 맞는 장소다.
- FILLER_NEARBY 후보는 테마 일치도가 낮아도 동선을 짧게 만들거나 휴식/경유 역할을 할 수 있다.
- 단, FILLER_NEARBY는 코스 전체를 지배하면 안 되며, 포함했다면 왜 이동 효율이나 휴식 측면에서 필요한지 설명해야 한다.
- 비용 감각은 다음처럼 생각한다: routeCost = totalDistanceKm * 2 + fillerCount * 5 - themeStrongCount * 4 - dmzCount * 6.
- 계산을 완벽한 수학처럼 장황하게 쓰지 말고, 왜 이 조합이 좋은지 사용자에게 이해되게 설명하라.

입력 JSON:
{json.dumps(context, ensure_ascii=False, indent=2, default=str)}
""".strip()


def generate_hybrid_course_plan(context: Dict[str, Any]) -> Dict[str, Any]:
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY가 없습니다. backend/scripts/.env에 GEMINI_API_KEY=... 를 추가하세요.")

    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = build_hybrid_planner_prompt(context)
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=HYBRID_PLAN_SCHEMA,
            temperature=GEMINI_TEMPERATURE,
        ),
    )
    return _safe_json_loads(response.text)
