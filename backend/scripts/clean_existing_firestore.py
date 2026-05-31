from __future__ import annotations

# 실행 위치가 프로젝트 루트이든 backend/scripts이든 import가 깨지지 않게 한다.
from pathlib import Path
import sys
_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import argparse
from typing import Set

from config import OBSOLETE_PLACE_FIELD_PATHS, OBSOLETE_RELATION_FIELD_PATHS, PLACE_ROLE_CORE, PLACE_ROLE_RELATED
from firestore_repo import FirestoreRepo
from place_mapper import content_type_id_of, is_actual_place_candidate, looks_like_course_or_article_title


def is_non_actual_place_doc(place: dict) -> bool:
    name = place.get("name", "")
    content_type_id = str(place.get("contentTypeId", ""))
    row_like = {
        "title": name,
        "contenttypeid": content_type_id,
    }
    return not is_actual_place_candidate(row_like)


def main() -> None:
    parser = argparse.ArgumentParser(description="기존 Firestore 문서 정리")
    parser.add_argument("--dry-run", action="store_true", help="실제 변경 없이 대상만 출력")
    parser.add_argument("--delete-obsolete-fields", action="store_true", help="불필요 필드 삭제")
    parser.add_argument("--delete-non-actual-places", action="store_true", help="여행코스/기사형/비허용 contentType 문서 삭제")
    parser.add_argument("--delete-stale-relations", action="store_true", help="존재하지 않는 place를 참조하는 relation 삭제")
    parser.add_argument("--confirm", action="store_true", help="삭제/수정 실제 실행 확인 플래그")
    parser.add_argument("--region", default=None)
    args = parser.parse_args()

    repo = FirestoreRepo()
    places = repo.query_places(region=args.region) if args.region else repo.list_all_places()
    relations = repo.list_all_relations()

    print(f"[INFO] places={len(places)}, relations={len(relations)}, dryRun={args.dry_run}")
    print("[INFO] 실제 변경은 --dry-run 없이 --confirm을 함께 줘야 실행됩니다.")

    can_write = (not args.dry_run) and args.confirm

    deleted_place_ids: Set[str] = set()
    existing_place_ids: Set[str] = {str(p.get("contentId") or p.get("_id")) for p in places}

    if args.delete_obsolete_fields:
        print("\n[STEP] 불필요 필드 삭제 대상 확인")
        for p in places:
            cid = str(p.get("contentId") or p.get("_id"))
            present = []
            for fp in OBSOLETE_PLACE_FIELD_PATHS:
                top = fp.split(".")[0]
                if top in p:
                    present.append(fp)
            if present:
                print(f"  PLACE {cid} {p.get('name')} -> delete fields: {present}")
                if can_write:
                    repo.delete_fields_in_place(cid, present)

        for r in relations:
            rid = str(r.get("relationId") or r.get("_id"))
            present = []
            for fp in OBSOLETE_RELATION_FIELD_PATHS:
                top = fp.split(".")[0]
                if top in r:
                    present.append(fp)
            if present:
                print(f"  RELATION {rid} -> delete fields: {present}")
                if can_write:
                    repo.delete_fields_in_relation(rid, present)

    if args.delete_non_actual_places:
        print("\n[STEP] 실제 관광지가 아닌 place 삭제 대상 확인")
        for p in places:
            cid = str(p.get("contentId") or p.get("_id"))
            if is_non_actual_place_doc(p):
                print(f"  DELETE PLACE {cid}: name={p.get('name')!r}, contentTypeId={p.get('contentTypeId')}")
                deleted_place_ids.add(cid)
                if can_write:
                    repo.delete_place(cid)

    if args.delete_stale_relations:
        print("\n[STEP] stale relation 삭제 대상 확인")
        # 삭제 예정 place도 없는 것으로 처리
        valid_ids = existing_place_ids - deleted_place_ids
        for r in relations:
            rid = str(r.get("relationId") or r.get("_id"))
            core_id = str(r.get("corePlaceContentId") or r.get("anchorContentId") or "")
            related_id = str(r.get("relatedContentId") or "")
            if not core_id or not related_id or core_id not in valid_ids or related_id not in valid_ids:
                print(f"  DELETE RELATION {rid}: core={core_id}, related={related_id}")
                if can_write:
                    repo.delete_relation(rid)

    if not can_write and (args.delete_obsolete_fields or args.delete_non_actual_places or args.delete_stale_relations):
        print("\n[NOTICE] 실제 반영하려면 --dry-run을 빼고 --confirm을 추가하세요.")

    print("\n[DONE] clean_existing_firestore.py 완료")


if __name__ == "__main__":
    main()
