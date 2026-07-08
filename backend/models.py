"""Pydantic 스키마 정의."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


# ── Config ──────────────────────────────────────────────────────────────────

class AppConfig(BaseModel):
    filer_url: str = ""
    max_workers: int = Field(default=16, ge=1)
    retry_count: int = Field(default=3, ge=1)
    page_size: int = Field(default=100, ge=1)
    list_page_size: int = Field(default=1000, ge=1)
    timeout: int = Field(default=30, ge=1)

    # 인증 / 보안
    api_token: str = ""
    download_base_dir: str = ""
    upload_base_dir: str = ""
    folders: List[str] = Field(default_factory=lambda: ["accept", "non_accept"])
    cors_origins: List[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://localhost:8889"]
    )
    allowed_filer_hosts: List[str] = Field(default_factory=list)
    category_regex: str = r"^([A-Z]+_\d+)"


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
