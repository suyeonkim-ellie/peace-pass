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
from candidate_context_builder_v6 import build_hybrid_candidate_context, validate_gemini_plan
from dry_run_recommendation_v6 import normalize_multi
from llm_hybrid_planner_v6 import generate_hybrid_course_plan


def enrich_plan_with_place_details(plan: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
    candidate_by_id = {str(c["contentId"]): c for c in context.get("candidates") or []}
    selected_ids = [str(x) for x in plan.get("selectedPlaceIds") or []]
    plan["selectedPlaces"] = [candidate_by_id[pid] for pid in selected_ids if pid in candidate_by_id]
    return plan


def main() -> None:
    parser = argparse.ArgumentParser(description="Gemini가 후보군과 거리 행렬을 보고 직접 코스를 조합하는 v6 Hybrid Planner")
    parser.add_argument("--region", required=True)
    parser.add_argument("--styles", default=None)
    parser.add_argument("--style", default=None)
    parser.add_argument("--companions", default=None)
    parser.add_argument("--companion", default=None)
    parser.add_argument("--duration", required=True, choices=list(DURATION_RULES.keys()))
    parser.add_argument("--max-core-candidates", type=int, default=5)
    parser.add_argument("--max-theme-candidates", type=int, default=10)
    parser.add_argument("--max-filler-candidates", type=int, default=8)
    parser.add_argument("--filler-radius-km", type=float, default=8.0)
    parser.add_argument("--max-total-candidates", type=int, default=20)
    parser.add_argument("--max-text-chars", type=int, default=500)
    parser.add_argument("--print-context", action="store_true")
    parser.add_argument("--save-json", default="")
    args = parser.parse_args()

    styles_arg = args.styles if args.styles is not None else args.style
    companions_arg = args.companions if args.companions is not None else args.companion
    style_keys = normalize_multi(styles_arg, STYLE_KEY_MAP, "styles")
    companion_keys = normalize_multi(companions_arg, COMPANION_KEY_MAP, "companions")

    context = build_hybrid_candidate_context(
        region=args.region,
        style_keys=style_keys,
        companion_keys=companion_keys,
        duration=args.duration,
        max_core_candidates=args.max_core_candidates,
        max_theme_candidates=args.max_theme_candidates,
        max_filler_candidates=args.max_filler_candidates,
        filler_radius_km=args.filler_radius_km,
        max_total_candidates=args.max_total_candidates,
        max_text_chars=args.max_text_chars,
    )

    print("[HYBRID CONTEXT]")
    print(f"- region: {args.region}")
    print(f"- duration: {args.duration}")
    print(f"- candidates: {len(context['candidates'])}")
    print(f"- distance edges: {len(context['distanceMatrix'])}")
    print(f"- candidateStats: {context['candidateStats']}")
    if args.print_context:
        print("\n[CONTEXT JSON]")
        print(json.dumps(context, ensure_ascii=False, indent=2, default=str))

    plan = generate_hybrid_course_plan(context)
    validation = validate_gemini_plan(plan, context)
    plan = enrich_plan_with_place_details(plan, context)

    output = {
        "contextSummary": {
            "request": context["request"],
            "durationRule": context["durationRule"],
            "candidateStats": context["candidateStats"],
        },
        "geminiPlan": plan,
        "backendValidation": validation,
    }

    print("\n[GEMINI HYBRID PLAN]")
    print(json.dumps(plan, ensure_ascii=False, indent=2, default=str))

    print("\n[BACKEND VALIDATION]")
    print(json.dumps(validation, ensure_ascii=False, indent=2, default=str))

    if not validation.get("isValid"):
        print("\n[WARN] Gemini 계획이 백엔드 검증을 통과하지 못했습니다. 이 결과를 서비스 응답으로 쓰지 말고, 후보 수를 줄이거나 다시 실행하세요.")

    if args.save_json:
        out_path = Path(args.save_json)
        out_path.write_text(json.dumps(output, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        print(f"\n[SAVED] {out_path.resolve()}")


if __name__ == "__main__":
    main()
