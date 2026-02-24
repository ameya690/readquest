"""repeat-session rate view for the progress-map experiment

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-11

Share of children who start a second reading session within 7 days of their
first, split by the `progress_map` feature flag. Only children whose first
session is at least 7 days old are counted, so recent sign-ups don't drag the
rate down before they've had the chance to come back.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

VIEW = """
CREATE VIEW v_repeat_session_rate AS
WITH first_session AS (
    SELECT child_id, min(started_at) AS first_at
    FROM reading_sessions
    GROUP BY child_id
),
cohort AS (
    SELECT
        f.child_id,
        EXISTS (
            SELECT 1 FROM reading_sessions s
            WHERE s.child_id = f.child_id
              AND s.started_at > f.first_at
              AND s.started_at <= f.first_at + interval '7 days'
        ) AS repeated
    FROM first_session f
    WHERE f.first_at <= now() - interval '7 days'
)
SELECT
    coalesce(ff.enabled, false) AS progress_map_enabled,
    count(*) AS children,
    count(*) FILTER (WHERE c.repeated) AS repeat_children,
    round(avg(c.repeated::int)::numeric, 4) AS repeat_rate
FROM cohort c
LEFT JOIN feature_flags ff ON ff.child_id = c.child_id AND ff.key = 'progress_map'
GROUP BY 1
"""


def upgrade() -> None:
    op.execute(VIEW)


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS v_repeat_session_rate")
