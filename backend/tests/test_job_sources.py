# SPDX-License-Identifier: Apache-2.0
"""岗位来源适配器与采集编排：接口调用、解析、去重、落暂存区。

网络层全部注入假客户端（不依赖外网）；真实 httpx 只在 ``TestClient`` 端到端那几条走，
也用 ``monkeypatch`` 换成假实现，保证 CI 无网可跑。
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from app.models.material import CandidateJob
from app.schemas.job_source import JobSourceInput
from app.services import job_source_collect as collector
from app.services import job_source_service as store
from app.services.job_sources.base import SourceConfig
from app.services.job_sources.iguopin import IguopinAdapter


def _payload(jobs: list[dict[str, Any]], total: int | None = None) -> dict[str, Any]:
    return {
        "code": 200,
        "msg": "OK",
        "data": {"total": total if total is not None else len(jobs), "page": 1, "list": jobs},
    }


def _job(job_id: str, name: str, company: str = "某公司") -> dict[str, Any]:
    return {
        "job_id": job_id,
        "job_name": name,
        "company_name": company,
        "contents": "【岗位职责】\n写代码\n【任职条件】\n三年经验",
        "min_wage": "10",
        "max_wage": "20",
        "wage_unit_cn": "K",
        "district_list": [{"area_cn": "重庆-九龙坡区"}],
        "recruitment_type_cn": "校招",
        "start_time": "2026-09-16 00:00:00",
        "end_time": "2027-03-07 23:59:59",
        "education_cn": "本科",
        "experience_cn": "应届生",
        "major_cn": ["计算机类", "机械类"],
        "amount": 5,
        "nature_cn": "校招",
        "company_info": {"nature_cn": "国企", "industry_cn": "其他制造业", "scale_cn": "5000-10000人"},
    }


class _FakeResponse:
    def __init__(self, payload: dict[str, Any], status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code

    def json(self) -> dict[str, Any]:
        return self._payload


class _FakeClient:
    """按调用次数依次返回预置 payload；记录请求参数供断言。"""

    def __init__(self, payloads: list[dict[str, Any]]) -> None:
        self._payloads = payloads
        self.calls: list[dict[str, Any]] = []

    async def post(self, url, headers=None, json=None):  # noqa: A002 - 与 httpx 签名一致
        self.calls.append({"url": url, "headers": headers, "json": json})
        payload = self._payloads[min(len(self.calls) - 1, len(self._payloads) - 1)]
        return _FakeResponse(payload)

    async def get(self, url, headers=None):  # noqa: A002
        self.calls.append({"url": url, "headers": headers})
        payload = self._payloads[min(len(self.calls) - 1, len(self._payloads) - 1)]
        return _FakeResponse(payload)

    async def aclose(self) -> None:
        return None


def test_iguopin_parses_and_split_jd_sections():
    adapter = IguopinAdapter()
    page = adapter.parse_response(_payload([_job("1", "后端")]), page=1, page_size=20)
    assert page.total == 1
    job = page.jobs[0]
    assert job.title == "后端"
    assert job.external_id == "iguopin:1"
    assert job.source_url == "https://www.iguopin.com/jobs/1"
    assert "写代码" in job.description
    assert "三年经验" in job.requirements
    assert job.salary == "10-20K"
    assert job.location == "重庆-九龙坡区"
    # 发布时间/截止时间只到日；其他元信息拼进 additional_info。
    assert job.posted_at == "2026-09-16"
    assert job.deadline == "2027-03-07"
    assert "学历：本科" in job.additional_info
    assert "专业：计算机类、机械类" in job.additional_info
    assert "招聘人数：5 人" in job.additional_info
    assert "公司：国企 / 其他制造业 / 5000-10000人" in job.additional_info


def test_iguopin_error_code_raises():
    from app.services.job_sources.base import JobSourceError

    adapter = IguopinAdapter()
    with pytest.raises(JobSourceError):
        adapter.parse_response({"code": 500, "msg": "炸了"}, page=1, page_size=20)


def test_build_request_applies_filters_and_paging():
    adapter = IguopinAdapter()
    config = SourceConfig(
        request_url="",
        filters={"district": ["111"], "education": "abc"},
        page=3,
        page_size=50,
    )
    url, method, headers, body = adapter.build_request(config)
    assert url.startswith("https://gp-api.iguopin.com")
    assert method == "POST"
    assert body["search"]["page"] == 3
    assert body["search"]["page_size"] == 50
    assert body["search"]["district"] == ["111"]
    assert body["search"]["education"] == ["abc"]


def _make_source(db_session, **overrides):
    payload = JobSourceInput(
        name=overrides.get("name", "国聘测试"),
        kind=overrides.get("kind", "iguopin"),
        request_url=overrides.get("request_url", ""),
        auto_enabled=overrides.get("auto_enabled", False),
    )
    return store.create_source(db_session, payload)


def test_collect_stages_jobs_then_dedupes(db_session):
    source = _make_source(db_session)
    client = _FakeClient([_payload([_job("1", "后端"), _job("2", "前端")])])
    outcome = asyncio.run(collector.collect(db_session, source, pages=1, client=client))
    assert outcome.failed is False, outcome.error
    assert outcome.staged == 2
    assert db_session.query(CandidateJob).count() == 2
    staged = db_session.query(CandidateJob).filter_by(external_id="iguopin:1").one()
    assert staged.posted_at == "2026-09-16"
    assert staged.deadline == "2027-03-07"
    db_session.refresh(source)
    assert source.last_run_at is not None
    assert source.last_result["staged"] == 2


def test_collect_dedupes_by_external_id_across_runs(db_session):
    source = _make_source(db_session)
    client = _FakeClient([_payload([_job("1", "后端")])])
    asyncio.run(collector.collect(db_session, source, pages=1, client=client))
    outcome = asyncio.run(collector.collect(db_session, source, pages=1, client=client))
    assert outcome.staged == 0
    assert outcome.duplicate == 1
    assert db_session.query(CandidateJob).count() == 1


def test_deleted_candidate_is_not_recollected(db_session):
    """删掉的候选不应被重新采回（external_id 去重含已删除）。"""
    source = _make_source(db_session)
    client = _FakeClient([_payload([_job("1", "后端")])])
    asyncio.run(collector.collect(db_session, source, pages=1, client=client))
    candidate = db_session.query(CandidateJob).first()
    from app.services.candidate_jobs import delete_candidate_job

    delete_candidate_job(db_session, candidate.id)
    db_session.commit()
    outcome = asyncio.run(collector.collect(db_session, source, pages=1, client=client))
    assert outcome.staged == 0
    assert outcome.duplicate == 1


def test_collect_marks_failure_on_network_error(db_session):
    source = _make_source(db_session)

    class _Boom(_FakeClient):
        async def post(self, url, headers=None, json=None):  # noqa: A002
            raise RuntimeError("boom")

    outcome = asyncio.run(collector.collect(db_session, source, pages=1, client=_Boom([])))
    assert outcome.failed is True
    assert "请求岗位接口失败" in outcome.error
    db_session.refresh(source)
    assert source.last_result["failed"] is True


def test_acquire_running_is_exclusive(db_session):
    source = _make_source(db_session)
    assert store.acquire_running(source) is True
    assert store.acquire_running(source) is False
    store.release_running(source)
    assert store.acquire_running(source) is True


def test_pick_due_auto_sources_collects_once_per_local_day(db_session):
    """按本地日历天判定：同一天内已成功采过不再采，换一天就采。"""
    from datetime import UTC, datetime, timedelta

    from app.models.profile import utcnow

    source = _make_source(db_session, auto_enabled=True)
    # 从没采过 → 该采。
    assert source in store.pick_due_auto_sources(db_session)

    # 今天早些时候采过（同一本地日）→ 不再采。用"现在 - 1 分钟"落在同一自然日。
    source.last_run_at = utcnow() - timedelta(minutes=1)
    db_session.commit()
    assert source not in store.pick_due_auto_sources(db_session)

    # 昨天采过（明显的上一个本地日）→ 该采。用本地时区的"昨天中午"，避免跨日边界抖动。
    now_local = datetime.now(UTC).astimezone()
    yesterday_noon_local = (now_local - timedelta(days=1)).replace(
        hour=12, minute=0, second=0, microsecond=0
    )
    source.last_run_at = yesterday_noon_local.astimezone(UTC).replace(tzinfo=None)
    db_session.commit()
    assert source in store.pick_due_auto_sources(db_session)


def test_pick_due_auto_skips_disabled(db_session):
    source = _make_source(db_session, auto_enabled=False)
    assert source not in store.pick_due_auto_sources(db_session)


# ===== 接口层（TestClient）=====


def test_api_lists_and_creates_sources(client):
    """列表 + 新建。

    注意：测试库由 ``Base.metadata.create_all`` 建表（conftest），**不跑迁移链**，
    所以迁移 0038 种入的内置国聘行不会出现在这里——种入本身由
    ``tests/test_migration_0038_job_source.py`` 单独覆盖。这里只验"新建后能在列表里查到"。
    """
    listing = client.get("/api/job-sources")
    assert listing.status_code == 200, listing.text
    assert isinstance(listing.json(), list)

    created = client.post(
        "/api/job-sources",
        json={"name": "我的来源", "kind": "iguopin", "auto_enabled": True},
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["name"] == "我的来源"
    assert body["auto_enabled"] is True
    assert body["id"] >= 1

    # 新建的来源确实出现在列表里。
    after = client.get("/api/job-sources")
    assert any(item["id"] == body["id"] for item in after.json())


def test_api_update_and_delete_source(client):
    created = client.post("/api/job-sources", json={"name": "待改", "kind": "iguopin"})
    source_id = created.json()["id"]
    updated = client.put(
        f"/api/job-sources/{source_id}",
        json={"name": "改好了", "kind": "iguopin", "request_url": "https://example.com/x"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "改好了"
    deleted = client.delete(f"/api/job-sources/{source_id}")
    assert deleted.status_code == 200
    assert client.put(
        f"/api/job-sources/{source_id}", json={"name": "x", "kind": "iguopin"}
    ).status_code == 404


def test_api_adapters_endpoint(client):
    response = client.get("/api/job-sources/adapters")
    assert response.status_code == 200
    kinds = {item["kind"] for item in response.json()}
    assert "iguopin" in kinds


def test_api_collect_endpoint_uses_fake_http(client, monkeypatch):
    """端到端走一遍采集路由；把网络层换成假实现（不联网）。"""
    created = client.post("/api/job-sources", json={"name": "接口采集", "kind": "iguopin"})
    source_id = created.json()["id"]

    async def _fake_fetch_page(source, *, page, page_size, client=None):  # noqa: ARG001
        from app.services.job_sources.base import RawJob, SourcePage

        return SourcePage(
            jobs=tuple(
                RawJob(
                    title=f"岗位{p}",
                    company="某公司",
                    source_url=f"https://www.iguopin.com/jobs/{p}",
                    external_id=f"iguopin:{p}",
                )
                for p in (page * 10 + i for i in range(2))
            ),
            total=2,
            has_more=False,
        )

    monkeypatch.setattr(collector, "fetch_page", _fake_fetch_page)
    response = client.post(
        f"/api/job-sources/{source_id}/collect", json={"pages": 1, "page_size": 20}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["staged"] == 2
    assert body["failed"] is False


def test_api_collect_unknown_source_404(client):
    response = client.post("/api/job-sources/999999/collect", json={"pages": 1})
    assert response.status_code == 404


def test_api_auto_collect_endpoint(client, monkeypatch):
    created = client.post(
        "/api/job-sources", json={"name": "自动来源", "kind": "iguopin", "auto_enabled": True}
    )
    source_id = created.json()["id"]
    called: list[int] = []

    async def _fake_fetch_page(source, *, page, page_size, client=None):  # noqa: ARG001
        called.append(getattr(source, "id", 0))
        from app.services.job_sources.base import RawJob, SourcePage

        return SourcePage(
            jobs=(RawJob(title="自动岗", company="C", external_id="iguopin:auto"),),
            total=1,
            has_more=False,
        )

    monkeypatch.setattr(collector, "fetch_page", _fake_fetch_page)
    response = client.post("/api/job-sources/auto-collect")
    assert response.status_code == 200, response.text
    body = response.json()
    assert isinstance(body["collected"], list)
    # 新建的自动来源距上次采集为空 → 应被采一次。
    assert any(item["source_id"] == source_id for item in body["collected"])

