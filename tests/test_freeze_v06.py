"""v0.6 is frozen (2026-12-17; draft 2 unchanged; docs/holdout2_preregistration.md §9 step 3).

Pins everything the model reads or the v0.6 labels depend on: the rubric, the prompt instructions, the
output schema and schema_v6.py. The label code itself is schema_v5.derive_audit, pinned by
test_freeze_v05.py. If one of these fails, the change belongs in v0.7, not in v0.6.
"""
import hashlib
import json
from pathlib import Path

from study_audit import audit
from study_audit.schema_v6 import AuditFactsV6

ROOT = Path(__file__).resolve().parents[1]

FROZEN_FILES = {
    "src/study_audit/schema_v6.py": "e568c8881ecde49e",
    "references/audit-rubric-v06.md": "8d4cf55b12c60c4a",
}
FROZEN_PROMPT = "8d7f6de29f301579"
FROZEN_SCHEMA = "07caa95060205396"


def _h(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def test_frozen_v06_files_are_unchanged():
    for path, digest in FROZEN_FILES.items():
        assert _h((ROOT / path).read_bytes()) == digest, path


def test_frozen_v06_prompt_is_unchanged():
    head = audit.build_prompt("PMID:1", {"Methods": "x"}, schema_version="0.6").split("JSON output schema")[0]
    assert _h(head.encode()) == FROZEN_PROMPT


def test_frozen_v06_output_schema_is_unchanged():
    assert _h(json.dumps(AuditFactsV6.model_json_schema(), sort_keys=True).encode()) == FROZEN_SCHEMA


def test_rubric_v06_says_frozen():
    assert "**frozen 2026-12-17**" in (ROOT / "references/audit-rubric-v06.md").read_text()
