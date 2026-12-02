# SPDX-License-Identifier: Apache-2.0
"""0039_job_dates：candidate_job 加 posted_at/deadline，job 加 deadline。

revision 字面量不写死：head 用 head_revision()，降级用 prior_revision("_job_dates")。
"""

from __future__ import annotations

from alembic import command
from app.database_migrations import build_alembic_config
from sqlalchemy import create_engine, inspect
from tests.migration_refs import alembic_version_of, head_revision, prior_revision

CANDIDATE_TABLE = "candidate_job"
JOB_TABLE = "job"


def _columns(engine, table: str) -> set[str]:
    return {column["name"] for column in inspect(engine).get_columns(table)}


def test_migration_0039_adds_date_columns(tmp_path):
    """升级：candidate_job 有 posted_at/deadline，job 有 deadline；降级：三列消失。"""
    engine = create_engine(f"sqlite:///{(tmp_path / 'job_dates.db').as_posix()}")
    config = build_alembic_config(engine)
    try:
        command.upgrade(config, prior_revision("_job_dates"))
        assert "posted_at" not in _columns(engine, CANDIDATE_TABLE)
        assert "deadline" not in _columns(engine, CANDIDATE_TABLE)
        assert "deadline" not in _columns(engine, JOB_TABLE)

        command.upgrade(config, "head")
        assert alembic_version_of(engine) == head_revision()
        candidate_cols = _columns(engine, CANDIDATE_TABLE)
        assert "posted_at" in candidate_cols
        assert "deadline" in candidate_cols
        assert "deadline" in _columns(engine, JOB_TABLE)

        command.downgrade(config, prior_revision("_job_dates"))
        assert "posted_at" not in _columns(engine, CANDIDATE_TABLE)
        assert "deadline" not in _columns(engine, CANDIDATE_TABLE)
        assert "deadline" not in _columns(engine, JOB_TABLE)

        command.upgrade(config, "head")
        assert "deadline" in _columns(engine, CANDIDATE_TABLE)
    finally:
        engine.dispose()

