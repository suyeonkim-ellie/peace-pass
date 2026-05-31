from __future__ import annotations

from pathlib import Path
import sys
import argparse
import itertools

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from config import DEFAULT_MAX_RELATION_DISTANCE_KM, PLACE_COLLECTION, RELATION_COLLECTION
from firestore_v6_repo import FirestoreV6Repo
from geo_utils import distance_between_places, resolve_regions
from schema_v6_mapper import build_relation_doc


def main() -> None:
    parser = argparse.ArgumentParser(description="v6 places 기준으로 같은 region 관광지끼리 거리 매트릭스를 placeRelations에 저장합니다.")
    parser.add_argument("--region", default=None)
    parser.add_argument("--region-group", default=None)
    parser.add_argument("--max-distance-km", type=float, default=DEFAULT_MAX_RELATION_DISTANCE_KM)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--directed", action="store_true", help="A_B와 B_A를 모두 저장. 기본은 중복 방지를 위해 한 방향만 저장")
    args = parser.parse_args()

    repo = FirestoreV6Repo(place_collection=PLACE_COLLECTION, relation_collection=RELATION_COLLECTION)
    regions = resolve_regions(args.region, args.region_group)

    print("[SEED placeRelations v6]")
    print(f"- regions: {regions}")
    print(f"- maxDistanceKm: {args.max_distance_km}")
    print(f"- directed: {args.directed}")
    print(f"- dryRun: {args.dry_run}")

    total_saved = 0
    for region in regions:
        places = repo.list_places(region=region)
        places = [p for p in places if p.get("location", {}).get("lat") is not None and p.get("location", {}).get("lng") is not None]
        print(f"\n========== REGION: {region} ==========")
        print(f"places with location: {len(places)}")

        relations = []
        for a, b in itertools.combinations(places, 2):
            d = distance_between_places(a, b)
            if d is None or d > args.max_distance_km:
                continue
            relations.append(build_relation_doc(a, b, d))
            if args.directed:
                relations.append(build_relation_doc(b, a, d))

        print(f"relation candidates: {len(relations)}")
        for rel in relations[:5]:
            print(f"  - {rel['corePlaceName']} -> {rel['relatedName']}: {rel['distanceKm']}km")

        if not args.dry_run:
            for rel in relations:
                repo.save_relation(rel, merge=False)
                total_saved += 1
            print(f"saved relations for {region}: {len(relations)}")

    print(f"\n[DONE] total saved relations: {total_saved}")


if __name__ == "__main__":
    main()
