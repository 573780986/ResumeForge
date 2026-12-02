# SPDX-License-Identifier: Apache-2.0
"""0038：JSON 接口岗位采集器。

两件事：

1. **新建 job_source 表**：一条 = 一个用户保存的「请求链接」（请求 URL/方法/头/体 + 筛选 +
   自动采集开关 + 上次采集状态）。并种入内置「国聘」一行，开箱即用。
2. **candidate_job 加 external_id 列**：接口返回的稳定唯一键，用于精确去重（可空、带索引）。

不变量：
- 表/列已存在则跳过（迁移会跑在"只有部分业务表"的库上）；
- external_id 可空、默认空串，旧行不受影响；
- 降级只删这两样（列 + 表），不动任何既有数据；
- job_source 种子用 INSERT OR IGNORE（迁移重跑不产生重复）。
"""

from __future__ import annotations

import contextlib
import json
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision: str = "0038_job_source"
down_revision: str | Sequence[str] | None = "0037_conversation_group"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "job_source"
_CANDIDATE = "candidate_job"
_EXTERNAL_COLUMN = "external_id"
_EXTERNAL_INDEX = "ix_candidate_job_external_id"
_KIND_INDEX = "ix_job_source_kind"
_CREATED_INDEX = "ix_job_source_created_at"

_SEED_NAME = "国聘（默认）"
_SEED_KIND = "iguopin"
_SEED_URL = "https://gp-api.iguopin.com/api/jobs/v1/recom-job"
_SEED_HEADERS = {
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
_SEED_BODY = {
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


def _table_names() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _column_names(table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    """建 job_source 表 + 种入国聘；给 candidate_job 加 external_id 列。"""
    tables = _table_names()
    if _TABLE not in tables:
        op.create_table(
            _TABLE,
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(length=64), nullable=False, server_default=""),
            sa.Column("kind", sa.String(length=32), nullable=False, server_default="iguopin"),
            sa.Column("request_url", sa.String(length=2048), nullable=False, server_default=""),
            sa.Column("request_method", sa.String(length=8), nullable=False, server_default="POST"),
            sa.Column("headers_json", sa.JSON(), nullable=True),
            sa.Column("body_json", sa.JSON(), nullable=True),
            sa.Column("filters_json", sa.JSON(), nullable=True),
            sa.Column("auto_enabled", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("last_run_at", sa.DateTime(), nullable=True),
            sa.Column("last_result", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        op.create_index(_KIND_INDEX, _TABLE, ["kind"])
        op.create_index(_CREATED_INDEX, _TABLE, ["created_at"])
        # 种入内置国聘来源。INSERT OR IGNORE + 显式 id：表刚建是空的，直接用 id=1。
        now = datetime.now(UTC).isoformat()
        conn = op.get_bind()
        conn.execute(
            sa.text(
                f"INSERT OR IGNORE INTO {_TABLE} "
                "(id, name, kind, request_url, request_method, headers_json, body_json, "
                "filters_json, auto_enabled, last_run_at, last_result, created_at, updated_at) "
                "VALUES (1, :name, :kind, :url, :method, :headers, :body, :filters, 0, NULL, :result, :now, :now)"
            ),
            {
                "name": _SEED_NAME,
                "kind": _SEED_KIND,
                "url": _SEED_URL,
                "method": "POST",
                "headers": json.dumps(_SEED_HEADERS, ensure_ascii=False),
                "body": json.dumps(_SEED_BODY, ensure_ascii=False),
                "filters": json.dumps({}, ensure_ascii=False),
                "result": json.dumps({}, ensure_ascii=False),
                "now": now,
            },
        )

    # candidate_job.external_id：可空列 + 索引。
    if _CANDIDATE in tables and _EXTERNAL_COLUMN not in _column_names(_CANDIDATE):
        op.add_column(
            _CANDIDATE,
            sa.Column(_EXTERNAL_COLUMN, sa.String(length=128), nullable=False, server_default=""),
        )
        op.create_index(_EXTERNAL_INDEX, _CANDIDATE, [_EXTERNAL_COLUMN])


def downgrade() -> None:
    """删 external_id 列与 job_source 表；不存在则跳过。"""
    tables = _table_names()
    if _CANDIDATE in tables and _EXTERNAL_COLUMN in _column_names(_CANDIDATE):
        with contextlib.suppress(Exception):  # 索引不存在时跳过
            op.drop_index(_EXTERNAL_INDEX, table_name=_CANDIDATE)
        op.drop_column(_CANDIDATE, _EXTERNAL_COLUMN)
    if _TABLE in tables:
        with contextlib.suppress(Exception):
            op.drop_index(_CREATED_INDEX, table_name=_TABLE)
        with contextlib.suppress(Exception):
            op.drop_index(_KIND_INDEX, table_name=_TABLE)
        op.drop_table(_TABLE)
