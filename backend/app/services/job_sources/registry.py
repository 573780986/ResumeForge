# SPDX-License-Identifier: Apache-2.0
"""岗位来源注册表：kind -> 适配器实例。

加一个来源只需在这里注册一行，业务层（collect service / API）按 kind 取适配器，不 import
具体适配器模块，新增来源不动调用方。
"""

from __future__ import annotations

from .base import JobSourceAdapter
from .iguopin import IguopinAdapter

_ADAPTERS: dict[str, JobSourceAdapter] = {
    IguopinAdapter.kind: IguopinAdapter(),
}


def get_adapter(kind: str) -> JobSourceAdapter | None:
    """按 kind 取适配器；未知 kind 返回 None（调用方转成 422）。"""
    return _ADAPTERS.get((kind or "").strip())


def all_adapters() -> tuple[JobSourceAdapter, ...]:
    """全部已注册适配器（前端来源下拉用）。"""
    return tuple(_ADAPTERS.values())


__all__ = ["all_adapters", "get_adapter"]
