# SPDX-License-Identifier: Apache-2.0
"""岗位来源（job_source）的 CRUD 与调用入口。

这里是"用户保存的请求链接"这一行的读写口，以及：

- ``acquire_running``：用 ``job_source.last_result.running_since`` 做"同一来源不并发采集"的
  轻量租约（桌面单用户，不引入分布式锁；进程崩溃后超过 ``_LEASE_TTL`` 自动作废）；
- ``pick_due_auto_sources``：算出"打开应用时该自动采一次"的来源（**跨天**即采——上次采集
  的本地日期与今天不同就采一次；失败则限制在 ``AUTO_RETRY_AFTER_HOURS`` 内不重复撞墙）；
- ``summarize_result``：把一次采集的计数压成 ``last_result``（前端直接展示，不重算）。

真正的采集编排（翻页、打接口、落备选岗位）在 ``job_source_collect``，与这里分开是为了
行数与职责：本模块只碰"这一行"，不碰网络与候选暂存。
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from ..models.job_source import JobSource
from ..models.profile import utcnow
from ..schemas.job_source import JobSourceInput

#: 自动采集口径：按**本地日历天**判定——上次在某个日期成功后，换了一天再打开应用就采一次
#: （不再用"距上次满 24 小时"，避免早上采过、晚上再开却因差几小时又撞满一天）。当天已成功
#: 采过则这一天内不再自动采。

#: 自动采集失败后的最短重试间隔：失败也写 last_run_at，避免每次开应用都反复撞同一个墙。
AUTO_RETRY_AFTER_HOURS = 6

#: 采集租约时长：超过这么久还没结束（进程崩溃后没来得及清 running_since），租约自动作废。
_LEASE_TTL = timedelta(hours=2)


def list_sources(db: Session) -> list[JobSource]:
    """全部来源，按创建时间升序（种入的国聘排第一）。"""
    return db.query(JobSource).order_by(JobSource.created_at.asc(), JobSource.id.asc()).all()


def get_source(db: Session, source_id: int) -> JobSource | None:
    return db.get(JobSource, source_id)


def create_source(db: Session, payload: JobSourceInput) -> JobSource:
    """新建来源。允许与内置同 kind（换一套筛选/请求头），kind 不唯一。"""
    source = JobSource(
        name=payload.name.strip() or "未命名来源",
        kind=payload.kind.strip(),
        request_url=payload.request_url.strip(),
        request_method=(payload.request_method or "POST").strip().upper() or "POST",
        headers_json=dict(payload.headers or {}),
        body_json=dict(payload.body or {}),
        filters_json=dict(payload.filters or {}),
        auto_enabled=bool(payload.auto_enabled),
    )
    db.add(source)
    db.commit()
    db.refresh(source)
    return source


def update_source(db: Session, source: JobSource, payload: JobSourceInput) -> JobSource:
    """整体更新可编辑字段（不改 last_run_at / last_result，那是采集状态）。"""
    source.name = payload.name.strip() or source.name
    source.kind = payload.kind.strip() or source.kind
    source.request_url = payload.request_url.strip()
    source.request_method = (payload.request_method or "POST").strip().upper() or "POST"
    source.headers_json = dict(payload.headers or {})
    source.body_json = dict(payload.body or {})
    source.filters_json = dict(payload.filters or {})
    source.auto_enabled = bool(payload.auto_enabled)
    source.updated_at = utcnow()
    db.commit()
    db.refresh(source)
    return source


def delete_source(db: Session, source: JobSource) -> None:
    """删除来源。**只删这一行配置，不删已采进备选岗位的候选**（那些是用户资产）。"""
    db.delete(source)
    db.commit()


def _result_dict(source: JobSource) -> dict[str, Any]:
    return dict(source.last_result or {})


def acquire_running(source: JobSource, *, now: datetime | None = None) -> bool:
    """尝试取得"正在采集"租约；已在采（且租约未过期）则返回 False。

    **不加锁、不落状态表的轻量方案**：把 ``running_since`` 写进 ``last_result``，由调用方
    在结束时清掉。桌面单用户场景不会真并发，这一层只为挡住"用户手快点了两次采集"和
    "自动采集与手动采集撞车"。进程崩溃留下的僵尸租约靠 ``_LEASE_TTL`` 兜底。
    """
    current = now or utcnow()
    result = _result_dict(source)
    running_since_raw = result.get("running_since")
    if running_since_raw:
        try:
            running_since = datetime.fromisoformat(str(running_since_raw))
        except ValueError:
            running_since = None
        if running_since is not None and current - running_since < _LEASE_TTL:
            return False
    result["running_since"] = current.isoformat()
    source.last_result = result
    return True


def release_running(source: JobSource) -> None:
    """清掉"正在采集"租约（不清计数）。"""
    result = _result_dict(source)
    result.pop("running_since", None)
    source.last_result = result


def summarize_result(
    *,
    fetched: int,
    staged: int,
    duplicate: int,
    skipped: int,
    pages: int,
    failed: bool,
    error: str = "",
) -> dict[str, Any]:
    """一次采集的计数压成 ``last_result``（保留 running_since 之外的字段由调用方合并）。"""
    return {
        "total": fetched,
        "staged": staged,
        "duplicate": duplicate,
        "skipped": skipped,
        "pages": pages,
        "failed": failed,
        "error": error,
        "at": utcnow().isoformat(),
    }


def _local_date(moment: datetime) -> date:
    """把时间戳归到**本地日历天**。

    ``last_run_at`` 存的是无时区 UTC（见 ``profile.utcnow``），直接按 UTC 取日期会让东八区
    用户在 00:00–08:00 之间被算成"昨天"、晚上又可能算成同一天。这里统一换算成本地时区再
    取日期，判定口径才是用户眼中的"今天有没有采过"。
    """
    aware = moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment
    return aware.astimezone().date()


def pick_due_auto_sources(
    db: Session, *, now: datetime | None = None
) -> list[JobSource]:
    """挑出"打开应用时该自动采一次"的来源（**按本地日历天**判定）。

    - 只挑 ``auto_enabled`` 的；
    - 从没采过（``last_run_at`` 为空）→ 该采；
    - 上次**成功**采集的本地日期与今天不同（换了一天）→ 该采；同一自然日内已成功采过
      就不再自动采（早采晚开不会重复）；
    - 上次**失败**：仍按 ``AUTO_RETRY_AFTER_HOURS`` 的小时数限制，避免反复撞墙。
    """
    current = now or utcnow()
    today = _local_date(current)
    due: list[JobSource] = []
    for source in db.query(JobSource).filter(JobSource.auto_enabled.is_(True)).all():
        if not source.auto_enabled:
            continue
        if source.last_run_at is None:
            due.append(source)
            continue
        failed = bool(_result_dict(source).get("failed"))
        if failed:
            if current - source.last_run_at >= timedelta(hours=AUTO_RETRY_AFTER_HOURS):
                due.append(source)
        elif _local_date(source.last_run_at) != today:
            due.append(source)
    return due


__all__ = [
    "AUTO_RETRY_AFTER_HOURS",
    "acquire_running",
    "create_source",
    "delete_source",
    "get_source",
    "list_sources",
    "pick_due_auto_sources",
    "release_running",
    "summarize_result",
    "update_source",
]
