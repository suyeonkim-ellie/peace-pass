from __future__ import annotations

from pathlib import Path
import argparse
import json
import sys
from typing import Any, Dict

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from config import COMPANION_KEY_MAP, DURATION_RULES, STYLE_KEY_MAP
from dry_run_recommendation_v6 import build_courses, normalize_multi, to_payload
from llm_course_writer_v6 import generate_course_explanation


def build_best_rag_payload(region: str, styles: str, companions: str, duration: str) -> Dict[str, Any]:
    style_keys = normalize_multi(styles, STYLE_KEY_MAP, "styles")
    companion_keys = normalize_multi(companions, COMPANION_KEY_MAP, "companions")

    courses = build_courses(region, style_keys, companion_keys, duration)
    if not courses:
        raise RuntimeError("추천 후보를 만들지 못했습니다. places/placeRelations 데이터와 duration 조건을 확인하세요.")

    best = courses[0]
    payload = to_payload(best, region, style_keys, companion_keys, duration)
    payload["recommendationPolicy"] = {
        "regionHardFilter": "선택한 region 안의 places만 사용",
        "dmzRule": "isDMZ=true 장소를 최소 1개 포함",
        "distanceRule": "totalDistanceKm가 maxTotalDistanceKm를 넘으면 제외",
        "generationRule": "Gemini는 장소를 선택하지 않고, 이 payload 안의 장소만 설명",
    }
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="v6 추천 결과 RAG payload를 Gemini로 설명 생성")
    parser.add_argument("--region", required=True, help="예: 파주")
    parser.add_argument("--styles", default=None, help="예: 역사·평화,사진 명소")
    parser.add_argument("--style", default=None, help="단일 스타일 호환용")
    parser.add_argument("--companions", default=None, help="예: 가족,아이")
    parser.add_argument("--companion", default=None, help="단일 동행자 호환용")
    parser.add_argument("--duration", required=True, choices=list(DURATION_RULES.keys()))
    parser.add_argument("--print-rag-payload", action="store_true")
    parser.add_argument("--save-json", default="", help="결과 JSON 저장 경로. 예: result_paju.json")
    args = parser.parse_args()

    styles = args.styles if args.styles is not None else args.style
    companions = args.companions if args.companions is not None else args.companion

    rag_payload = build_best_rag_payload(args.region, styles, companions, args.duration)

    if args.print_rag_payload:
        print("\n[RAG PAYLOAD]")
        print(json.dumps(rag_payload, ensure_ascii=False, indent=2, default=str))

    explanation = generate_course_explanation(rag_payload)

    output = {
        "ragPayload": rag_payload,
        "explanation": explanation,
    }

    print("\n[GEMINI EXPLANATION]")
    print(json.dumps(explanation, ensure_ascii=False, indent=2, default=str))

    if args.save_json:
        out_path = Path(args.save_json)
        out_path.write_text(json.dumps(output, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        print(f"\n[SAVED] {out_path.resolve()}")


if __name__ == "__main__":
    main()
