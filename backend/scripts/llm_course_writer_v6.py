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
GEMINI_TEMPERATURE = float(os.getenv("GEMINI_TEMPERATURE", "0.35"))


COURSE_EXPLANATION_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "courseTitle": {"type": "string"},
        "summary": {"type": "string"},
        "whyRecommended": {
            "type": "array",
            "items": {"type": "string"},
        },
        "scoreExplanation": {
            "type": "object",
            "properties": {
                "courseScoreMeaning": {"type": "string"},
                "distanceMeaning": {"type": "string"},
                "dmzRuleMeaning": {"type": "string"},
                "filterMatchMeaning": {"type": "string"},
            },
            "required": [
                "courseScoreMeaning",
                "distanceMeaning",
                "dmzRuleMeaning",
                "filterMatchMeaning",
            ],
        },
        "dayPlans": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "day": {"type": "integer"},
                    "title": {"type": "string"},
                    "places": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "order": {"type": "integer"},
                                "contentId": {"type": "string"},
                                "name": {"type": "string"},
                                "roleSummary": {"type": "string"},
                                "description": {"type": "string"},
                                "reason": {"type": "string"},
                                "visitTip": {"type": "string"},
                            },
                            "required": [
                                "order",
                                "contentId",
                                "name",
                                "roleSummary",
                                "description",
                                "reason",
                                "visitTip",
                            ],
                        },
                    },
                },
                "required": ["day", "title", "places"],
            },
        },
        "frontendCards": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "order": {"type": "integer"},
                    "contentId": {"type": "string"},
                    "name": {"type": "string"},
                    "oneLineReason": {"type": "string"},
                    "badgeTags": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "required": ["order", "contentId", "name", "oneLineReason", "badgeTags"],
            },
        },
        "cautions": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
    "required": [
        "courseTitle",
        "summary",
        "whyRecommended",
        "scoreExplanation",
        "dayPlans",
        "frontendCards",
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
        raise RuntimeError(f"Gemini 응답 JSON 파싱 실패: {exc}\n원문:\n{cleaned[:2000]}") from exc


def build_course_explanation_prompt(rag_payload: Dict[str, Any]) -> str:
    """
    RAG payload는 백엔드 추천 로직이 이미 선택한 코스다.
    Gemini는 장소 선택자가 아니라 설명 작성자 역할만 한다.
    """
    return f"""
너는 DMZ 여행 추천 서비스의 코스 설명 작성자다.
아래 JSON은 백엔드가 Firestore의 places/placeRelations를 조회하고, 규칙 기반 점수 계산으로 이미 선택한 추천 코스다.

절대 규칙:
1. 입력 JSON의 places에 없는 장소를 추가하지 마라.
2. 입력 JSON의 장소 순서를 바꾸지 마라.
3. region 밖의 장소를 추천하지 마라.
4. 존재하지 않는 운영시간, 예약 여부, 신분증 필요 여부를 단정하지 마라.
5. address가 비어 있으면 주소를 언급하지 마라.
6. rag_text_source, style_tags, companion_tags, scoreEvidence만 근거로 설명하라.
7. 사용자가 선택한 styles, companions, duration에 맞춰 설명하라.
8. 추천 결정은 이미 끝났으므로, 코스를 바꾸지 말고 설명만 생성하라.
9. 답변은 반드시 한국어 JSON으로만 작성하라.
10. 장소별 설명은 과장하지 말고 2~3문장으로 작성하라.

설명 작성 기준:
- courseTitle: 지역, 스타일, 기간이 드러나는 짧은 코스명
- summary: 전체 코스 요약 2문장
- whyRecommended: 점수, 거리, DMZ 포함, 사용자 필터 적합성 근거 3~5개
- scoreExplanation: 사용자가 점수를 이해할 수 있게 쉽게 설명
- dayPlans: duration이 1박 2일이면 day 1 / day 2를 구분하고, 당일/반나절이면 day 1만 작성
- frontendCards: 프론트 관광지 카드에 바로 쓸 짧은 이유
- cautions: 운영 여부, DMZ/접경 관광지 확인사항, 날씨/이동 관련 주의사항

입력 JSON:
{json.dumps(rag_payload, ensure_ascii=False, indent=2, default=str)}
""".strip()


def generate_course_explanation(rag_payload: Dict[str, Any]) -> Dict[str, Any]:
    if not GEMINI_API_KEY:
        raise RuntimeError(
            "GEMINI_API_KEY가 설정되지 않았습니다. backend/scripts/.env에 GEMINI_API_KEY=... 를 추가하세요."
        )

    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = build_course_explanation_prompt(rag_payload)

    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=COURSE_EXPLANATION_SCHEMA,
            temperature=GEMINI_TEMPERATURE,
        ),
    )

    return _safe_json_loads(response.text)
