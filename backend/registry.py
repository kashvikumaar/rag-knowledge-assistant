import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from backend.vector_store import PROJECT_ROOT


REGISTRY_DB = PROJECT_ROOT / "document_registry.sqlite3"


def _connect():
    conn = sqlite3.connect(REGISTRY_DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_registry():
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                document_id TEXT PRIMARY KEY,
                filename TEXT NOT NULL,
                file_type TEXT NOT NULL,
                file_hash TEXT NOT NULL UNIQUE,
                upload_timestamp TEXT NOT NULL,
                status TEXT NOT NULL,
                chunk_count INTEGER NOT NULL DEFAULT 0,
                file_path TEXT NOT NULL
            )
            """
        )
        conn.commit()


def _row_to_dict(row):
    if row is None:
        return None
    return {
        "document_id": row["document_id"],
        "filename": row["filename"],
        "file_type": row["file_type"],
        "file_hash": row["file_hash"],
        "upload_timestamp": row["upload_timestamp"],
        "status": row["status"],
        "chunk_count": row["chunk_count"],
        "file_path": row["file_path"],
    }


def get_document_by_hash(file_hash: str):
    init_registry()
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM documents WHERE file_hash = ?",
            (file_hash,),
        ).fetchone()
    return _row_to_dict(row)


def get_document(document_id: str):
    init_registry()
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM documents WHERE document_id = ?",
            (document_id,),
        ).fetchone()
    return _row_to_dict(row)


def list_documents():
    init_registry()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT document_id, filename, file_type, upload_timestamp, status, chunk_count
            FROM documents
            ORDER BY upload_timestamp DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def list_document_records():
    init_registry()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM documents ORDER BY upload_timestamp DESC"
        ).fetchall()
    return [_row_to_dict(row) for row in rows]


def list_ready_document_ids():
    init_registry()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT document_id FROM documents WHERE status = ?",
            ("ready",),
        ).fetchall()
    return [row["document_id"] for row in rows]


def create_document_record(
    document_id: str,
    filename: str,
    file_type: str,
    file_hash: str,
    file_path: Path,
    status: str = "processing",
):
    init_registry()
    upload_timestamp = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO documents (
                document_id,
                filename,
                file_type,
                file_hash,
                upload_timestamp,
                status,
                chunk_count,
                file_path
            )
            VALUES (?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                document_id,
                filename,
                file_type,
                file_hash,
                upload_timestamp,
                status,
                str(file_path),
            ),
        )
        conn.commit()


def update_document_status(document_id: str, status: str, chunk_count: int = 0):
    init_registry()
    with _connect() as conn:
        conn.execute(
            """
            UPDATE documents
            SET status = ?, chunk_count = ?
            WHERE document_id = ?
            """,
            (status, chunk_count, document_id),
        )
        conn.commit()


def delete_document_record(document_id: str):
    init_registry()
    with _connect() as conn:
        conn.execute("DELETE FROM documents WHERE document_id = ?", (document_id,))
        conn.commit()


def clear_registry():
    init_registry()
    with _connect() as conn:
        conn.execute("DELETE FROM documents")
        conn.commit()
