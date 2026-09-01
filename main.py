import os
from pathlib import Path

import requests
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from backend.ingestion import ingest_upload
from backend.models import QueryRequest
from backend.registry import (
    clear_registry,
    delete_document_record,
    get_document,
    init_registry,
    list_ready_document_ids,
    list_document_records,
    list_documents,
)
from backend.vector_store import (
    DEFAULT_RETRIEVAL_K,
    count_document_vectors,
    delete_document_vectors,
    get_vector_store,
    similarity_search_ready_documents,
)


load_dotenv()
api_key = os.getenv("OPENROUTER_API_KEY")
retrieval_k = int(os.getenv("RETRIEVAL_K", DEFAULT_RETRIEVAL_K))
openrouter_model = os.getenv("OPENROUTER_MODEL", "meta-llama/llama-3-8b-instruct")
openrouter_max_tokens = int(os.getenv("OPENROUTER_MAX_TOKENS", "300"))
openrouter_timeout = int(os.getenv("OPENROUTER_TIMEOUT", "30"))
init_registry()

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def _build_context(docs):
    context_blocks = []
    for index, doc in enumerate(docs, start=1):
        metadata = doc.metadata or {}
        page = metadata.get("page")
        page_text = f", page: {page}" if page is not None else ""
        context_blocks.append(
            "\n".join(
                [
                    f"[Source {index}]",
                    f"document_id: {metadata.get('document_id', 'unknown')}",
                    f"filename: {metadata.get('filename', 'unknown')}",
                    f"file_type: {metadata.get('file_type', 'unknown')}{page_text}",
                    f"chunk_index: {metadata.get('chunk_index', 'unknown')}",
                    "content:",
                    doc.page_content,
                ]
            )
        )
    return "\n\n".join(context_blocks)


def _build_prompt(question, docs):
    context = _build_context(docs)
    return f"""
You are a general-purpose document-based RAG assistant.

Use the retrieved context below as the primary basis for your answer.
Synthesize information across multiple uploaded documents when that is needed.
Never invent facts, sources, filenames, document IDs, or page numbers.
If the uploaded documents do not contain enough information to answer, say that clearly.
Do not assume the uploaded documents are about any particular subject.

Retrieved context:
{context}

Question:
{question}
"""


def _source_from_metadata(metadata):
    return {
        "document_id": metadata["document_id"],
        "filename": metadata["filename"],
        "page": metadata.get("page"),
    }


def _sources_from_docs(docs):
    sources = []
    seen = set()
    for doc in docs:
        metadata = doc.metadata or {}
        if "document_id" not in metadata or "filename" not in metadata:
            continue
        source = _source_from_metadata(metadata)
        key = (source["document_id"], source["filename"], source["page"])
        if key not in seen:
            seen.add(key)
            sources.append(source)
    return sources


def _call_openrouter(prompt):
    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="OPENROUTER_API_KEY is not configured.",
        )

    try:
        res = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": openrouter_model,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": openrouter_max_tokens,
            },
            timeout=openrouter_timeout,
        )
    except requests.RequestException as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to reach OpenRouter: {exc}",
        ) from exc

    if res.status_code >= 400:
        raise HTTPException(
            status_code=502,
            detail=f"OpenRouter returned an error with status {res.status_code}.",
        )

    try:
        response_json = res.json()
    except ValueError as exc:
        raise HTTPException(
            status_code=502,
            detail="OpenRouter returned an invalid JSON response.",
        ) from exc

    try:
        return response_json["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise HTTPException(
            status_code=502,
            detail="OpenRouter response did not include an answer.",
        ) from exc


def rag_query(question):
    clean_question = question.strip()
    if not clean_question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    ready_document_ids = list_ready_document_ids()
    if not ready_document_ids:
        return {
            "answer": "No ready uploaded documents are available yet. Upload documents before asking questions.",
            "sources": [],
        }

    try:
        docs = similarity_search_ready_documents(
            clean_question,
            ready_document_ids,
            k=retrieval_k,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve documents from Chroma: {exc}",
        ) from exc

    if not docs:
        return {
            "answer": "I could not find relevant information in the uploaded documents for that question.",
            "sources": [],
        }

    prompt = _build_prompt(clean_question, docs)
    answer = _call_openrouter(prompt)
    return {"answer": answer, "sources": _sources_from_docs(docs)}


@app.post("/ask")
def ask(req: QueryRequest):
    return rag_query(req.question)


@app.post("/upload")
async def upload(files: list[UploadFile] = File(...)):
    results = []
    for file in files:
        result = await ingest_upload(file)
        results.append(result.model_dump())

    return {"files": results}


@app.get("/documents")
def documents():
    return {"documents": list_documents()}


@app.delete("/documents/{document_id}")
def delete_document(document_id: str):
    document = get_document(document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    chunks_deleted = count_document_vectors(document_id)
    file_deleted = False
    error = None

    try:
        delete_document_vectors(document_id)
        file_path = Path(document["file_path"])
        if file_path.exists():
            file_path.unlink()
            file_deleted = True
        delete_document_record(document_id)
    except Exception as exc:
        error = str(exc)

    if error is not None:
        return {
            "document_id": document_id,
            "status": "failed",
            "chunks_deleted": 0,
            "file_deleted": file_deleted,
            "error": f"Failed to delete document: {error}",
        }

    return {
        "document_id": document_id,
        "status": "deleted",
        "chunks_deleted": chunks_deleted,
        "file_deleted": file_deleted,
        "error": None,
    }


@app.post("/reset")
def reset_documents():
    documents_to_reset = list_document_records()
    results = []

    for document in documents_to_reset:
        document_id = document["document_id"]
        chunks_deleted = count_document_vectors(document_id)
        file_deleted = False
        error = None

        try:
            delete_document_vectors(document_id)
            file_path = Path(document["file_path"])
            if file_path.exists():
                file_path.unlink()
                file_deleted = True
        except Exception as exc:
            error = str(exc)

        results.append(
            {
                "document_id": document_id,
                "filename": document["filename"],
                "status": "deleted" if error is None else "failed",
                "chunks_deleted": chunks_deleted if error is None else 0,
                "file_deleted": file_deleted,
                "error": error,
            }
        )

    if all(result["status"] == "deleted" for result in results):
        clear_registry()

    return {
        "status": "reset" if all(result["status"] == "deleted" for result in results) else "partial_failure",
        "documents_removed": sum(1 for result in results if result["status"] == "deleted"),
        "files": results,
    }
