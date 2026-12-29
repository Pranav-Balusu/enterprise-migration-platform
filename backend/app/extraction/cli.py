"""Extract a PostgreSQL schema and save it: python -m backend.app.extraction.cli"""

import argparse
import os

from sqlalchemy import create_engine

from ..database.session import session_factory
from ..repositories.ir_repository import IRRepository
from ..storage.artifact_store import LocalArtifactStore
from .erp_extractor.relational import extract_document


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--schema", default="public")
    args = parser.parse_args()

    url = os.environ.get("SOURCE_DATABASE_URL")
    if not url or not url.startswith("postgresql"):
        raise SystemExit("Set SOURCE_DATABASE_URL to a PostgreSQL URL")

    # The source connection is read-only so extraction cannot change the ERP.
    engine = create_engine(url, connect_args={"connect_timeout": 10}).execution_options(
        postgresql_readonly=True
    )
    try:
        document = extract_document(engine, args.schema, args.project)
    finally:
        engine.dispose()

    with session_factory().begin() as session:
        IRRepository(session, LocalArtifactStore("var/artifacts")).save(document)

    print(f"Saved IR {document.ir_id}")
    for table in document.tables:
        print(f"  {table.table_id}: {len(table.columns)} columns")
    for result in document.validation_results:
        print(f"  WARNING {result.subject_id}: {result.message}")


if __name__ == "__main__":
    main()
