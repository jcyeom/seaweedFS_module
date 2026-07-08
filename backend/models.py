"""Pydantic 스키마 정의."""

from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, Field, StringConstraints


# ── Config ──────────────────────────────────────────────────────────────────

Scope = Literal["read", "write", "admin"]


class ApiKey(BaseModel):
    """스코프가 부여된 API 키. 원문은 저장하지 않고 sha256 해시만 보관."""
    id: str
    label: str = ""
    scopes: List[Scope] = Field(default_factory=lambda: ["read"])
    token_sha256: str
    created_at: str = ""


class AppConfig(BaseModel):
    filer_url: str = ""
    max_workers: int = Field(default=16, ge=1)
    retry_count: int = Field(default=3, ge=1)
    page_size: int = Field(default=100, ge=1)
    list_page_size: int = Field(default=1000, ge=1)
    timeout: int = Field(default=30, ge=1)

    # 인증 / 보안
    api_token: str = ""
    api_keys: List[ApiKey] = Field(default_factory=list)
    download_base_dir: str = ""
    upload_base_dir: str = ""
    folders: List[str] = Field(default_factory=lambda: ["accept", "non_accept"])
    cors_origins: List[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://localhost:8889"]
    )
    allowed_filer_hosts: List[str] = Field(default_factory=list)
    category_regex: str = r"^([A-Z]+_\d+)"

    # 메타 스토어 DB 경로("" 이면 config 옆 swm_meta.db 기본값 사용)
    db_path: str = ""


class AppConfigUpdate(BaseModel):
    filer_url: Optional[str] = None
    max_workers: Optional[int] = Field(default=None, ge=1)
    retry_count: Optional[int] = Field(default=None, ge=1)
    page_size: Optional[int] = Field(default=None, ge=1)
    list_page_size: Optional[int] = Field(default=None, ge=1)
    timeout: Optional[int] = Field(default=None, ge=1)
    download_base_dir: Optional[str] = None
    upload_base_dir: Optional[str] = None
    folders: Optional[List[str]] = None
    cors_origins: Optional[List[str]] = None
    allowed_filer_hosts: Optional[List[str]] = None
    category_regex: Optional[str] = None


# ── File ────────────────────────────────────────────────────────────────────

class FileEntry(BaseModel):
    name: str
    size: int
    category: str
    tags: List[str] = Field(default_factory=list)


_Tag = Annotated[str, StringConstraints(max_length=64)]


class TagUpdate(BaseModel):
    tags: List[_Tag] = Field(default_factory=list, max_length=50)


class ApiKeyCreate(BaseModel):
    label: str = ""
    scopes: List[Scope] = Field(default_factory=lambda: ["read"])


class ApiKeyInfo(BaseModel):
    """키 메타(원문/해시 제외)."""
    id: str
    label: str
    scopes: List[Scope]
    created_at: str


class ApiKeyCreated(ApiKeyInfo):
    """생성 직후 1회만 원문 토큰을 포함해 반환."""
    token: str


class FileListResponse(BaseModel):
    folder: str
    total: int
    page: int
    page_size: int
    files: List[FileEntry]


class CategoryStat(BaseModel):
    category: str
    count: int


class StatsResponse(BaseModel):
    folder: str
    total: int
    categories: List[CategoryStat]


# ── Task ────────────────────────────────────────────────────────────────────

class TaskState(BaseModel):
    task_id: str
    task_type: Literal["upload", "download"]
    status: Literal["pending", "running", "completed", "cancelled", "failed"] = "pending"
    total: int = 0
    completed: int = 0
    failed: int = 0
    skipped: int = 0
    rate: float = 0.0
    elapsed: float = 0.0
    errors: List[str] = Field(default_factory=list)


class UploadRequest(BaseModel):
    local_dir: str
    remote_dir: str = "accept"
    pattern: str = "*.jpg"


class DownloadRequest(BaseModel):
    remote_dir: str = "accept"
    local_dir: str
    category: Optional[str] = None
    skip_existing: bool = True


class ConnectionTestResult(BaseModel):
    ok: bool
    version: str = ""
    error: str = ""
