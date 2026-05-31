from __future__ import annotations

# 실행 위치가 프로젝트 루트이든 backend/scripts이든 import가 깨지지 않게 한다.
from pathlib import Path
import sys
_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import argparse
from typing import Dict, List, Optional, Set, Tuple

from config import (
    MAX_RELATED_PER_REGION,
    PLACE_ROLE_CORE,
    PLACE_ROLE_RELATED,
    RELATION_STORE_MAX_DISTANCE_KM,
)
from firestore_repo import FirestoreRepo
from geo_utils import haversine_km, resolve_regions
from place_mapper import build_relation_doc
from seed_recommendation_data import collect_distance_fallback_places
from tourapi_client import TourApiClient


def _distance(core: Dict, related: Dict) -> Optional[float]:
    try:
        return haversine_km(
            core["location"]["lat"],
            core["location"]["lng"],
            related["location"]["lat"],
            related["location"]["lng"],
        )
    except Exception:
        return None


def _nearest_core(cores: List[Dict], related: Dict) -> Optional[Tuple[float, Dict]]:
    pairs: List[Tuple[float, Dict]] = []
    for core in cores:
        d = _distance(core, related)
        if d is None:
            continue
        pairs.append((float(d), core))
    if not pairs:
        return None
    pairs.sort(key=lambda x: x[0])
    return pairs[0]


def seed_related_for_region(args: argparse.Namespace, client: TourApiClient, repo: FirestoreRepo, region: str) -> None:
    print(f"\n========== RELATED FALLBACK REGION: {region} ==========")

    cores = repo.query_places(region=region, place_role=PLACE_ROLE_CORE)
    if not cores:
        print(f"[SKIP] {region}: 저장된 CORE_PLACE가 없습니다. 먼저 seed_recommendation_data.py로 CORE_PLACE를 저장하세요.")
        return

    existing_related = repo.query_places(region=region, place_role=PLACE_ROLE_RELATED)
    existing_related_ids: Set[str] = {str(p.get("contentId")) for p in existing_related if p.get("contentId")}
    core_ids: Set[str] = {str(c.get("contentId")) for c in cores if c.get("contentId")}

    print(f"[INFO] CORE_PLACE 수: {len(cores)}")
    print(f"[INFO] 기존 RELATED_PLACE 수: {len(existing_related_ids)}/{args.max_related_per_region}")

    if len(existing_related_ids) >= args.max_related_per_region:
        print(f"[DONE] {region}: RELATED_PLACE 상한에 이미 도달했습니다.")
        return

    # 같은 지역 OpenAPI 검색 결과를 이용해서 실제 관광지를 보강한다.
    raw_candidates = collect_distance_fallback_places(
        client=client,
        region=region,
        core_ids=core_ids,
        skip_images=args.skip_images,
        debug=args.debug_candidates,
    )

    # 후보별 가장 가까운 CORE_PLACE 거리로 정렬한다.
    scored: List[Tuple[float, Dict, Dict]] = []
    for place in raw_candidates:
        cid = str(place.get("contentId"))
        if not cid or cid in core_ids:
            continue
        if place.get("region") != region:
            continue
        nearest = _nearest_core(cores, place)
        if nearest is None:
            continue
        nearest_distance, nearest_core = nearest
        if nearest_distance > args.relation_store_max_distance_km:
            continue
        scored.append((nearest_distance, nearest_core, place))

    # 같은 contentId 중복 제거: 가장 가까운 거리만 남긴다.
    best_by_id: Dict[str, Tuple[float, Dict, Dict]] = {}
    for d, core, place in scored:
        cid = str(place.get("contentId"))
        if cid not in best_by_id or d < best_by_id[cid][0]:
            best_by_id[cid] = (d, core, place)

    ranked = sorted(best_by_id.values(), key=lambda x: x[0])

    saved_related_count = 0
    relation_count = 0
    rank = 1
    selected_related_ids: Set[str] = set(existing_related_ids)

    for nearest_distance, _nearest, related in ranked:
        cid = str(related.get("contentId"))
        is_new_related = cid not in selected_related_ids
        if is_new_related and len(selected_related_ids) >= args.max_related_per_region:
            break

        # 선택된 RELATED_PLACE는 가장 가까운 CORE_PLACE뿐 아니라,
        # 같은 region 내 거리 기준을 통과하는 모든 CORE_PLACE와 relation을 만든다.
        related_relation_count = 0
        for core in cores:
            d = _distance(core, related)
            if d is None or d > args.relation_store_max_distance_km:
                continue
            raw_relation = {"relationType": "DISTANCE_FALLBACK", "rank": rank}
            relation = build_relation_doc(core, related, raw_relation, d, rank)
            if args.debug_candidates:
                print(
                    f"  [REL] {core['name']} -> {related['name']} / "
                    f"distance={relation['distanceKm']}km / relationId={relation['relationId']}"
                )
            if not args.dry_run:
                repo.save_relation(relation, merge=False)
            related_relation_count += 1
            relation_count += 1

        if related_relation_count == 0:
            continue

        if is_new_related:
            print(f"[OK] RELATED_PLACE: {related['name']} ({cid}) / nearestDistance={round(nearest_distance, 3)}km / rank={rank}")
            if not args.dry_run:
                repo.save_place(related, merge=False)
            selected_related_ids.add(cid)
            saved_related_count += 1
        rank += 1

    print(f"[SUMMARY] {region}: 새 RELATED_PLACE {saved_related_count}개, relation {relation_count}개 생성")
    if args.dry_run:
        print("[DRY-RUN] 실제 Firestore 저장은 하지 않았습니다.")


def main() -> None:
    parser = argparse.ArgumentParser(description="저장된 CORE_PLACE 기준으로 같은 region RELATED_PLACE를 최대 N개 보강")
    parser.add_argument("--region", default=None, help="예: 파주")
    parser.add_argument("--region-group", default=None, help="예: 경기서북권")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--debug-candidates", action="store_true")
    parser.add_argument("--skip-images", action="store_true")
    parser.add_argument("--max-related-per-region", type=int, default=MAX_RELATED_PER_REGION)
    parser.add_argument("--relation-store-max-distance-km", type=float, default=RELATION_STORE_MAX_DISTANCE_KM)
    args = parser.parse_args()

    regions = resolve_regions(args.region, args.region_group)
    client = TourApiClient()
    repo = FirestoreRepo()

    print("[START] RELATED_PLACE 거리 기반 보강")
    print(f"- regions: {regions}")
    print(f"- dryRun: {args.dry_run}")
    print(f"- maxRelatedPerRegion: {args.max_related_per_region}")
    print(f"- relationStoreMaxDistanceKm: {args.relation_store_max_distance_km}")
    print("- 방식: 기존 CORE_PLACE를 기준으로 같은 region의 실제 관광지를 OpenAPI에서 검색해 거리순으로 저장")

    for region in regions:
        seed_related_for_region(args, client, repo, region)

    print("\n[DONE] seed_related_by_region.py 완료")


if __name__ == "__main__":
    main()
