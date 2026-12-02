# SPDX-License-Identifier: Apache-2.0
"""岗位来源（JSON 接口采集）的请求 / 响应 Schema。

请求信息（URL / 方法 / 头 / 体 / 筛选）全部由用户保存与编辑，业务层不硬编码站点；
``kind`` 只是"用哪个适配器"的选择键。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

#: 单个来源一次采集最多翻多少页（保护接口与人；页面默认 1 页）。
MAX_COLLECT_PAGES = 20
#: 每页条数上限（不同接口口径不一，取保守值）。
MAX_PAGE_SIZE = 100


class JobSourceInput(BaseModel):
    """新建 / 更新一个来源的入参。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="", max_length=64)
    kind: str = Field(default="iguopin", max_length=32)
    request_url: str = Field(default="", max_length=2048)
    request_method: Literal["POST", "GET"] = "POST"
    headers: dict[str, str] = Field(default_factory=dict)
    body: dict[str, Any] = Field(default_factory=dict)
    filters: dict[str, Any] = Field(default_factory=dict)
    auto_enabled: bool = False

    @field_validator("request_url")
    @classmethod
    def url_must_be_http(cls, value: str) -> str:
        text = value.strip()
        if text and not text.lower().startswith(("http://", "https://")):
            raise ValueError("请求地址必须以 http:// 或 https:// 开头")
        return text

    @field_validator("headers")
    @classmethod
    def headers_keys_str(cls, value: dict[str, str]) -> dict[str, str]:
        # 头名统一转成字符串并去空白，避免一个 null / 数字键把适配器拼崩。
        clean: dict[str, str] = {}
        for key, item in value.items():
            name = str(key).strip()
            if name:
                clean[name] = "" if item is None else str(item)
        return clean


class JobSourceOut(BaseModel):
    """一个来源的对外视图。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    kind: str
    request_url: str
    request_method: str
    headers: dict[str, str] = Field(default_factory=dict)
    body: dict[str, Any] = Field(default_factory=dict)
    filters: dict[str, Any] = Field(default_factory=dict)
    auto_enabled: bool
    last_run_at: datetime | None = None
    last_result: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_model(cls, source: Any) -> JobSourceOut:
        """把 ORM 行的 headers_json/body_json/filters_json 映射到对外的 headers/body/filters。"""
        return cls(
            id=source.id,
            name=source.name,
            kind=source.kind,
            request_url=source.request_url,
            request_method=source.request_method,
            headers=dict(source.headers_json or {}),
            body=dict(source.body_json or {}),
            filters=dict(source.filters_json or {}),
            auto_enabled=bool(source.auto_enabled),
            last_run_at=source.last_run_at,
            last_result=dict(source.last_result or {}),
            created_at=source.created_at,
            updated_at=source.updated_at,
        )


class JobSourceCollectIn(BaseModel):
    """手动采集一次的参数。"""

    model_config = ConfigDict(extra="forbid")

    pages: int = Field(default=1, ge=1, le=MAX_COLLECT_PAGES)
    page_size: int = Field(default=20, ge=1, le=MAX_PAGE_SIZE)


class JobSourceCollectOut(BaseModel):
    """一次采集的结果计数（逐条去重后的口径）。"""

    source_id: int
    total: int = 0
    staged: int = 0
    duplicate: int = 0
    skipped: int = 0
    pages: int = 0
    failed: bool = False
    error: str = ""


class AutoCollectSourceResult(BaseModel):
    source_id: int
    staged: int = 0
    duplicate: int = 0
    failed: bool = False
    error: str = ""


class AutoCollectOut(BaseModel):
    """自动采集检查的返回：这次真正采了哪些来源，以及各自结果。"""

    collected: list[AutoCollectSourceResult] = Field(default_factory=list)


class AdapterOut(BaseModel):
    """可选适配器（前端来源下拉用）。"""

    kind: str
    label: str


__all__ = [
    "AdapterOut",
    "AutoCollectOut",
    "AutoCollectSourceResult",
    "JobSourceCollectIn",
    "JobSourceCollectOut",
    "JobSourceInput",
    "JobSourceOut",
    "MAX_COLLECT_PAGES",
    "MAX_PAGE_SIZE",
]
