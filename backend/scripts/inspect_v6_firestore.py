from __future__ import annotations

from pathlib import Path
import sys
import argparse

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from config import PLACE_COLLECTION, RELATION_COLLECTION
from firestore_v6_repo import FirestoreV6Repo
from geo_utils import resolve_regions


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--region", default=None)
    parser.add_argument("--region-group", default=None)
    parser.add_argument("--samples", type=int, default=3)
    args = parser.parse_args()

    repo = FirestoreV6Repo(place_collection=PLACE_COLLECTION, relation_collection=RELATION_COLLECTION)
    regions = resolve_regions(args.region, args.region_group)

    print("[INSPECT v6 Firestore]")
    print(f"- places collection: {PLACE_COLLECTION}")
    print(f"- placeRelations collection: {RELATION_COLLECTION}")

    all_relations = repo.list_relations()
    for region in regions:
        places = repo.list_places(region=region)
        dmz = [p for p in places if p.get("isDMZ") is True]
        related = [p for p in places if not p.get("isDMZ")]
        ids = {str(p.get("contentId")) for p in places}
        rels = [r for r in all_relations if str(r.get("corePlaceContentId")) in ids and str(r.get("relatedContentId")) in ids]
        embeddings = [p for p in places if "embedding_vector" in p]

        print(f"\n[{region}]")
        print(f"- places: {len(places)}")
        print(f"- isDMZ true: {len(dmz)}")
        print(f"- non-DMZ: {len(related)}")
        print(f"- relations: {len(rels)}")
        print(f"- embeddings: {len(embeddings)}")
        for p in places[:args.samples]:
            print(f"  sample place: {p.get('contentId')} / {p.get('name')} / isDMZ={p.get('isDMZ')} / styles={p.get('style_tags')} / companions={p.get('companion_tags')}")


if __name__ == "__main__":
    main()
