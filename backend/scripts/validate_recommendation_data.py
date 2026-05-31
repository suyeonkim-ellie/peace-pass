from __future__ import annotations

# 실행 위치가 프로젝트 루트이든 backend/scripts이든 import가 깨지지 않게 한다.
from pathlib import Path
import sys
_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import argparse
from config import DURATION_RULES, OBSOLETE_PLACE_FIELD_PATHS, PLACE_ROLE_CORE, PLACE_ROLE_RELATED
from firestore_repo import FirestoreRepo
from geo_utils import resolve_regions
from place_mapper import is_actual_place_candidate

MIN_COUNTS = {
    "파주": {"core": 2, "related": 10, "relation": 10},
    "연천": {"core": 1, "related": 5, "relation": 5},
    "김포": {"core": 1, "related": 5, "relation": 5},
    "고양": {"core": 1, "related": 5, "relation": 5},
    "철원": {"core": 1, "related": 5, "relation": 5},
    "화천": {"core": 1, "related": 5, "relation": 5},
    "양구": {"core": 1, "related": 5, "relation": 5},
    "인제": {"core": 1, "related": 5, "relation": 5},
    "고성": {"core": 1, "related": 5, "relation": 5},
}

REQUIRED_PLACE_FIELDS = [
    "contentId", "contentTypeId", "name", "region", "regionGroup", "address", "location",
    "placeRole", "isCorePlace", "isRelatedPlace", "styleScores", "companionScores", "estimatedVisitMinutes",
]
REQUIRED_RELATION_FIELDS = [
    "relationId", "corePlaceContentId", "relatedContentId", "distanceKm", "isSameRegion",
]


def has_field_path(doc: dict, field_path: str) -> bool:
    current = doc
    for part in field_path.split("."):
        if not isinstance(current, dict) or part not in current:
            return False
        current = current[part]
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="추천 데이터 검증")
    parser.add_argument("--region", default=None)
    parser.add_argument("--region-group", default=None)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()

    repo = FirestoreRepo()
    regions = resolve_regions(args.region, args.region_group)
    errors = []
    warnings = []

    print("[VALIDATE] duration rules")
    for name, rule in DURATION_RULES.items():
        print(f"  - {name}: targetPlaceCount={rule['targetPlaceCount']}, minCorePlaceCount={rule['minCorePlaceCount']}, targetCorePlaceCount={rule['targetCorePlaceCount']}, maxTotalDistanceKm={rule['maxTotalDistanceKm']}, dayPlaceCounts={rule['dayPlaceCounts']}")

    for region in regions:
        places = repo.query_places(region=region)
        relations = repo.query_relations_by_region(region)
        core = [p for p in places if p.get("placeRole") == PLACE_ROLE_CORE]
        related = [p for p in places if p.get("placeRole") == PLACE_ROLE_RELATED]
        min_req = MIN_COUNTS.get(region, {"core": 1, "related": 5, "relation": 5})
        print(f"\n[{region}] CORE={len(core)}, RELATED={len(related)}, RELATION={len(relations)}")

        if len(core) < min_req["core"]:
            warnings.append(f"{region}: CORE_PLACE 부족 {len(core)} < {min_req['core']}")
        if len(related) < min_req["related"]:
            warnings.append(f"{region}: RELATED_PLACE 부족 {len(related)} < {min_req['related']}")
        if len(relations) < min_req["relation"]:
            warnings.append(f"{region}: relation 부족 {len(relations)} < {min_req['relation']}")

        for p in places:
            cid = p.get("contentId")
            for f in REQUIRED_PLACE_FIELDS:
                if f not in p:
                    errors.append(f"place {cid}: required field missing: {f}")
            loc = p.get("location") or {}
            if loc.get("lat") is None or loc.get("lng") is None:
                errors.append(f"place {cid}: location missing")
            row_like = {"title": p.get("name", ""), "contenttypeid": p.get("contentTypeId", "")}
            if not is_actual_place_candidate(row_like):
                errors.append(f"place {cid}: 실제 관광지 필터 불통과 name={p.get('name')!r} contentTypeId={p.get('contentTypeId')}")
            obsolete = [fp for fp in OBSOLETE_PLACE_FIELD_PATHS if has_field_path(p, fp)]
            if obsolete:
                warnings.append(f"place {cid}: obsolete fields present: {obsolete}")

        place_ids = {str(p.get("contentId")) for p in places}
        for r in relations:
            rid = r.get("relationId")
            for f in REQUIRED_RELATION_FIELDS:
                if f not in r:
                    errors.append(f"relation {rid}: required field missing: {f}")
            if r.get("isSameRegion") is not True:
                errors.append(f"relation {rid}: isSameRegion must be true")
            if r.get("distanceKm") is None:
                errors.append(f"relation {rid}: distanceKm missing")
            if str(r.get("corePlaceContentId")) not in place_ids:
                warnings.append(f"relation {rid}: core place not found in selected region query")
            if str(r.get("relatedContentId")) not in place_ids:
                warnings.append(f"relation {rid}: related place not found in selected region query")

    print("\n[WARNINGS]")
    if warnings:
        for w in warnings[:100]:
            print(" -", w)
        if len(warnings) > 100:
            print(f" ... {len(warnings) - 100} more")
    else:
        print(" - 없음")

    print("\n[ERRORS]")
    if errors:
        for e in errors[:100]:
            print(" -", e)
        if len(errors) > 100:
            print(f" ... {len(errors) - 100} more")
    else:
        print(" - 없음")

    if errors or (args.strict and warnings):
        print("\nFAIL: 추천 데이터 보완이 필요합니다.")
        raise SystemExit(1)
    print("\nPASS: 추천 후보 생성 단계로 넘어갈 수 있습니다.")


if __name__ == "__main__":
    main()
