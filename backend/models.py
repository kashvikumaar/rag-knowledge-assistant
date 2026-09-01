from pydantic import BaseModel


class QueryRequest(BaseModel):
    question: str


class Source(BaseModel):
    document_id: str
    filename: str
    page: int | None = None


class QueryResponse(BaseModel):
    answer: str
    sources: list[Source]


class UploadResult(BaseModel):
    document_id: str | None
    filename: str
    status: str
    chunks_created: int
    error: str | None = None


class DeleteResult(BaseModel):
    document_id: str
    status: str
    chunks_deleted: int
    file_deleted: bool
    error: str | None = None
