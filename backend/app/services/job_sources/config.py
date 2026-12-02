# SPDX-License-Identifier: Apache-2.0
"""自建岗位来源（job_source）请求信息的组装与适配器缺省回落。

``services/job_sources`` 只关心"给定请求信息怎么打接口、怎么解析返回结构"，不知道数据
从哪来；这里把 ``JobSource`` 这一行（用户保存的请求链接）拼成适配器要的 ``SourceConfig``，
并把"用户没填的部分"用适配器的默认值补齐——这样迁移种入的行即便字段不全也能跑，用户
只改想改的那几项。
"""

from __future__ import annotations

from typing import Any

from ...models.job_source import JobSource
from .base import SourceConfig
from .registry import get_adapter


def config_from_source(source: JobSource, *, page: int, page_size: int) -> SourceConfig:
    """把一行 ``JobSource`` 拼成 ``SourceConfig``；缺省项留空，由适配器回落默认。

    头 / 体 / 筛选都是可空 JSON 列（老库或手改过的行可能是 ``None``），这里统一兜成
    空 dict：适配器只叠加"非空"的覆盖项，空 dict 等于不覆盖。
    """
    adapter = get_adapter(source.kind)
    headers = dict(source.headers_json or {})
    body = dict(source.body_json or {})
    filters = dict(source.filters_json or {})
    if adapter is not None:
        # 只有"这一项用户完全没填"时才补适配器默认，避免把用户显式清空的字段又填回来。
        if not headers:
            headers = adapter.default_headers()
        if not body:
            body = adapter.default_body_template()
    return SourceConfig(
        request_url=(source.request_url or "").strip(),
        request_method=(source.request_method or "POST").strip() or "POST",
        headers=headers,
        body_template=body,
        filters=filters,
        page=page,
        page_size=page_size,
    )


def request_parts(source: JobSource, *, page: int, page_size: int) -> dict[str, Any]:
    """返回一次请求的 (url, method, headers, body)；供采集服务与"试打一次"共用。

    未知 kind 抛 ``ValueError``（调用方转 422）：这不是网络错误，是配置错了。
    """
    adapter = get_adapter(source.kind)
    if adapter is None:
        raise ValueError("未知的岗位来源类型：" + (source.kind or "（空）"))
    config = config_from_source(source, page=page, page_size=page_size)
    url, method, headers, body = adapter.build_request(config)
    return {"url": url, "method": method, "headers": headers, "body": body, "adapter": adapter}


__all__ = ["config_from_source", "request_parts"]
