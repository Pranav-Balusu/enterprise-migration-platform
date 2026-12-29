"""Source and target system definitions."""

from enum import StrEnum
from typing import Annotated

from pydantic import Field

from .common import Identifier, IRModel


class SystemType(StrEnum):
    SQLSERVER = "sqlserver"
    POSTGRESQL = "postgresql"
    ORACLE = "oracle"
    MYSQL = "mysql"
    SNOWFLAKE = "snowflake"
    BIGQUERY = "bigquery"
    QLIKVIEW = "qlikview"
    POWER_BI = "power_bi"


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


# A pointer to a secret, never the secret. Connection URLs do not match.
ConnectionRef = Annotated[str, Field(pattern=r"^(env|vault|secret):[A-Za-z0-9_./-]+$")]


class SystemRef(IRModel):
    system_id: Identifier
    system_type: SystemType
    name: Identifier
    environment: Environment
    product_version: str | None = None
    connection_ref: ConnectionRef | None = None
