from __future__ import annotations

from pathlib import Path
import sys
from typing import List

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from config import EMBEDDING_DIMENSION, EMBEDDING_MODEL, EMBEDDING_TASK_TYPE, PROJECT_ID, VERTEX_LOCATION


class VertexEmbeddingClient:
    def __init__(self) -> None:
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise RuntimeError("google-genai가 설치되어 있지 않습니다. pip install -r requirements-v6.txt 를 실행하세요.") from exc

        self.types = types
        self.client = genai.Client(vertexai=True, project=PROJECT_ID, location=VERTEX_LOCATION)

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        cfg = self.types.EmbedContentConfig(
            task_type=EMBEDDING_TASK_TYPE,
            output_dimensionality=EMBEDDING_DIMENSION,
        )
        response = self.client.models.embed_content(
            model=EMBEDDING_MODEL,
            contents=texts,
            config=cfg,
        )
        vectors = []
        for emb in response.embeddings:
            vectors.append([float(v) for v in emb.values])
        return vectors
