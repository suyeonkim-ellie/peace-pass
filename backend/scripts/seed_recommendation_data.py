from __future__ import annotations

# 실행 위치가 프로젝트 루트이든 backend/scripts이든 import가 깨지지 않게 한다.
from pathlib import Path
import sys
_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import argparse
import re
from typing import Dict, List, Optional, Set

from config import (
    CORE_PLACE_SEEDS,
    DEBUG_RAW_KEYS,
    ENABLE_DISTANCE_FALLBACK,
    DISTANCE_FALLBACK_MAX_CANDIDATES,
    DISTANCE_FALLBACK_MAX_KEYWORDS,
    PLACE_ROLE_CORE,
    PLACE_ROLE_RELATED,
    REGION_RELATED_FALLBACK_KEYWORDS,
    RELATION_STORE_MAX_DISTANCE_KM,
    MAX_RELATED_PER_REGION,
)
from firestore_repo import FirestoreRepo
from geo_utils import haversine_km, resolve_regions
from place_mapper import (
    build_place_doc,
    build_relation_doc,
    extract_related_name,
    extract_relation_rank,
    is_actual_place_candidate,
    looks_like_course_or_article_title,
    title_of,
)
from tourapi_client import TourApiClient


def fetch_place_detail(client: TourApiClient, raw: Dict, region: str, place_role: str, core_type: Optional[str], skip_images: bool) -> Optional[Dict]:
    content_id = str(raw.get("contentid") or raw.get("contentId") or "").strip()
    content_type_id = str(raw.get("contenttypeid") or raw.get("contentTypeId") or "").strip()
    if not content_id:
        return None

    try:
        common = client.detail_common(content_id, content_type_id)
    except Exception as exc:
        print(f"  [WARN] detailCommon2 실패 contentId={content_id}: {exc}")
        common = {}

    merged_for_filter = {**raw, **common}
    if not is_actual_place_candidate(merged_for_filter):
        return None

    try:
        intro = client.detail_intro(content_id, content_type_id)
    except Exception as exc:
        print(f"  [WARN] detailIntro2 실패 contentId={content_id}: {exc}")
        intro = {}


    try:
        images = [] if skip_images else client.detail_images(content_id)
    except Exception as exc:
        print(f"  [WARN] detailImage2 실패 contentId={content_id}: {exc}")
        images = []

    return build_place_doc(
        raw=raw,
        common=common,
        intro=intro,
        image_rows=images,
        region=region,
        place_role=place_role,
        core_type=core_type,
    )


def select_actual_search_result(client: TourApiClient, keyword: str, region: str, place_role: str, core_type: Optional[str], skip_images: bool, debug: bool) -> Optional[Dict]:
    try:
        rows = client.search_keyword(keyword, num_of_rows=20)
    except Exception as exc:
        print(f"  [WARN] searchKeyword2 실패 keyword={keyword!r}: {exc}")
        return None

    if debug:
        print(f"  [검색] keyword='{keyword}', candidates={len(rows)}")
        for r in rows[:5]:
            print(f"    - title={title_of(r)!r}, contentTypeId={r.get('contenttypeid')}, addr={r.get('addr1')}")

    for raw in rows:
        if not is_actual_place_candidate(raw):
            if debug:
                print(f"    [SKIP] 실제 관광지 후보 아님: {title_of(raw)!r} / contentTypeId={raw.get('contenttypeid')}")
            continue
        try:
            place = fetch_place_detail(client, raw, region, place_role, core_type, skip_images)
        except Exception as exc:
            print(f"    [WARN] 상세 조회 실패로 후보 건너뜀: {title_of(raw)!r} / {exc}")
            place = None
        if place:
            return place
    return None


def relation_keywords_for_core(core_name: str) -> List[str]:
    """관계 API가 긴 제목/괄호 포함 제목에서 0개를 반환하는 경우가 있어 여러 키워드를 순차 시도한다."""
    name = title_of({"title": core_name})
    no_paren = re.sub(r"\([^)]*\)", "", name).strip()
    candidates = [name, no_paren]
    # "철원 평화전망대"처럼 지역명이 붙은 경우, 핵심명만도 시도한다.
    parts = no_paren.split()
    if len(parts) >= 2:
        candidates.append(" ".join(parts[1:]))
    # 중복 제거 + 빈 문자열 제거
    result: List[str] = []
    for c in candidates:
        c = c.strip()
        if c and c not in result:
            result.append(c)
    return result




def distance_fallback_keywords(region: str) -> List[str]:
    keywords = REGION_RELATED_FALLBACK_KEYWORDS.get(region, [region])
    result: List[str] = []
    for kw in keywords:
        kw = str(kw).strip()
        if kw and kw not in result:
            result.append(kw)
    return result[:DISTANCE_FALLBACK_MAX_KEYWORDS]


def collect_distance_fallback_places(
    client: TourApiClient,
    region: str,
    core_ids: Set[str],
    skip_images: bool,
    debug: bool,
) -> List[Dict]:
    """연관 관광지 API 결과가 없을 때 같은 region의 실제 관광지를 키워드 검색으로 보강한다.

    이 fallback은 외부 임의 데이터가 아니라 KorService2/searchKeyword2 결과만 사용한다.
    저장 전 실제 관광지 필터, 지역 필터, 위치 필터를 다시 통과해야 한다.
    """
    places: Dict[str, Dict] = {}
    for kw in distance_fallback_keywords(region):
        try:
            rows = client.search_keyword(kw, num_of_rows=30)
        except Exception as exc:
            print(f"  [WARN] 거리 fallback searchKeyword2 실패 keyword={kw!r}: {exc}")
            continue

        if debug:
            print(f"  [거리 fallback] keyword={kw!r}, candidates={len(rows)}")

        for raw in rows:
            if len(places) >= DISTANCE_FALLBACK_MAX_CANDIDATES:
                break
            if not is_actual_place_candidate(raw):
                continue
            try:
                place = fetch_place_detail(
                    client=client,
                    raw=raw,
                    region=region,
                    place_role=PLACE_ROLE_RELATED,
                    core_type=None,
                    skip_images=skip_images,
                )
            except Exception as exc:
                if debug:
                    print(f"    [SKIP] fallback 상세 조회 실패: {title_of(raw)!r} / {exc}")
                continue
            if not place:
                continue
            if place["contentId"] in core_ids:
                continue
            if place.get("region") != region:
                continue
            places[place["contentId"]] = place
    return list(places.values())


def save_distance_fallback_relations(
    args: argparse.Namespace,
    client: TourApiClient,
    repo: FirestoreRepo,
    region: str,
    core: Dict,
    core_ids: Set[str],
    seen_relation_ids: Set[str],
    region_related_ids: Set[str],
    already_saved_count: int,
) -> int:
    if not args.enable_distance_fallback:
        return 0
    if already_saved_count >= args.max_per_core:
        return 0
    if args.max_related_per_region is not None and len(region_related_ids) >= args.max_related_per_region:
        print(f"  [거리 fallback] region RELATED_PLACE cap 도달: {len(region_related_ids)}/{args.max_related_per_region}")
        return 0

    print(f"  [거리 fallback] TarRlteTarService1 결과 부족 → 같은 지역 실제 관광지를 거리 기반으로 보강")
    fallback_places = collect_distance_fallback_places(
        client=client,
        region=region,
        core_ids=core_ids,
        skip_images=args.skip_images,
        debug=args.debug_candidates,
    )

    scored: List[tuple[float, Dict]] = []
    for related_place in fallback_places:
        try:
            d = haversine_km(
                core["location"]["lat"], core["location"]["lng"],
                related_place["location"]["lat"], related_place["location"]["lng"],
            )
        except Exception:
            d = None
        if d is None:
            continue
        if d > args.relation_store_max_distance_km:
            continue
        scored.append((float(d), related_place))

    scored.sort(key=lambda x: x[0])

    saved = 0
    rank = 1
    for d, related_place in scored:
        if already_saved_count + saved >= args.max_per_core:
            break
        related_id = str(related_place.get("contentId"))
        is_new_related_for_region = related_id not in region_related_ids
        if args.max_related_per_region is not None and is_new_related_for_region and len(region_related_ids) >= args.max_related_per_region:
            break
        raw_relation = {"relationType": "DISTANCE_FALLBACK", "rank": rank}
        relation = build_relation_doc(core, related_place, raw_relation, d, rank)
        relation_id = relation["relationId"]
        if relation_id in seen_relation_ids:
            continue
        seen_relation_ids.add(relation_id)
        print(f"  [OK][fallback] RELATED_PLACE: {related_place['name']} ({related_place['contentId']}) / distance={round(d, 3)}km / rank={rank}")
        if not args.dry_run:
            repo.save_place(related_place, merge=False)
            repo.save_relation(relation, merge=False)
        if is_new_related_for_region:
            region_related_ids.add(related_id)
        saved += 1
        rank += 1

    return saved


def seed_region(args: argparse.Namespace, client: TourApiClient, repo: FirestoreRepo, region: str) -> None:
    print(f"\n========== REGION: {region} ==========")
    seeds = CORE_PLACE_SEEDS.get(region, [])
    saved_core_places: List[Dict] = []

    for seed in seeds:
        keyword = seed["keyword"]
        core_type = seed.get("coreType", "GENERAL_CORE")
        print(f"\n[CORE_PLACE] 검색: {keyword}")
        core_place = select_actual_search_result(
            client=client,
            keyword=keyword,
            region=region,
            place_role=PLACE_ROLE_CORE,
            core_type=core_type,
            skip_images=args.skip_images,
            debug=args.debug_candidates,
        )
        if not core_place:
            print(f"  [MISS] CORE_PLACE 저장 후보를 찾지 못함: {keyword}")
            continue

        print(f"  [OK] CORE_PLACE: {core_place['name']} ({core_place['contentId']})")
        if not args.dry_run:
            repo.save_place(core_place, merge=False)
        saved_core_places.append(core_place)

    # Firestore에 이미 저장된 CORE_PLACE까지 포함해서 관계를 확장한다.
    if not args.dry_run:
        saved_core_places = repo.query_places(region=region, place_role=PLACE_ROLE_CORE)

    seen_relation_ids: Set[str] = set()
    seen_related_ids: Set[str] = set()
    core_ids: Set[str] = {str(core.get("contentId")) for core in saved_core_places}

    # region 단위 RELATED_PLACE 상한. 같은 contentId는 중복 저장되지 않지만,
    # 너무 많은 RELATED_PLACE가 생기지 않도록 고유 related place 수를 제한한다.
    if args.dry_run:
        region_related_ids: Set[str] = set()
    else:
        region_related_ids = {
            str(p.get("contentId"))
            for p in repo.query_places(region=region, place_role=PLACE_ROLE_RELATED)
            if p.get("contentId")
        }
    if args.max_related_per_region is not None:
        print(f"[REGION CAP] RELATED_PLACE {len(region_related_ids)}/{args.max_related_per_region}개 저장됨/허용")

    for core in saved_core_places:
        if args.max_related_per_region is not None and len(region_related_ids) >= args.max_related_per_region:
            print(f"\n[RELATION] region RELATED_PLACE cap 도달: {len(region_related_ids)}/{args.max_related_per_region}. 남은 CORE_PLACE 관계 검색 생략")
            break
        print(f"\n[RELATION] CORE_PLACE 기준 연관 관광지 검색: {core['name']}")
        relation_rows = []
        tried_keywords = relation_keywords_for_core(core["name"])
        for rel_keyword in tried_keywords:
            try:
                rows = client.related_by_keyword(rel_keyword, num_of_rows=args.max_related_raw)
            except Exception as exc:
                print(f"  [WARN] TarRlteTarService1 실패: keyword={rel_keyword!r} / {exc}")
                rows = []
            if args.debug_candidates:
                print(f"  [연관 API] keyword={rel_keyword!r}, raw candidates={len(rows)}")
            if rows:
                relation_rows = rows
                break

        if args.debug_candidates:
            print(f"  [연관 API] 최종 raw candidates={len(relation_rows)}")
            for r in relation_rows[:8]:
                print(f"    - rawName={extract_related_name(r)!r}, keys={list(r.keys())[:8]}")

        rank_fallback = 1
        saved_count = 0
        for raw_rel in relation_rows:
            if saved_count >= args.max_per_core:
                break

            related_name = extract_related_name(raw_rel)
            if not related_name:
                continue
            if looks_like_course_or_article_title(related_name):
                if args.debug_candidates:
                    print(f"    [SKIP] 코스/기사형 제목으로 판단: {related_name}")
                continue

            related_place = select_actual_search_result(
                client=client,
                keyword=related_name,
                region=region,
                place_role=PLACE_ROLE_RELATED,
                core_type=None,
                skip_images=args.skip_images,
                debug=False,
            )
            if not related_place:
                if args.debug_candidates:
                    print(f"    [SKIP] KorService2에서 실제 관광지로 확인 실패: {related_name}")
                continue

            if related_place["contentId"] == core["contentId"]:
                continue

            if not args.include_cross_region and related_place["region"] != core["region"]:
                if args.debug_candidates:
                    print(f"    [SKIP] 지역 불일치: core={core['region']}, related={related_place['region']} / {related_place['name']}")
                continue

            related_id = str(related_place.get("contentId"))
            is_new_related_for_region = related_id not in region_related_ids
            if args.max_related_per_region is not None and is_new_related_for_region and len(region_related_ids) >= args.max_related_per_region:
                if args.debug_candidates:
                    print(f"    [SKIP] region RELATED_PLACE cap 도달: {len(region_related_ids)}/{args.max_related_per_region}")
                continue

            d = haversine_km(
                core["location"]["lat"], core["location"]["lng"],
                related_place["location"]["lat"], related_place["location"]["lng"],
            )
            if d is None:
                continue
            if d > args.relation_store_max_distance_km:
                if args.debug_candidates:
                    print(f"    [SKIP] 관계 저장 거리 초과 {d}km > {args.relation_store_max_distance_km}km: {related_place['name']}")
                continue

            rank = extract_relation_rank(raw_rel, rank_fallback)
            rank_fallback += 1
            relation = build_relation_doc(core, related_place, raw_rel, d, rank)
            relation_id = relation["relationId"]
            if relation_id in seen_relation_ids:
                continue
            seen_relation_ids.add(relation_id)
            seen_related_ids.add(related_place["contentId"])

            print(f"  [OK] RELATED_PLACE: {related_place['name']} ({related_place['contentId']}) / distance={d}km / rank={rank}")
            if not args.dry_run:
                repo.save_place(related_place, merge=False)
                repo.save_relation(relation, merge=False)
            if is_new_related_for_region:
                region_related_ids.add(related_id)
            saved_count += 1

        if saved_count == 0 and args.enable_distance_fallback:
            fallback_count = save_distance_fallback_relations(
                args=args,
                client=client,
                repo=repo,
                region=region,
                core=core,
                core_ids=core_ids,
                seen_relation_ids=seen_relation_ids,
                region_related_ids=region_related_ids,
                already_saved_count=saved_count,
            )
            saved_count += fallback_count

        print(f"  [SUMMARY] {core['name']} 관계 저장 후보 수: {saved_count}")


def main() -> None:
    parser = argparse.ArgumentParser(description="CORE_PLACE + RELATED_PLACE + placeRelation Firestore 구축")
    parser.add_argument("--region", default=None, help="예: 파주")
    parser.add_argument("--region-group", default=None, help="예: 경기서북권")
    parser.add_argument("--dry-run", action="store_true", help="Firestore 저장 없이 후보만 출력")
    parser.add_argument("--debug-candidates", action="store_true", help="검색 후보를 자세히 출력")
    parser.add_argument("--skip-images", action="store_true", help="detailImage2 호출 생략")
    parser.add_argument("--max-per-core", type=int, default=20, help="CORE_PLACE 하나당 저장할 RELATED_PLACE 최대 수")
    parser.add_argument("--max-related-per-region", type=int, default=MAX_RELATED_PER_REGION, help="region 하나당 저장할 RELATED_PLACE 최대 고유 장소 수. 예: 10")
    parser.add_argument("--max-related-raw", type=int, default=40, help="TarRlteTarService1에서 가져올 raw 후보 수")
    parser.add_argument("--relation-store-max-distance-km", type=float, default=RELATION_STORE_MAX_DISTANCE_KM)
    parser.add_argument("--include-cross-region", action="store_true", help="다른 region 관계도 저장. 기본은 같은 region만 저장")
    parser.add_argument("--enable-distance-fallback", action=argparse.BooleanOptionalAction, default=ENABLE_DISTANCE_FALLBACK, help="연관 관광지 API 결과가 없을 때 같은 지역 실제 관광지를 거리 기반으로 보강")
    args = parser.parse_args()

    regions = resolve_regions(args.region, args.region_group)
    client = TourApiClient()
    repo = FirestoreRepo()

    print("[START] Firestore 추천 데이터 구축")
    print(f"- regions: {regions}")
    print(f"- dryRun: {args.dry_run}")
    print(f"- skipImages: {args.skip_images}")
    print(f"- relationStoreMaxDistanceKm: {args.relation_store_max_distance_km}")
    print(f"- distanceFallback: {args.enable_distance_fallback}")
    print(f"- maxRelatedPerRegion: {args.max_related_per_region}")
    print("- 저장 구조: place=관광지 자체 정보, placeRelation=관광지 관계 정보")
    print("- 실제 관광지만 저장: contentTypeId 12/14/28 허용, contentTypeId 25 여행코스 제외")

    for region in regions:
        seed_region(args, client, repo, region)

    print("\n[DONE] seed_recommendation_data.py 완료")


if __name__ == "__main__":
    main()
