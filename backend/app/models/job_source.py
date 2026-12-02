# SPDX-License-Identifier: Apache-2.0
"""岗位来源注册表（JSON 接口采集器）：一个用户保存的「请求链接」= 一行。

为什么要存成表而不是设置文件里的一个数组：每条来源要存"上次采集 / 上次自动采集是什么时候"
（会被频繁覆盖写的状态），放进设置文件会让整份设置每次采集都被重写；而且来源要能多、
能启停、能存请求头/请求体。故单表。

结构取舍：

1. **kind 决定用哪个适配器**（registry.get_adapter）。内置"国聘"一行由迁移种入；用户
   也可再建一条同名 kind 的来源（换不同的筛选/请求头），kind 不唯一。
2. **请求信息原样存**：request_url / method / headers_json / body_json 都是用户可编辑的
   "保存的请求"，业务层不硬编码站点。
3. **auto_enabled 默认 False**：新增来源不自动联网采集，用户显式勾选才每天自动采一次。
4. **external_id 去重**靠 candidate_job.external_id，不在这张表。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base
from .profile import utcnow


class JobSource(Base):
    """一条保存的岗位来源（请求链接 + 筛选条件 + 自动采集开关）。"""

    __tablename__ = "job_source"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    #: 界面显示名（用户可改），如「国聘-重庆校招」。
    name: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    #: 适配器标识（registry 里的 kind），如 "iguopin"。
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="iguopin", index=True)
    #: 请求地址（用户可改；空则回落适配器默认）。
    request_url: Mapped[str] = mapped_column(String(2048), nullable=False, default="")
    #: 请求方法（POST/GET）。
    request_method: Mapped[str] = mapped_column(String(8), nullable=False, default="POST")
    #: 请求头（用户保存的「请求链接」的一部分）。
    headers_json: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    #: 请求体模板（不含分页；分页字段采集时覆盖）。
    body_json: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    #: 默认筛选条件（地区/经验/学历/专业），界面记住上次选择。
    filters_json: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    #: 是否启用「打开应用时每天自动采集一次」。默认 False。
    auto_enabled: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    #: 上次手动/自动采集时间（自动采集的"每天一次"判据）。NULL = 从没采过。
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    #: 上次采集结果摘要（前端直接展示，不重算）。NULL = 还没有结果。
    last_result: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


__all__ = ["JobSource"]
