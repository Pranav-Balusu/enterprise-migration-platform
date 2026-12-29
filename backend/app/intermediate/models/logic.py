"""Business logic, conversions, mappings and validation results."""

from enum import StrEnum

from pydantic import AwareDatetime, Field, model_validator

from .common import Confidence, Identifier, IRModel, ReviewStatus
from .schema import ColumnRef


class Language(StrEnum):
    SQL = "sql"
    QLIK_EXPRESSION = "qlik_expression"
    QLIK_LOAD_SCRIPT = "qlik_load_script"
    DAX = "dax"
    POWER_QUERY_M = "power_query_m"


class Origin(StrEnum):
    RULE = "rule"
    AI = "ai"
    USER = "user"


class Expression(IRModel):
    """Original source logic. It is never overwritten by a conversion."""

    expression_id: Identifier
    language: Language
    source_text: str = Field(min_length=1)
    inputs: tuple[ColumnRef, ...] = ()
    depends_on: tuple[Identifier, ...] = ()


class ConversionStatus(StrEnum):
    CONVERTED = "converted"
    PARTIAL = "partial"
    UNSUPPORTED = "unsupported"
    FAILED = "failed"


class Conversion(IRModel):
    conversion_id: Identifier
    expression_id: Identifier
    target_language: Language
    status: ConversionStatus
    origin: Origin
    confidence: Confidence
    target_text: str | None = None
    warnings: tuple[str, ...] = ()
    unsupported_constructs: tuple[str, ...] = ()
    review_status: ReviewStatus = ReviewStatus.PENDING

    @model_validator(mode="after")
    def check_text_matches_status(self) -> "Conversion":
        has_text = bool(self.target_text and self.target_text.strip())
        usable = self.status in (ConversionStatus.CONVERTED, ConversionStatus.PARTIAL)
        if usable != has_text:
            raise ValueError("target_text is required only for converted or partial results")
        if self.status is ConversionStatus.CONVERTED and self.unsupported_constructs:
            raise ValueError("a converted result cannot list unsupported constructs")
        return self

    @property
    def requires_manual_review(self) -> bool:
        """Anything not fully converted by rules or a person needs approval."""
        if self.review_status is ReviewStatus.APPROVED:
            return False
        return (
            self.status is not ConversionStatus.CONVERTED
            or self.origin is Origin.AI
            or bool(self.warnings)
            or self.confidence < 0.8
        )


class Mapping(IRModel):
    mapping_id: Identifier
    source: ColumnRef
    target: ColumnRef
    origin: Origin
    confidence: Confidence
    expression_id: Identifier | None = None  # None means a direct copy
    review_status: ReviewStatus = ReviewStatus.PENDING


class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class ValidationResult(IRModel):
    result_id: Identifier
    category: Identifier
    passed: bool
    severity: Severity
    message: str
    checked_at: AwareDatetime
    subject_id: Identifier | None = None
