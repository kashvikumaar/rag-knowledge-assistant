from pathlib import Path
from hashlib import sha256
from uuid import uuid4

from fastapi import UploadFile
from langchain_community.document_loaders import (
    CSVLoader,
    Docx2txtLoader,
    PyPDFLoader,
    TextLoader,
)
from langchain_text_splitters import RecursiveCharacterTextSplitter

from backend.models import UploadResult
from backend.registry import (
    create_document_record,
    delete_document_record,
    get_document_by_hash,
    update_document_status,
)
from backend.vector_store import (
    PROJECT_ROOT,
    add_document_chunks,
    delete_document_vectors,
)


UPLOAD_DIR = PROJECT_ROOT / "uploads"
SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".docx", ".md", ".markdown", ".csv"}
CHUNK_SIZE = 500
CHUNK_OVERLAP = 50


def _safe_filename(filename: str) -> str:
    return Path(filename).name.replace("\x00", "").strip()


def _get_file_type(filename: str) -> str:
    return Path(filename).suffix.lower()


def _get_loader(file_path: Path, file_type: str):
    if file_type == ".pdf":
        return PyPDFLoader(str(file_path))
    if file_type == ".docx":
        return Docx2txtLoader(str(file_path))
    if file_type in {".txt", ".md", ".markdown"}:
        return TextLoader(str(file_path), encoding="utf-8", autodetect_encoding=True)
    if file_type == ".csv":
        return CSVLoader(str(file_path), encoding="utf-8")
    raise ValueError(f"Unsupported file format: {file_type}")


async def ingest_upload(file: UploadFile) -> UploadResult:
    original_filename = _safe_filename(file.filename or "")
    if not original_filename:
        return UploadResult(
            document_id=None,
            filename="",
            status="failed",
            chunks_created=0,
            error="Uploaded file must have a filename.",
        )

    file_type = _get_file_type(original_filename)
    if file_type not in SUPPORTED_EXTENSIONS:
        return UploadResult(
            document_id=None,
            filename=original_filename,
            status="failed",
            chunks_created=0,
            error=(
                f"Unsupported file format '{file_type or 'unknown'}'. "
                "Supported formats are: PDF, TXT, DOCX, Markdown, CSV."
            ),
        )

    content = await file.read()
    if not content:
        return UploadResult(
            document_id=None,
            filename=original_filename,
            status="failed",
            chunks_created=0,
            error="Uploaded file is empty.",
        )

    file_hash = sha256(content).hexdigest()
    existing_document = get_document_by_hash(file_hash)
    if existing_document is not None and existing_document["status"] in {"ready", "processing"}:
        return UploadResult(
            document_id=existing_document["document_id"],
            filename=original_filename,
            status="duplicate",
            chunks_created=0,
            error="This file has already been uploaded.",
        )
    if existing_document is not None:
        delete_document_record(existing_document["document_id"])

    document_id = str(uuid4())
    saved_path = UPLOAD_DIR / f"{document_id}_{original_filename}"

    try:
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        saved_path.write_bytes(content)
        create_document_record(
            document_id=document_id,
            filename=original_filename,
            file_type=file_type.lstrip("."),
            file_hash=file_hash,
            file_path=saved_path,
        )

        loader = _get_loader(saved_path, file_type)
        documents = loader.load()

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=CHUNK_SIZE,
            chunk_overlap=CHUNK_OVERLAP,
        )
        chunks = splitter.split_documents(documents)

        for index, chunk in enumerate(chunks):
            source_metadata = chunk.metadata or {}
            metadata = {
                "document_id": document_id,
                "filename": original_filename,
                "file_type": file_type.lstrip("."),
                "chunk_index": index,
            }
            if source_metadata.get("page") is not None:
                metadata["page"] = source_metadata["page"]

            chunk.metadata = metadata

        if chunks:
            chunk_ids = [f"{document_id}:{index}" for index in range(len(chunks))]
            add_document_chunks(chunks, chunk_ids)
        update_document_status(document_id, "ready", len(chunks))

        return UploadResult(
            document_id=document_id,
            filename=original_filename,
            status="ready",
            chunks_created=len(chunks),
        )
    except Exception as exc:
        try:
            delete_document_vectors(document_id)
        except Exception:
            pass
        if saved_path.exists():
            saved_path.unlink()
        update_document_status(document_id, "failed", 0)
        return UploadResult(
            document_id=document_id,
            filename=original_filename,
            status="failed",
            chunks_created=0,
            error=f"Failed to process file: {exc}",
        )
