# SPDX-License-Identifier: Apache-2.0
"""跨工具域共享的 helper 与常量。"""

from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy.orm import Session

from ...models.job import Job
from ...schemas.profile import ProfileOut
from ..profile.ai_profile import load_ai_profile
from ..profile.profile_service import (
    legacy_profile_has_entries,
    project_legacy_profile,
)

logger = logging.getLogger(__name__)

MAX_JOB_RESULT_CHARS = 6_000
MAX_PROFILE_RESULT_CHARS = 8_000
DEFAULT_LIST_LIMIT = 20
MAX_LIST_LIMIT = 50

MAX_ASSISTANT_SKILL_FILE_CHARS = 20_000
MAX_ASSISTANT_SKILL_TOTAL_CHARS = 60_000
MAX_ASSISTANT_SKILL_FILES = 30

PROFILE_EDITABLE_FIELDS = (
    "name",
    "gender",
    "birth_year",
    "phone",
    "email",
    "city",
    "target_city",
    "job_intent",
    "personal_website",
    "github",
    "summary",
)


def _trim(value: str, limit: int) -> str:
    return value if len(value) <= limit else f"{value[:limit].rstrip()}…"


def int_argument(arguments: dict[str, Any], key: str, error: str) -> int:
    """把工具参数里的整数 id 收成 `int`，缺失或不是数字时抛 `error`（中文提示）。

    工具参数是模型生成的 JSON：同一个 id 既可能给成 `"12"` 也可能给成 `12`，缺失时是
    `None`。三者要落到同一个出口——"先用 list_xxx 查"这句提示对模型来说是唯一有用的
    下一步。写成一处实现，免得二十个工具各抄一份 `try: int(...) except ...`。
    """
    value = arguments.get(key)
    if value is None:
        raise ValueError(error)
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(error) from None


# 读简历时留给正文的预算（从总预算里扣掉元信息与版式那部分）。
_RESUME_CONTENT_BUDGET = MAX_JOB_RESULT_CHARS - 1_500
# 正文过长时按这个顺序**整段**省略（越靠前越先丢）：荣誉 → 校园经历 → 技能 → 项目 → 教育。
# 经历放最后：它通常最能回答"这个人做过什么"。
_RESUME_CONTENT_DROP_ORDER = ("awards", "campus_experience", "skills", "projects", "education")


def _resume_content_for_model(content: dict, budget: int) -> tuple[dict, list[str]]:
    """把简历正文压进预算：超出时**整段**省略次要段落，并返回省略了哪些。

    刻意不是"从中间截断字符串"：那会让模型收到一段缺了结尾的 JSON，进而以为简历就这么多
    内容，回答时漏掉后面的经历——而用户完全看不出来。整段省略 + 明说省略了哪几段，
    模型至少知道自己没看全，可以再单独去查。
    """
    trimmed = dict(content)
    dropped: list[str] = []
    for key in _RESUME_CONTENT_DROP_ORDER:
        if len(json.dumps(trimmed, ensure_ascii=False)) <= budget:
            break
        if key in trimmed:
            trimmed.pop(key)
            dropped.append(key)
    return trimmed, dropped


#: 岗位摘要里不该进模型上下文的列：派生/内部事务字段，与"岗位本身是什么"无关。
#: **这里是"排除项"而不是"白名单"**——`_job_brief` 从 ``JobOut`` 反射全部字段，
#: 岗位表以后加列（如 ``deadline`` / ``origin_source``）会自动出现在模型可见摘要里，
#: 不再需要每次加字段回来改这份清单（这正是 2026-12 之前 AI 读不到 ``deadline`` 的根因）。
_JOB_BRIEF_EXCLUDED_FIELDS = frozenset(
    {
        "deleted_at",  # 软删时间戳：已被 ``trash.live_only`` 挡在查询外，不给模型意义
        "ghost_ignored",  # 用户对本机僵尸提示的忽略标记，与岗位内容无关
        "analysis_cache",  # AI 解读缓存的内部结构，模型看不到也不需要
        "note_images",  # base64 图片列表，体积大且对判断无益（笔记正文 note 仍保留）
        # 派生字段：能不能自动投递取决于站点注册表，逐行求值会为列表摘要白跑注册表，
        # 且它不是"岗位是什么"的信息，模型判断岗位内容时用不上。
        "apply_supported",
    }
)

#: 仅在**岗位列表**（``compact=True``）里额外隐藏的大段正文：列表只需定位是哪一条，
#: 一次 20 条把每条的 JD 正文都塞进去会瞬间撑爆上下文；要看正文用 ``get_job`` 单查。
_JOB_BRIEF_COMPACT_EXCLUDED_FIELDS = frozenset(
    {"description", "requirements", "additional_info", "note"}
)


def _job_brief(job: Job, *, compact: bool = False) -> dict:
    """岗位的模型可见摘要：**从 ``JobOut`` 反射全部字段**，而不是手写白名单。

    为什么改成反射：以前这里是手挑的几个键，岗位表一加列（``deadline``、``job_type``、
    ``origin_source``……）AI 就永远看不到，只能再回来追着加——这是结构性缺陷，不是漏了
    一个字段。现在以读取模型 ``JobOut`` 为唯一真相，加列即自动可见；要隐藏某列就进
    ``_JOB_BRIEF_EXCLUDED_FIELDS`` 并写明理由。

    ``compact=True`` 用于**岗位列表**：除排除项外再丢掉大段正文（``description`` /
    ``requirements`` / ``additional_info`` / ``note``），避免一次列 20 条就把上下文撑爆——
    列表只需要"是哪一条"，正文留给 ``get_job`` 单查时再给（此时 ``compact=False`` 全给）。
    注意 ``compact`` 丢的是**已知的大文本列**，其余标量列（含新增的 ``deadline``）一律照常带出。

    ``JobOut.model_validate`` 的读取校验器全是直通（见 schemas/job.py 的说明），
    这里不会因历史数据而抛错；``model_dump`` 会带上 computed_field ``apply_supported``，
    无害。
    """
    from ...schemas.job import JobOut

    data = JobOut.model_validate(job).model_dump(mode="json")
    excluded = _JOB_BRIEF_EXCLUDED_FIELDS
    if compact:
        excluded = excluded | _JOB_BRIEF_COMPACT_EXCLUDED_FIELDS
    return {key: value for key, value in data.items() if key not in excluded}


def _load_profile(db: Session) -> ProfileOut | None:
    """read-modify-write 用的旧形状全量快照（含 hidden/未映射字段的值）。

    工具写入口是旧 PUT 协议：拿不到隐藏字段的值，"只改一个字段"的 read-modify-write
    就会把隐藏值清空（R-67 要求值保留）。所以这里读**编辑视图**（project_legacy_profile）
    而不是消费快照；它不是发给模型的内容，不构成 AI 取数。
    """
    if not legacy_profile_has_entries(db):
        return None
    return project_legacy_profile(db)


def _profile_snapshot(db: Session) -> ProfileOut | None:
    """AI 可读资料快照：当前组 + hidden 已剔除（唯一入口见 ``profile.ai_profile``）。"""
    if not legacy_profile_has_entries(db):
        return None
    return load_ai_profile(db)
