# SPDX-License-Identifier: Apache-2.0
"""国聘（iguopin）推荐岗位接口适配器。

接口形态：POST https://gp-api.iguopin.com/api/jobs/v1/recom-job，
请求体 {"search": {page, page_size, district[], experience[], education[], major[]},
"recom": {update_time, company_nature, hot_job}}，返回
{"code":200,"msg":"OK","data":{"total":N,"page","page_size","list":[...]}}。

每条 list 元素的核心字段：job_id / job_name / company_name /
contents（含【岗位职责】【任职条件】小标题的正文）/ min_wage,max_wage,wage_unit_cn /
district_list[].area_cn / education_cn / experience_cn / recruitment_type_cn。

请求头是一组固定的浏览器头（无 token，公开推荐接口），由 job_source 表保存、用户可改；
本适配器只在缺省时补一份默认头，不硬编码到业务逻辑里。
"""

from __future__ import annotations

from typing import Any

from app.services.web_fetch.field_rules import split_jd_sections

from .base import JobSourceAdapter, JobSourceError, RawJob, SourceConfig, SourcePage

#: 新建来源时的默认请求地址（用户可在界面改）。
DEFAULT_URL = "https://gp-api.iguopin.com/api/jobs/v1/recom-job"

#: 默认请求头：照搬浏览器真实请求，避免被接口按 Referer/Origin 拒绝。
DEFAULT_HEADERS: dict[str, str] = {
    "accept": "application/json, text/plain, */*",
    "accept-language": "zh-CN,zh;q=0.9",
    "content-type": "application/json",
    "device": "pc",
    "origin": "https://www.iguopin.com",
    "referer": "https://www.iguopin.com/",
    "subsite": "iguopin",
    "user-agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
    ),
}

#: 默认请求体模板（不含分页；分页字段在 build_request 时覆盖）。
DEFAULT_BODY: dict[str, Any] = {
    "search": {
        "page": 1,
        "page_size": 20,
        "district": ["000000.500000"],
        "experience": ["114Mh7Wi"],
        "education": ["116yhC4D"],
        "major": ["117CvKmE.116j7kWg"],
    },
    "recom": {"update_time": True, "company_nature": True, "hot_job": True},
}


def _salary_text(job: dict[str, Any]) -> str:
    """把 min_wage/max_wage/wage_unit_cn 拼成展示薪资；面议/缺字段时尽量如实。"""
    unit = str(job.get("wage_unit_cn") or "").strip()
    if job.get("is_negotiable"):
        return "面议"
    low = job.get("min_wage")
    high = job.get("max_wage")
    if low and high:
        return f"{low}-{high}{unit}".strip()
    if high:
        return f"{high}{unit}".strip()
    if low:
        return f"{low}{unit}".strip()
    return ""


def _location_text(job: dict[str, Any]) -> str:
    """地区取 district_list 第一项的 area_cn（如「重庆-九龙坡区」）。"""
    districts = job.get("district_list") or []
    if isinstance(districts, list) and districts:
        first = districts[0]
        if isinstance(first, dict):
            return str(first.get("area_cn") or "").strip()
    return str(job.get("district_cn") or "").strip()


def _split_contents(contents: str) -> tuple[str, str, str]:
    """把 contents 按【岗位职责】【任职条件】切成 (description, requirements, additional)。"""
    text = str(contents or "").strip()
    if not text:
        return "", "", ""
    sections = split_jd_sections(text)
    return (
        str(sections.get("description") or "").strip(),
        str(sections.get("requirements") or "").strip(),
        str(sections.get("additional_info") or "").strip(),
    )


class IguopinAdapter(JobSourceAdapter):
    kind = "iguopin"
    label = "国聘"

    def build_request(self, config: SourceConfig) -> tuple[str, str, dict[str, str], dict[str, Any]]:
        url = (config.request_url or DEFAULT_URL).strip()
        method = (config.request_method or "POST").upper()
        headers = dict(DEFAULT_HEADERS)
        # 用户保存的头优先（可覆盖/新增），空值忽略。
        for key, value in (config.headers or {}).items():
            if value is None:
                continue
            headers[str(key)] = str(value)
        # 请求体：模板 >= 默认；分页与用户筛选覆盖进 search 段。
        base = config.body_template or DEFAULT_BODY
        body = config.merged_body({})
        search = dict(base.get("search") or {})
        overrides = self._filter_overrides(config.filters)
        search.update(overrides)
        search["page"] = max(1, int(config.page))
        search["page_size"] = max(1, min(100, int(config.page_size)))
        body["search"] = search
        if "recom" not in body:
            body["recom"] = dict(DEFAULT_BODY["recom"])
        return url, method, headers, body

    @staticmethod
    def _filter_overrides(filters: dict[str, Any]) -> dict[str, Any]:
        """只挑认识的筛选键；未提供的键不覆盖模板默认值。"""
        allowed = ("district", "experience", "education", "major")
        overrides: dict[str, Any] = {}
        for key in allowed:
            value = filters.get(key)
            if value is None:
                continue
            if isinstance(value, str):
                value = [value] if value.strip() else []
            if isinstance(value, list) and value:
                overrides[key] = value
        return overrides

    def parse_response(self, payload: Any, *, page: int, page_size: int) -> SourcePage:
        if not isinstance(payload, dict):
            raise JobSourceError("接口返回的不是 JSON 对象，无法解析岗位列表")
        code = payload.get("code")
        if code not in (200, "200", None):
            msg = str(payload.get("msg") or "接口返回错误")
            raise JobSourceError(f"接口返回错误：{msg}")
        data = payload.get("data") or {}
        raw_list = data.get("list") or []
        if not isinstance(raw_list, list):
            raise JobSourceError("接口返回的岗位列表格式不对（data.list 不是数组）")
        total = int(data.get("total") or 0)
        jobs: list[RawJob] = []
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            job = self._map_job(item)
            if job is not None:
                jobs.append(job)
        fetched = page * page_size
        has_more = bool(total) and fetched < total and bool(raw_list)
        return SourcePage(jobs=tuple(jobs), total=total, has_more=has_more)

    @staticmethod
    def _map_job(item: dict[str, Any]) -> RawJob | None:
        title = str(item.get("job_name") or "").strip()
        if not title:
            return None  # 没岗位名没法成为正式岗位；跳过而不是塞空标题。
        job_id = str(item.get("job_id") or "").strip()
        description, requirements, additional = _split_contents(str(item.get("contents") or ""))
        source_url = ""
        if job_id:
            # 国聘岗位详情页拼法：/jobs/<id>（只作为「回原站看」入口，不参与抓取）。
            source_url = f"https://www.iguopin.com/jobs/{job_id}"
        return RawJob(
            title=title,
            company=str(item.get("company_name") or "").strip(),
            location=_location_text(item),
            salary=_salary_text(item),
            description=description,
            requirements=requirements,
            additional_info=additional,
            source_url=source_url,
            external_id=f"iguopin:{job_id}" if job_id else "",
            job_type=str(item.get("recruitment_type_cn") or "").strip(),
            raw=item,
        )

    def default_body_template(self) -> dict[str, Any]:
        return dict(DEFAULT_BODY)

    def default_headers(self) -> dict[str, str]:
        return dict(DEFAULT_HEADERS)


__all__ = ["DEFAULT_BODY", "DEFAULT_HEADERS", "DEFAULT_URL", "IguopinAdapter"]
