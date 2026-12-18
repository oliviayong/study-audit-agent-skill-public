"""v0.6 (development): v0.5 facts and label rules, new rubric and prompt wording."""
import json
from pathlib import Path

from study_audit import audit
from study_audit.schema_v5 import AuditFactsV5, derive_audit as derive5
from study_audit.schema_v6 import AuditFactsV6, derive_audit as derive6

ROOT = Path(__file__).resolve().parents[1]


def test_v06_derives_the_same_labels_as_v05_on_every_discovery2_gold_record():
    paths = sorted((ROOT / "gold" / "discovery2_v05").glob("*.json"))
    assert paths
    for p in paths:
        facts = json.loads(p.read_text())["facts"]
        r5 = derive5(AuditFactsV5.model_validate(facts)).model_dump(mode="json", exclude={"facts", "audit_schema_version"})
        r6 = derive6(AuditFactsV6.model_validate({**facts, "audit_schema_version": "0.6"}))
        assert r6.audit_schema_version == "0.6"
        assert r6.model_dump(mode="json", exclude={"facts", "audit_schema_version"}) == r5, p.name


def test_v06_prompt_carries_every_change_and_the_v06_rubric():
    prompt = audit.build_prompt("PMID:1", {"Methods": "x"}, schema_version="0.6")
    head = prompt.split("JSON output schema")[0]
    for tag in ("[C]", "[V]", "[E]", "[T]", "[N1]", "[S]", "[L]", "(see rubric v0.6)"):
        assert tag in head, tag
    assert "**frozen 2026-12-17**" in prompt                                # the v0.6 rubric, not v0.5
    assert audit.rubric_path("0.6").name == "audit-rubric-v06.md"


def test_v06_scored_against_v05_gold():
    from study_audit import gold_tools
    assert gold_tools.GOLD_VERSION_FOR_RUN["0.6"] == "0.5"
