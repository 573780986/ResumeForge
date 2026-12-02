# SPDX-License-Identifier: Apache-2.0
"""岗位来源（JSON 接口采集）的 HTTP 路由。前缀 /api/job-sources。

一个来源 = 一个用户保存的"请求链接"（URL/方法/头/体/筛选）。本组路由提供：

- ``GET  /adapters``：可选适配器（前端来源下拉）；
- ``GET  /``：全部来源；``POST /``：新建；``PUT /{id}``：更新；``DELETE /{id}``：删除；
- ``POST /{id}/collect``：手动采集一次（翻 N 页，逐条去重后落备选岗位）；
- ``POST /auto-collect``：**自动采集检查**（前端在应用挂载时调一次）——挑出距上次采集
  跨天（上次采集的本地日期与今天不同）且开启自动采集的来源，逐个采一次，返回实际采了哪些。

采集是**异步**的（要 await httpx）；同步的落库工作在线程池里做（``run_sync``），
与既有链接导入路由同一取舍。
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..runtime.blocking import run_sync
from ..schemas.job_source import (
    AdapterOut,
    AutoCollectOut,
    AutoCollectSourceResult,
    JobSourceCollectIn,
    JobSourceCollectOut,
    JobSourceInput,
    JobSourceOut,
)
from ..services import job_source_collect as collector
from ..services import job_source_service as store
from ..services.job_sources.registry import all_adapters

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/job-sources", tags=["job-sources"])


def _get_or_404(db: Session, source_id: int) -> Any:
    source = store.get_source(db, source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="岗位来源不存在")
    return source


def _outcome_to_result(source_id: int, outcome: collector.CollectOutcome) -> JobSourceCollectOut:
    return JobSourceCollectOut(
        source_id=source_id,
        total=outcome.total,
        staged=outcome.staged,
        duplicate=outcome.duplicate,
        skipped=outcome.skipped,
        pages=outcome.pages,
        failed=outcome.failed,
        error=outcome.error,
    )


@router.get("/adapters", response_model=list[AdapterOut])
def list_adapters_route() -> list[AdapterOut]:
    """可选适配器（来源下拉用）。"""
    return [AdapterOut(kind=a.kind, label=a.label) for a in all_adapters()]


@router.get("", response_model=list[JobSourceOut])
@router.get("/", response_model=list[JobSourceOut])
def list_sources_route(db: Session = Depends(get_db)) -> list[JobSourceOut]:
    return [JobSourceOut.from_model(s) for s in store.list_sources(db)]


@router.post("", response_model=JobSourceOut)
@router.post("/", response_model=JobSourceOut)
def create_source_route(payload: JobSourceInput, db: Session = Depends(get_db)) -> JobSourceOut:
    source = store.create_source(db, payload)
    return JobSourceOut.from_model(source)


@router.put("/{source_id}", response_model=JobSourceOut)
def update_source_route(
    source_id: int, payload: JobSourceInput, db: Session = Depends(get_db)
) -> JobSourceOut:
    source = _get_or_404(db, source_id)
    source = store.update_source(db, source, payload)
    return JobSourceOut.from_model(source)


@router.delete("/{source_id}")
def delete_source_route(source_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    source = _get_or_404(db, source_id)
    store.delete_source(db, source)
    return {"deleted": True, "id": source_id}


@router.post("/{source_id}/collect", response_model=JobSourceCollectOut)
async def collect_source_route(
    source_id: int, payload: JobSourceCollectIn, db: Session = Depends(get_db)
) -> JobSourceCollectOut:
    """手动采集一次。业务异常在 service 里已转成 outcome.failed + error 文案。"""
    _get_or_404(db, source_id)  # 不存在直接 404
    outcome = await run_sync(
        lambda: _collect_sync_for_source(source_id, payload.pages, payload.page_size)
    )
    return _outcome_to_result(source_id, outcome)


def _collect_sync_for_source(source_id: int, pages: int, page_size: int) -> collector.CollectOutcome:
    """在 worker 线程里开 Session、取来源、跑一次采集（避免事件循环上碰同步 ORM）。"""
    from ..database import SessionLocal

    session = SessionLocal()
    try:
        source = store.get_source(session, source_id)
        if source is None:
            raise HTTPException(status_code=404, detail="岗位来源不存在")
        return _run_async_collect(session, source, pages=pages, page_size=page_size)
    finally:
        session.close()


def _run_async_collect(
    session: Session, source: Any, *, pages: int, page_size: int
) -> collector.CollectOutcome:
    """在同步 worker 里跑协程：``asyncio.run`` 独立事件循环（worker 线程没有运行中的 loop）。"""
    import asyncio

    return asyncio.run(collector.collect(session, source, pages=pages, page_size=page_size))


@router.post("/auto-collect", response_model=AutoCollectOut)
async def auto_collect_route(db: Session = Depends(get_db)) -> AutoCollectOut:
    """自动采集检查：挑出"跨天（上次采集的本地日期与今天不同）且开启自动采集"的来源逐个采一次。

    前端在应用挂载时调一次即可（桌面应用无常驻调度器）。判定在服务端做，前端不必记时间。
    """
    due_ids = await run_sync(lambda: [s.id for s in store.pick_due_auto_sources(db)])
    results: list[AutoCollectSourceResult] = []
    for source_id in due_ids:
        outcome = await run_sync(
            lambda sid=source_id: _collect_sync_for_source(sid, 1, 20)
        )
        results.append(
            AutoCollectSourceResult(
                source_id=source_id,
                staged=outcome.staged,
                duplicate=outcome.duplicate,
                failed=outcome.failed,
                error=outcome.error,
            )
        )
    return AutoCollectOut(collected=results)


__all__ = ["router"]
