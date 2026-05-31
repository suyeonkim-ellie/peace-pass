from __future__ import annotations

from pathlib import Path
import sys
from typing import Dict, Iterable, List, Optional, Sequence

from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from config import FIRESTORE_DATABASE, PLACE_COLLECTION, PROJECT_ID, RELATION_COLLECTION


class FirestoreV6Repo:
    def __init__(self, place_collection: str = PLACE_COLLECTION, relation_collection: str = RELATION_COLLECTION) -> None:
        self.db = firestore.Client(project=PROJECT_ID, database=FIRESTORE_DATABASE)
        self.places = self.db.collection(place_collection)
        self.relations = self.db.collection(relation_collection)

    def collection(self, name: str):
        return self.db.collection(name)

    def save_place(self, doc: Dict, merge: bool = False) -> None:
        self.places.document(str(doc["contentId"])).set(doc, merge=merge)

    def save_relation(self, doc: Dict, merge: bool = False) -> None:
        self.relations.document(str(doc["relationId"])).set(doc, merge=merge)

    def get_place(self, content_id: str) -> Optional[Dict]:
        snap = self.places.document(str(content_id)).get()
        if not snap.exists:
            return None
        data = snap.to_dict() or {}
        data["_id"] = snap.id
        return data

    def list_places(self, region: str | None = None, is_dmz: bool | None = None) -> List[Dict]:
        q = self.places
        if region:
            q = q.where(filter=FieldFilter("region", "==", region))
        if is_dmz is not None:
            q = q.where(filter=FieldFilter("isDMZ", "==", is_dmz))
        docs = []
        for snap in q.stream():
            data = snap.to_dict() or {}
            data["_id"] = snap.id
            docs.append(data)
        return docs

    def list_relations(self, region: str | None = None) -> List[Dict]:
        if not region:
            snaps = self.relations.stream()
        else:
            # corePlaceName/relatedName만 있는 구조이므로 region 필터를 위해 places 기준으로 후처리할 수도 있지만,
            # v6 관계는 같은 region끼리만 저장하는 것을 전제로 한다. 여기서는 전체 relation을 읽고 후처리한다.
            snaps = self.relations.stream()
        docs = []
        for snap in snaps:
            data = snap.to_dict() or {}
            data["_id"] = snap.id
            docs.append(data)
        return docs

    def relation_lookup_by_region(self, region: str) -> Dict[tuple[str, str], float]:
        places = self.list_places(region=region)
        ids = {str(p.get("contentId")) for p in places}
        lookup: Dict[tuple[str, str], float] = {}
        for r in self.list_relations():
            a = str(r.get("corePlaceContentId") or "")
            b = str(r.get("relatedContentId") or "")
            if not a or not b or a not in ids or b not in ids:
                continue
            try:
                lookup[(a, b)] = float(r.get("distanceKm"))
            except (TypeError, ValueError):
                continue
        return lookup

    def delete_collection(self, collection_name: str, batch_size: int = 300) -> int:
        col = self.db.collection(collection_name)
        total = 0
        while True:
            docs = list(col.limit(batch_size).stream())
            if not docs:
                break
            batch = self.db.batch()
            for doc in docs:
                batch.delete(doc.reference)
            batch.commit()
            total += len(docs)
            print(f"[DELETE] {collection_name}: {total}개 삭제")
        return total
