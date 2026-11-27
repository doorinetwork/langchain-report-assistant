
"""
app/db/repository.py

B-03/B-05/B-10:
Use fixed SELECT statements and bind parameters only.
SQL is never exposed to the model.
"""

from sqlalchemy import text

from app.core.settings import load_settings
from app.services.errors import ServiceError


CATEGORIES = {
    "EXPERIMENT",
    "DAILY_WORK",
    "RESEARCH_PLAN",
    "DATA_PROCESSING",
    "PROMPT",
    "MEETING",
}

EXPECTED_DATABASE = "report_agent_lab"

# Only embeddings created by the configured embedding model are eligible.
FRESH = """
r.index_status = 'ready'
AND e.model_name = :model
AND e.indexed_revision = r.revision
AND public.vector_dims(e.embedding) = 384
AND public.vector_norm(e.embedding) > 0
AND e.overview_hash = encode(
    sha256(convert_to(r.overview, 'UTF8')),
    'hex'
)
"""

JOIN = """
FROM public.reports r
JOIN public.report_embeddings e
    ON e.report_id = r.report_id
JOIN public.report_read_view v
    ON v.report_id = r.report_id
"""

TABLES = (
    "report_categories",
    "reports",
    "report_embeddings",
    "experiment_reports",
    "daily_work_reports",
    "research_plans",
    "data_processing_reports",
    "prompt_reports",
    "prompt_versions",
    "meeting_minutes",
)


class Repository:
    """Read-only repository for report and embedding data."""

    def __init__(self, db):
        self.db = db
        self.settings = load_settings()
        self.model = self.settings.EMBEDDING_MODEL

    def preflight(self):
        """Check database, pgvector, categories, and eligible embeddings."""
        try:
            with self.db.read() as conn:
                database = conn.execute(
                    text("SELECT current_database()")
                ).scalar_one()

                extension = conn.execute(
                    text(
                        "SELECT extversion "
                        "FROM pg_extension "
                        "WHERE extname = 'vector'"
                    )
                ).scalar_one_or_none()

                codes = set(
                    conn.execute(
                        text(
                            "SELECT code "
                            "FROM public.report_categories"
                        )
                    ).scalars()
                )

                if (
                    database != EXPECTED_DATABASE
                    or not extension
                    or codes != CATEGORIES
                ):
                    raise ServiceError("DB_UNAVAILABLE")

                count = conn.execute(
                    text(
                        "SELECT count(*) "
                        + JOIN
                        + " WHERE "
                        + FRESH
                    ),
                    {"model": self.model},
                ).scalar_one()

                return {
                    "db": "ready",
                    "database": database,
                    "pgvector": extension,
                    "categories": sorted(codes),
                    "eligible_vectors": count,
                }

        except ServiceError:
            raise
        except Exception:
            raise ServiceError("DB_UNAVAILABLE") from None

    def candidates(
        self,
        vector,
        category_code,
        top_k,
        report_id=None,
    ):
        """Retrieve eligible reports using pgvector cosine distance."""

        sql = text(
            """
            SELECT
                v.report_id,
                v.title,
                v.content,
                v.overview,
                v.category_code,
                v.revision,
                e.embedding OPERATOR(public.<=>)
                    CAST(:vec AS public.vector) AS distance
            """
            + JOIN
            + """
            WHERE
            """
            + FRESH
            + """
            AND (
                CAST(:cat AS text) IS NULL
                OR v.category_code = :cat
            )
            AND (
                CAST(:rid AS bigint) IS NULL
                OR v.report_id = :rid
            )
            ORDER BY distance ASC, v.report_id ASC
            LIMIT :k
            """
        )

        params = {
            "vec": "[" + ",".join(str(float(x)) for x in vector) + "]",
            "model": self.model,
            "cat": category_code,
            "rid": report_id,
            "k": top_k,
        }

        try:
            with self.db.read() as conn:
                rows = conn.execute(sql, params).mappings()
                return [dict(row) for row in rows]
        except Exception:
            raise ServiceError("DB_UNAVAILABLE") from None

    def lookup(self, report_id):
        """Find a report and check whether its embedding is fresh."""

        sql = text(
            """
            SELECT
                r.report_id,
                c.code AS category_code,
                r.index_status,
                r.revision,
                COALESCE(
                    (
                    """
            + FRESH
            + """
                    ),
                    false
                ) AS embedding_fresh
            FROM public.reports r
            JOIN public.report_categories c
                ON c.category_id = r.category_id
            LEFT JOIN public.report_embeddings e
                ON e.report_id = r.report_id
            WHERE r.report_id = :rid
            """
        )

        try:
            with self.db.read() as conn:
                row = conn.execute(
                    sql,
                    {
                        "rid": report_id,
                        "model": self.model,
                    },
                ).mappings().first()

                if row is None:
                    return {
                        "status": "not_found",
                        "report_id": report_id,
                    }

                return {
                    "status": "found",
                    **dict(row),
                }

        except Exception:
            raise ServiceError("DB_UNAVAILABLE") from None

    def snapshot(self):
        """
        Capture row counts and SHA-256 digests for fixed tables.

        This method performs SELECT operations only.
        """
        try:
            with self.db.read() as conn:
                # Must be set before the first query in this transaction.
                conn.execute(
                    text(
                        "SET TRANSACTION "
                        "ISOLATION LEVEL REPEATABLE READ"
                    )
                )

                result = {}

                for table in TABLES:
                    # Table identifiers are restricted to the fixed TABLES list.
                    sql = text(
                        """
                        SELECT
                            count(*) AS count,
                            encode(
                                sha256(
                                    convert_to(
                                        COALESCE(
                                            string_agg(
                                                j,
                                                E'\\n' ORDER BY j
                                            ),
                                            ''
                                        ),
                                        'UTF8'
                                    )
                                ),
                                'hex'
                            ) AS sha256
                        FROM (
                            SELECT row_to_json(t)::text AS j
                            FROM public."""
                        + table
                        + """ t
                        ) s
                        """
                    )

                    result[table] = dict(
                        conn.execute(sql).mappings().one()
                    )

                return result

        except Exception:
            raise ServiceError("DB_UNAVAILABLE") from None
