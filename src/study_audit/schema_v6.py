"""v0.6 (development, not frozen): the v0.5 output contract and derivation, re-labelled 0.6.

Every v0.6 change (L, V, T, E, C, S, N1; references/audit-rubric-v06.md) is wording the model reads, in the
rubric and the prompt. The facts and the label rules are the same as v0.5, so gold for v0.5 scores v0.6 runs.
"""
from __future__ import annotations

from typing import Literal

from .schema_v5 import AuditFactsV5, ValidationAuditV5, derive_audit as derive_audit_v5


class AuditFactsV6(AuditFactsV5):
    audit_schema_version: Literal["0.6"]  # type: ignore[assignment]


class ValidationAuditV6(ValidationAuditV5):
    audit_schema_version: Literal["0.6"]  # type: ignore[assignment]
    facts: AuditFactsV6  # type: ignore[assignment]


def derive_audit(facts: AuditFactsV6) -> ValidationAuditV6:
    record = derive_audit_v5(facts).model_dump(mode="python", exclude={"facts", "audit_schema_version"})
    return ValidationAuditV6(**record, audit_schema_version="0.6", facts=facts)
