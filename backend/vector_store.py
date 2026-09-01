from pathlib import Path
from typing import Iterable

from langchain_community.vectorstores import Chroma
from langchain_huggingface import HuggingFaceEmbeddings


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_DIR = PROJECT_ROOT / "db"
EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"
DEFAULT_RETRIEVAL_K = 5

_embedding_model = None
_vector_store = None


def get_embedding_model():
    global _embedding_model
    if _embedding_model is None:
        _embedding_model = HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL_NAME)
    return _embedding_model


def get_vector_store():
    global _vector_store
    if _vector_store is None:
        DB_DIR.mkdir(parents=True, exist_ok=True)
        _vector_store = Chroma(
            persist_directory=str(DB_DIR),
            embedding_function=get_embedding_model(),
        )
    return _vector_store


def add_document_chunks(chunks, chunk_ids):
    vectordb = get_vector_store()
    vectordb.add_documents(chunks, ids=chunk_ids)
    if hasattr(vectordb, "persist"):
        vectordb.persist()


def delete_document_vectors(document_id: str):
    vectordb = get_vector_store()
    vectordb._collection.delete(where={"document_id": document_id})
    if hasattr(vectordb, "persist"):
        vectordb.persist()


def count_document_vectors(document_id: str) -> int:
    vectordb = get_vector_store()
    result = vectordb._collection.get(where={"document_id": document_id}, include=[])
    return len(result.get("ids", []))


def similarity_search_ready_documents(
    question: str,
    document_ids: Iterable[str],
    k: int = DEFAULT_RETRIEVAL_K,
):
    ids = list(document_ids)
    if not ids:
        return []

    if len(ids) == 1:
        metadata_filter = {"document_id": ids[0]}
    else:
        metadata_filter = {"document_id": {"$in": ids}}

    vectordb = get_vector_store()
    return vectordb.similarity_search(question, k=k, filter=metadata_filter)
