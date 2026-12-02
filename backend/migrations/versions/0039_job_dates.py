# SPDX-License-Identifier: Apache-2.0
"""0039：候选岗位与正式岗位补「发布时间」与「报名截止时间」两列。

接口采集（国聘）返回的每条岗位都带 start_time（发布）/ end_time（截止），但此前适配器
没接、库里也没列，于是界面上「发布时间」永远空着、「截止时间」根本没有。

两件事：
1. candidate_job 加 posted_at / deadline（原文文本，只到日，可空、默认空串）；
2. job 加 deadline（posted_at 早就在，只差截止时间）；

不变量：
- 表/列已存在则跳过（迁移会跑在"只有部分业务表"的库上）；
- 新列都可空 + 默认空串，旧行不受影响、不需要回填；
- 降级只删这三列，不动任何既有数据。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0039_job_dates"
down_revision: str | Sequence[str] | None = "0038_job_source"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CANDIDATE = "candidate_job"
_JOB = "job"
_CANDIDATE_COLUMNS = ("posted_at", "deadline")
_JOB_COLUMNS = ("deadline",)


def _table_names() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _column_names(table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    """给 candidate_job 与 job 补日期列（已存在则跳过）。"""
    tables = _table_names()
    if _CANDIDATE in tables:
        existing = _column_names(_CANDIDATE)
        for name in _CANDIDATE_COLUMNS:
            if name not in existing:
                op.add_column(
                    _CANDIDATE,
                    sa.Column(name, sa.String(length=32), nullable=False, server_default=""),
                )
    if _JOB in tables:
        existing = _column_names(_JOB)
        for name in _JOB_COLUMNS:
            if name not in existing:
                op.add_column(
                    _JOB,
                    sa.Column(name, sa.String(length=32), nullable=False, server_default=""),
                )


def downgrade() -> None:
    """删掉这三列（不存在则跳过）。"""
    tables = _table_names()
    if _CANDIDATE in tables:
        existing = _column_names(_CANDIDATE)
        for name in _CANDIDATE_COLUMNS:
            if name in existing:
                op.drop_column(_CANDIDATE, name)
    if _JOB in tables:
        existing = _column_names(_JOB)
        for name in _JOB_COLUMNS:
            if name in existing:
                op.drop_column(_JOB, name)

