from __future__ import annotations

from pathlib import Path
import sys
import argparse
from typing import Dict, List

from google.cloud.firestore_v1.vector import Vector

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from config import EMBEDDING_BATCH_SIZE, PLACE_COLLECTION
from embedding_client import VertexEmbeddingClient
from firestore_v6_repo import FirestoreV6Repo


def chunks(items: List[Dict], size: int):
    for i in range(0, len(items), size):
        yield items[i:i + size]


def main() -> None:
    parser = argparse.ArgumentParser(description="v6 places 문서의 rag_text_source를 embedding_vector로 변환해 저장합니다.")
    parser.add_argument("--region", default=None)
    parser.add_argument("--only-missing", action="store_true", help="embedding_vector 없는 문서만 처리")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    repo = FirestoreV6Repo(place_collection=PLACE_COLLECTION)
    docs = repo.list_places(region=args.region)
    if args.only_missing:
        docs = [d for d in docs if "embedding_vector" not in d]
    if args.limit:
        docs = docs[:args.limit]

    print("[BUILD embeddings]")
    print(f"- collection: {PLACE_COLLECTION}")
    print(f"- region: {args.region or 'ALL'}")
    print(f"- docs: {len(docs)}")
    print(f"- dryRun: {args.dry_run}")

    if args.dry_run:
        for d in docs[:5]:
            print(f"  sample: {d.get('contentId')} / {d.get('name')} / textLen={len(d.get('rag_text_source') or '')}")
        return

    embedder = VertexEmbeddingClient()
    saved = 0
    for batch in chunks(docs, EMBEDDING_BATCH_SIZE):
        texts = [d.get("rag_text_source") or d.get("name") or "" for d in batch]
        vectors = embedder.embed_texts(texts)
        for doc, vec in zip(batch, vectors):
            update_doc = dict(doc)
            update_doc.pop("_id", None)
            update_doc["embedding_vector"] = Vector(vec)
            repo.save_place(update_doc, merge=True)
            saved += 1
        print(f"[SAVE] embeddings: {saved}/{len(docs)}")

    print("[DONE]")


if __name__ == "__main__":
    main()
