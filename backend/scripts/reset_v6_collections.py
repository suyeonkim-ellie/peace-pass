from __future__ import annotations

from pathlib import Path
import sys
import argparse

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from config import PLACE_COLLECTION, RELATION_COLLECTION
from firestore_v6_repo import FirestoreV6Repo


def count_collection(repo: FirestoreV6Repo, collection_name: str) -> int:
    return sum(1 for _ in repo.collection(collection_name).stream())


def main() -> None:
    parser = argparse.ArgumentParser(description="v6 places/placeRelations 컬렉션을 초기화합니다.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()

    if not args.dry_run and not args.confirm:
        print("[STOP] --dry-run 또는 --confirm을 붙여야 합니다.")
        return

    repo = FirestoreV6Repo()
    print("[RESET v6]")
    print(f"- {RELATION_COLLECTION}: {count_collection(repo, RELATION_COLLECTION)}개")
    print(f"- {PLACE_COLLECTION}: {count_collection(repo, PLACE_COLLECTION)}개")
    if args.dry_run:
        print("[DRY-RUN] 삭제하지 않았습니다.")
        return
    repo.delete_collection(RELATION_COLLECTION)
    repo.delete_collection(PLACE_COLLECTION)
    print("[DONE]")


if __name__ == "__main__":
    main()
