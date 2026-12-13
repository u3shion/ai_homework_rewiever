"""backfill course criterion library

Revision ID: 20261213_0018
Revises: 20261213_0017
Create Date: 2026-12-13 19:15:00
"""

import uuid
from collections import defaultdict
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261213_0018"
down_revision: str | None = "20261213_0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    connection = op.get_bind()
    rows = connection.execute(
        sa.text(
            """
            SELECT
                rc.id AS rubric_id,
                a.course_id,
                a.created_by_id,
                rc.title,
                rc.description,
                rc.guidance,
                rc.max_score,
                rc.created_at,
                rc.updated_at
            FROM rubric_criteria rc
            JOIN assignments a ON a.id = rc.assignment_id
            WHERE rc.library_criterion_id IS NULL
            ORDER BY rc.created_at
            """
        )
    ).mappings()
    grouped: dict[tuple[object, ...], list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        key = (
            row["course_id"],
            row["title"],
            row["description"],
            row["guidance"],
            row["max_score"],
        )
        grouped[key].append(dict(row))

    for entries in grouped.values():
        first = entries[0]
        library_id = uuid.uuid4()
        connection.execute(
            sa.text(
                """
                INSERT INTO course_criteria (
                    id, course_id, created_by_id, title, description, guidance,
                    max_score, usage_count, created_at, updated_at
                ) VALUES (
                    :id, :course_id, :created_by_id, :title, :description, :guidance,
                    :max_score, :usage_count, :created_at, :updated_at
                )
                """
            ),
            {
                "id": library_id,
                "course_id": first["course_id"],
                "created_by_id": first["created_by_id"],
                "title": first["title"],
                "description": first["description"],
                "guidance": first["guidance"],
                "max_score": first["max_score"],
                "usage_count": len(entries),
                "created_at": first["created_at"],
                "updated_at": entries[-1]["updated_at"],
            },
        )
        connection.execute(
            sa.text(
                "UPDATE rubric_criteria "
                "SET library_criterion_id = :library_id "
                "WHERE id IN :rubric_ids"
            ).bindparams(sa.bindparam("rubric_ids", expanding=True)),
            {
                "library_id": library_id,
                "rubric_ids": [entry["rubric_id"] for entry in entries],
            },
        )


def downgrade() -> None:
    connection = op.get_bind()
    connection.execute(sa.text("UPDATE rubric_criteria SET library_criterion_id = NULL"))
    connection.execute(sa.text("DELETE FROM course_criteria"))
