# SPDX-License-Identifier: Apache-2.0
"""岗位来源适配器的抽象与公共数据结构。

与 services/sites（浏览器 CDP 采集站点）刻意分开：那边是"打开网页、读 DOM"，
这边是"直接打一个 JSON 接口、读返回结构"。两者共用同一个下游——采集结果都落进
**备选岗位暂存区**（services.candidate_jobs.stage_candidate_job），之后由用户在
投递台里勾选再导入岗位广场，去重也与既有链路同一份实现。

加一个来源 = 加一个适配器类 + 在 registry 注册一行，业务层不动。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class JobSourceError(Exception):
    """一次来源采集的失败。detail 会直接展示给用户。"""

    def __init__(self, detail: str, *, category: str = "source_error") -> None:
        super().__init__(detail)
        self.detail = detail
        self.category = category


@dataclass(frozen=True)
class RawJob:
    """来源返回的一条岗位（已归一化，但还没落库）。"""

    title: str = ""
    company: str = ""
    location: str = ""
    salary: str = ""
    description: str = ""
    requirements: str = ""
    additional_info: str = ""
    source_url: str = ""
    #: 发布时间（原文文本，如 "2026-09-16"）。空串 = 该来源不提供。
    posted_at: str = ""
    #: 报名截止时间（原文文本，如 "2027-03-07"）。空串 = 该来源不提供或常年开放。
    deadline: str = ""
    #: 来源内的稳定唯一键（如 iguopin 的 job_id）。用于精确去重；空串 = 该来源不提供。
    external_id: str = ""
    job_type: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SourceConfig:
    """一次采集的输入：用户可配置的请求信息 + 筛选条件。"""

    request_url: str = ""
    request_method: str = "POST"
    headers: dict[str, str] = field(default_factory=dict)
    body_template: dict[str, Any] = field(default_factory=dict)
    filters: dict[str, Any] = field(default_factory=dict)
    page: int = 1
    page_size: int = 20

    def merged_body(self, overrides: dict[str, Any]) -> dict[str, Any]:
        """返回一份新的请求体：在 body_template 基础上叠加 overrides（不修改原件）。"""
        body = _deep_copy(self.body_template)
        for key, value in overrides.items():
            body[key] = value
        return body


def _deep_copy(value: Any) -> Any:
    """只对 dict/list 做浅层深拷贝（接口请求体最多两层嵌套，够用且不引依赖）。"""
    if isinstance(value, dict):
        return {key: _deep_copy(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_deep_copy(item) for item in value]
    return value


@dataclass(frozen=True)
class SourcePage:
    """来源一页的采集结果。"""

    jobs: tuple[RawJob, ...]
    total: int = 0
    has_more: bool = False


class JobSourceAdapter(ABC):
    """一个岗位来源适配器：一次 = 打接口 + 把返回映射成 RawJob 列表。"""

    #: 来源标识（存进 job_source.kind；也是前端下拉的 value）。
    kind: str = ""
    #: 界面显示名。
    label: str = ""

    @abstractmethod
    def build_request(self, config: SourceConfig) -> tuple[str, str, dict[str, str], dict[str, Any]]:
        """返回 (url, method, headers, json_body)。"""

    @abstractmethod
    def parse_response(self, payload: Any, *, page: int, page_size: int) -> SourcePage:
        """把接口返回的 JSON 解析成 SourcePage。解析不出时抛 JobSourceError。"""

    def default_body_template(self) -> dict[str, Any]:
        return {}

    def default_headers(self) -> dict[str, str]:
        return {}


__all__ = [
    "JobSourceAdapter",
    "JobSourceError",
    "RawJob",
    "SourceConfig",
    "SourcePage",
]
