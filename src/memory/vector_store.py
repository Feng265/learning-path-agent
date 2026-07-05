from __future__ import annotations

import hashlib
import math
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import chromadb


class HashEmbeddingFunction:
    def __init__(self, dimensions: int = 256) -> None:
        self.dimensions = dimensions

    @staticmethod
    def name() -> str:
        return "learning_path_hash_embedding"

    @staticmethod
    def build_from_config(config: dict[str, Any]) -> "HashEmbeddingFunction":
        return HashEmbeddingFunction(dimensions=int(config.get("dimensions", 256)))

    def get_config(self) -> dict[str, Any]:
        return {"dimensions": self.dimensions}

    def default_space(self) -> str:
        return "cosine"

    def supported_spaces(self) -> list[str]:
        return ["cosine", "l2", "ip"]

    def __call__(self, input: list[str]) -> list[list[float]]:  # noqa: A002 - Chroma expects this parameter name.
        return [self._embed(text) for text in input]

    def embed_query(self, input: list[str]) -> list[list[float]]:  # noqa: A002
        return self.__call__(input)

    def embed_documents(self, input: list[str]) -> list[list[float]]:  # noqa: A002
        return self.__call__(input)

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        tokens = [token.strip().lower() for token in text.replace("\n", " ").split() if token.strip()]
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:2], "big") % self.dimensions
            sign = 1.0 if digest[2] % 2 == 0 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]


class VectorMemory:
    def __init__(self, path: Path, collection_name: str) -> None:
        path.mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(path=str(path))
        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            embedding_function=HashEmbeddingFunction(),
            metadata={"description": "Learning notes and mistake memory"},
        )

    def add(self, topic: str, text: str, kind: str = "note") -> str:
        doc_id = str(uuid.uuid4())
        self.collection.add(
            ids=[doc_id],
            documents=[text],
            metadatas=[
                {
                    "topic": topic,
                    "kind": kind,
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                }
            ],
        )
        return doc_id

    def search(self, query: str, kind: str | None = None, limit: int = 5) -> list[dict[str, Any]]:
        where = {"kind": kind} if kind else None
        results = self.collection.query(query_texts=[query], n_results=limit, where=where)
        documents = results.get("documents", [[]])[0]
        metadatas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]
        output: list[dict[str, Any]] = []
        for index, document in enumerate(documents):
            metadata = metadatas[index] if index < len(metadatas) else {}
            output.append(
                {
                    "text": document,
                    "topic": metadata.get("topic", "general"),
                    "kind": metadata.get("kind", "note"),
                    "created_at": metadata.get("created_at", ""),
                    "distance": distances[index] if index < len(distances) else None,
                }
            )
        return output
