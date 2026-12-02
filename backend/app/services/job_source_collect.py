# SPDX-License-Identifier: Apache-2.0
"""岗位来源的采集编排：打接口 → 解析 → 逐条去重 → 落备选岗位 → 记状态。

与 ``services/apply/collector``（浏览器 CDP 采集站点）刻意分开：那条链路是"打开网页读 DOM"，
这条是"直接打 JSON 接口"。两者共用同一个下游——**都落进备选岗位暂存区**，去重也与
既有链路同一份实现（``find_by_job_identity`` + ``find_staged_candidate``），之后由用户在
投递台勾选再导入岗位广场。

三条纪律（与浏览器采集一致）：

1. **采集不直接写岗位广场**：采到的东西先落备选暂存区，用户勾选后才导入。
2. **去重与导入同一份实现**：岗位广场按公司+标题+链接判，暂存区按 external_id 精确判，
   两条都查；少查一边的症状是"采集说没采过、导入说重复"或"删掉的候选又被采回来"。
3. **external_id 是接口给的稳定键**：翻页 / 换筛选组合时同一条会重复出现，靠它挡。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from ..models.job_source import JobSource
from ..models.profile import utcnow
from . import job_source_service as store
from .candidate_jobs import stage_candidate_job
from .job.job_service import find_by_job_identity
from .job_sources.base import JobSourceError, RawJob
from .job_sources.config import request_parts
from .net_client import build_async_client

logger = logging.getLogger(__name__)

#: 采集时的网络超时（秒）：接口通常毫秒级返回，30 秒已远超正常值。
REQUEST_TIMEOUT = 30.0


@dataclass
class CollectOutcome:
    """一次采集的计数结果，供 service 与 API 共用。"""

    total: int = 0
    staged: int = 0
    duplicate: int = 0
    skipped: int = 0
    pages: int = 0
    failed: bool = False
    error: str = ""


def _identity_candidate_external(db: Session, external_id: str) -> Any:
    """暂存区里是否已有同 external_id 的候选（**含已删除的**，按需求 m00043 第 1 点）。

    传 ``skip_deleted=False``：用户删掉的候选仍算"采过"，不再反复采回来。
    """
    if not external_id:
        return None
    from ..models.material import CandidateJob

    return find_by_job_identity(
        db,
        CandidateJob,
        title="",
        company="",
        source_url="",
        skip_deleted=False,
        external_id=external_id,
    )


def _already_known(db: Session, job: RawJob) -> bool:
    """这条岗位是否已经在岗位广场 / 暂存区（含已删候选）里。"""
    if _identity_candidate_external(db, job.external_id) is not None:
        return True
    from ..models.job import Job

    existing_job = find_by_job_identity(
        db,
        Job,
        title=job.title,
        company=job.company,
        source_url=job.source_url,
    )
    if existing_job is not None:
        return True
    from .candidate_jobs import find_staged_candidate

    return (
        find_staged_candidate(
            db, title=job.title, company=job.company, source_url=job.source_url
        )
        is not None
    )


async def fetch_page(
    source: JobSource, *, page: int, page_size: int, client: Any = None
) -> Any:
    """打一页接口并解析成 ``SourcePage``。网络失败 / 解析失败统一抛 ``JobSourceError``。"""
    parts = request_parts(source, page=page, page_size=page_size)
    adapter = parts["adapter"]
    url = parts["url"]
    method = parts["method"]
    headers = parts["headers"]
    body = parts["body"]
    owns_client = client is None
    if own := owns_client:
        client = build_async_client(url=url, timeout=REQUEST_TIMEOUT, follow_redirects=True)
    try:
        if method == "GET":
            response = await client.get(url, headers=headers)
        else:
            response = await client.post(url, headers=headers, json=body)
    except Exception as exc:  # noqa: BLE001 - 网络层异常统一转成可展示文案
        raise JobSourceError(f"请求岗位接口失败：{type(exc).__name__}", category="network") from exc
    finally:
        pass
    try:
        if response.status_code >= 400:
            raise JobSourceError(
                f"岗位接口返回 HTTP {response.status_code}", category="http_status"
            )
        payload = response.json()
    except JobSourceError:
        raise
    except Exception as exc:  # noqa: BLE001 - 非 JSON 返回
        raise JobSourceError("岗位接口返回的不是 JSON", category="bad_json") from exc
    finally:
        if own:
            await client.aclose()
    return adapter.parse_response(payload, page=page, page_size=page_size)


async def collect(
    db: Session,
    source: JobSource,
    *,
    pages: int = 1,
    page_size: int = 20,
    client: Any = None,
) -> CollectOutcome:
    """采集一个来源：翻 ``pages`` 页，逐条去重后落备选岗位，最后刷新 last_run_at / last_result。

    落库纪律与浏览器采集相同：**候选暂存不逐条 commit**，全部处理完最后一次提交；中途停止/
    失败时只更新来源状态，不让"采到一半"的数据进库。
    """
    outcome = CollectOutcome(pages=0)
    if not store.acquire_running(source):
        outcome.failed = True
        outcome.error = "该来源正在采集中，请稍后"
        return outcome
    try:
        for page in range(1, pages + 1):
            try:
                page_result = await fetch_page(
                    source, page=page, page_size=page_size, client=client
                )
            except JobSourceError as exc:
                outcome.failed = True
                outcome.error = exc.detail
                break
            outcome.pages += 1
            for raw_job in page_result.jobs:
                outcome.total += 1
                _stage_one(db, source, raw_job, outcome)
            if not page_result.has_more:
                break
        db.commit()
    except Exception as exc:  # noqa: BLE001 - 落库异常也要落到状态里，别静默
        logger.exception("采集岗位来源失败 source_id=%s", source.id)
        db.rollback()
        outcome.failed = True
        outcome.error = outcome.error or f"保存采集结果失败：{type(exc).__name__}"
    finally:
        _finalize_state(db, source, outcome)
    return outcome


def _stage_one(db: Session, source: JobSource, raw_job: RawJob, outcome: CollectOutcome) -> None:
    """落一条：已存在则计 duplicate，否则 stage 并计 staged。"""
    if not raw_job.title.strip():
        outcome.skipped += 1
        return
    if _already_known(db, raw_job):
        outcome.duplicate += 1
        return
    stage_candidate_job(
        db,
        title=raw_job.title,
        company=raw_job.company,
        location=raw_job.location,
        salary=raw_job.salary,
        posted_at=raw_job.posted_at,
        deadline=raw_job.deadline,
        source_url=raw_job.source_url,
        description=raw_job.description,
        requirements=raw_job.requirements,
        additional_info=raw_job.additional_info,
        source=source.name or "接口采集",
        job_type=raw_job.job_type,
        external_id=raw_job.external_id,
    )
    outcome.staged += 1


def _finalize_state(db: Session, source: JobSource, outcome: CollectOutcome) -> None:
    """写 last_run_at / last_result（清掉 running 租约）。失败时也写，避免反复撞墙。"""
    store.release_running(source)
    merged = dict(source.last_result or {})
    merged.update(
        store.summarize_result(
            fetched=outcome.total,
            staged=outcome.staged,
            duplicate=outcome.duplicate,
            skipped=outcome.skipped,
            pages=outcome.pages,
            failed=outcome.failed,
            error=outcome.error,
        )
    )
    merged.pop("running_since", None)
    source.last_result = merged
    source.last_run_at = utcnow()
    source.updated_at = utcnow()
    db.commit()


__all__ = ["CollectOutcome", "collect", "fetch_page"]
