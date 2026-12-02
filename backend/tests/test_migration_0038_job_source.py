# SPDX-License-Identifier: Apache-2.0
"""0038_job_source：建 job_source 表 + 种入国聘 + candidate_job 加 external_id。

revision 字面量不写死：head 用 head_revision()，降级用 prior_revision("_job_source")。
"""

from __future__ import annotations

from alembic import command
from app.database_migrations import build_alembic_config
from sqlalchemy import create_engine, inspect, text
from tests.migration_refs import alembic_version_of, head_revision, prior_revision

TABLE = "job_source"
CANDIDATE_TABLE = "candidate_job"


def _columns(engine, table: str) -> set[str]:
    return {column["name"] for column in inspect(engine).get_columns(table)}


def test_migration_0038_creates_source_table_and_seeds_iguopin(tmp_path):
    """升级：建表 + 种入 id=1 国聘；候选表拿到 external_id 列；降级：两者消失。"""
    engine = create_engine(f"sqlite:///{(tmp_path / 'job_source.db').as_posix()}")
    config = build_alembic_config(engine)
    try:
        command.upgrade(config, prior_revision("_job_source"))
        assert TABLE not in set(inspect(engine).get_table_names())
        assert "external_id" not in _columns(engine, CANDIDATE_TABLE)

        command.upgrade(config, "head")
        assert alembic_version_of(engine) == head_revision()
        assert TABLE in set(inspect(engine).get_table_names())
        assert "external_id" in _columns(engine, CANDIDATE_TABLE)
        with engine.connect() as connection:
            rows = connection.execute(
                text(f"SELECT id, name, kind, request_url FROM {TABLE}")
            ).all()
        assert len(rows) == 1
        assert rows[0][0] == 1
        assert rows[0][2] == "iguopin"
        assert rows[0][3].startswith("https://gp-api.iguopin.com")

        command.downgrade(config, prior_revision("_job_source"))
        assert TABLE not in set(inspect(engine).get_table_names())
        assert "external_id" not in _columns(engine, CANDIDATE_TABLE)

        command.upgrade(config, "head")
        assert TABLE in set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_migration_0038_seed_is_idempotent(tmp_path):
    """重跑 upgrade 不产生第二条国聘（INSERT OR IGNORE + 显式 id）。"""
    engine = create_engine(f"sqlite:///{(tmp_path / 'idempotent.db').as_posix()}")
    config = build_alembic_config(engine)
    try:
        command.upgrade(config, "head")
        migration = __import__("importlib").import_module(
            "migrations.versions.0038_job_source"
        )
        from alembic.migration import MigrationContext
        from alembic.operations import Operations

        with engine.begin() as connection:
            context = MigrationContext.configure(connection)
            with Operations.context(context):
                migration.upgrade()
        with engine.connect() as connection:
            count = connection.execute(text(f"SELECT COUNT(*) FROM {TABLE}")).scalar()
        assert count == 1
    finally:
        engine.dispose()
