from __future__ import annotations

from pathlib import Path
import sys
import argparse
from typing import Dict, List

from google.cloud.firestore_v1.vector import Vector

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from config import EMBEDDING_BATCH_SIZE, OLD_PLACE_COLLECTION, PLACE_COLLECTION
from embedding_client import VertexEmbeddingClient
from firestore_v6_repo import FirestoreV6Repo
from schema_v6_mapper import build_v6_place_from_old


def chunks(items: List[Dict], size: int):
    for i in range(0, len(items), size):
        yield items[i:i + size]


def main() -> None:
    parser = argparse.ArgumentParser(description="기존 place 컬렉션을 v6 places 스키마로 변환합니다.")
    parser.add_argument("--source", default=OLD_PLACE_COLLECTION, help="기존 컬렉션명. 기본: place")
    parser.add_argument("--target", default=PLACE_COLLECTION, help="v6 대상 컬렉션명. 기본: places")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--with-embeddings", action="store_true", help="rag_text_source를 Vertex AI embedding으로 변환해 embedding_vector 저장")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    repo = FirestoreV6Repo(place_collection=args.target)
    source_col = repo.collection(args.source)

    source_docs = []
    for snap in source_col.stream():
        data = snap.to_dict() or {}
        data["_id"] = snap.id
        source_docs.append(data)
        if args.limit and len(source_docs) >= args.limit:
            break

    mapped = []
    skipped = 0
    for old in source_docs:
        doc = build_v6_place_from_old(old)
        if not doc:
            skipped += 1
            continue
        mapped.append(doc)

    print("[MIGRATE places]")
    print(f"- source: {args.source}")
    print(f"- target: {args.target}")
    print(f"- source docs: {len(source_docs)}")
    print(f"- mapped docs: {len(mapped)}")
    print(f"- skipped: {skipped}")
    print(f"- with embeddings: {args.with_embeddings}")
    print(f"- dryRun: {args.dry_run}")

    if args.dry_run:
        for doc in mapped[:5]:
            print(f"  sample: {doc['contentId']} / {doc['name']} / isDMZ={doc['isDMZ']} / styles={doc['style_tags']} / companions={doc['companion_tags']}")
        return

    embedder = VertexEmbeddingClient() if args.with_embeddings else None

    saved = 0
    if embedder:
        for batch in chunks(mapped, EMBEDDING_BATCH_SIZE):
            texts = [doc.get("rag_text_source") or doc.get("name") or "" for doc in batch]
            vectors = embedder.embed_texts(texts)
            for doc, vec in zip(batch, vectors):
                doc["embedding_vector"] = Vector(vec)
                repo.save_place(doc, merge=False)
                saved += 1
            print(f"[SAVE] places with embeddings: {saved}/{len(mapped)}")
    else:
        for doc in mapped:
            repo.save_place(doc, merge=False)
            saved += 1
            if saved % 50 == 0:
                print(f"[SAVE] places: {saved}/{len(mapped)}")

    print(f"[DONE] saved places: {saved}")


if __name__ == "__main__":
    main()
