from __future__ import annotations

# 실행 위치가 프로젝트 루트이든 backend/scripts이든 import가 깨지지 않게 한다.
from pathlib import Path
import sys
_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from typing import Dict, Iterable, List, Optional, Sequence

from google.cloud import firestore
from google.cloud.firestore_v1 import DELETE_FIELD
from google.cloud.firestore_v1.base_query import FieldFilter

from config import FIRESTORE_DATABASE, PLACE_COLLECTION, PROJECT_ID, RELATION_COLLECTION


class FirestoreRepo:
    def __init__(self) -> None:
        self.db = firestore.Client(project=PROJECT_ID, database=FIRESTORE_DATABASE)
        self.place_col = self.db.collection(PLACE_COLLECTION)
        self.relation_col = self.db.collection(RELATION_COLLECTION)

    def save_place(self, place: Dict, merge: bool = False) -> None:
        # merge=False가 기본이다. 기존 불필요 필드를 자동으로 제거하기 위해 문서 전체를 새 구조로 교체한다.
        self.place_col.document(str(place["contentId"])).set(place, merge=merge)

    def save_relation(self, relation: Dict, merge: bool = False) -> None:
        self.relation_col.document(str(relation["relationId"])).set(relation, merge=merge)

    def get_place(self, content_id: str) -> Optional[Dict]:
        snap = self.place_col.document(str(content_id)).get()
        if not snap.exists:
            return None
        data = snap.to_dict() or {}
        data["_id"] = snap.id
        return data

    def get_places_by_ids(self, content_ids: Sequence[str]) -> List[Dict]:
        result = []
        for cid in content_ids:
            doc = self.get_place(cid)
            if doc:
                result.append(doc)
        return result

    def query_places(self, region: Optional[str] = None, place_role: Optional[str] = None) -> List[Dict]:
        q = self.place_col
        if region:
            q = q.where(filter=FieldFilter("region", "==", region))
        if place_role:
            q = q.where(filter=FieldFilter("placeRole", "==", place_role))
        docs = []
        for snap in q.stream():
            data = snap.to_dict() or {}
            data["_id"] = snap.id
            docs.append(data)
        return docs

    def list_all_places(self) -> List[Dict]:
        docs = []
        for snap in self.place_col.stream():
            data = snap.to_dict() or {}
            data["_id"] = snap.id
            docs.append(data)
        return docs

    def list_all_relations(self) -> List[Dict]:
        docs = []
        for snap in self.relation_col.stream():
            data = snap.to_dict() or {}
            data["_id"] = snap.id
            docs.append(data)
        return docs

    def query_relations_for_core(self, core_place_content_id: str, same_region_only: bool = True) -> List[Dict]:
        q = self.relation_col.where(filter=FieldFilter("corePlaceContentId", "==", str(core_place_content_id)))
        if same_region_only:
            q = q.where(filter=FieldFilter("isSameRegion", "==", True))
        docs = []
        for snap in q.stream():
            data = snap.to_dict() or {}
            data["_id"] = snap.id
            docs.append(data)
        return docs

    def query_relations_by_region(self, region: str) -> List[Dict]:
        docs = []
        q = self.relation_col.where(filter=FieldFilter("corePlaceRegion", "==", region)).where(filter=FieldFilter("isSameRegion", "==", True))
        for snap in q.stream():
            data = snap.to_dict() or {}
            data["_id"] = snap.id
            docs.append(data)
        return docs

    def delete_place(self, content_id: str) -> None:
        self.place_col.document(str(content_id)).delete()

    def delete_relation(self, relation_id: str) -> None:
        self.relation_col.document(str(relation_id)).delete()

    def delete_fields_in_place(self, content_id: str, field_paths: Iterable[str]) -> None:
        update_payload = {field_path: DELETE_FIELD for field_path in field_paths}
        if update_payload:
            self.place_col.document(str(content_id)).update(update_payload)

    def delete_fields_in_relation(self, relation_id: str, field_paths: Iterable[str]) -> None:
        update_payload = {field_path: DELETE_FIELD for field_path in field_paths}
        if update_payload:
            self.relation_col.document(str(relation_id)).update(update_payload)
