"""v0.5 is frozen (2026-12-11; D1, D4, D5). Nothing the model reads or the labels depend on may change.

v0.4 was frozen by pinning its schema and rubric files (test_schema_v5.py). That leaves one gap: the
prompt text is built in audit.py, which is not pinned, so a prompt edit could change model behaviour
without any frozen file changing. This test closes it for both holdout arms by also pinning the exact
prompt instructions and the JSON schema the model is given.

If one of these fails, the change belongs in a new version (v0.6), not in v0.4 or v0.5.
"""
import hashlib
import json
from pathlib import Path

from study_audit import audit
from study_audit.schema_v4 import AuditFactsV4
from study_audit.schema_v5 import AuditFactsV5

ROOT = Path(__file__).resolve().parents[1]

FROZEN_FILES = {
    "src/study_audit/schema_v5.py": "dcb7cd50fc131f54",
    "references/audit-rubric-v05.md": "e78f4aa09547560b",
}
FROZEN_PROMPTS = {"0.4": "f0f69432fabe3418", "0.5": "d712a23c7041be5f"}
FROZEN_SCHEMAS = {"0.4": (AuditFactsV4, "05c3c2551628d921"), "0.5": (AuditFactsV5, "ecb7f2698d91c72c")}


def _h(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def test_frozen_v05_files_are_unchanged():
    for path, digest in FROZEN_FILES.items():
        assert _h((ROOT / path).read_bytes()) == digest, path


def test_frozen_prompt_instructions_are_unchanged():
    for version, digest in FROZEN_PROMPTS.items():
        head = audit.build_prompt("PMID:1", {"Methods": "x"}, schema_version=version).split("JSON output schema")[0]
        assert _h(head.encode()) == digest, f"prompt v{version}"


def test_frozen_output_schemas_are_unchanged():
    for version, (model, digest) in FROZEN_SCHEMAS.items():
        assert _h(json.dumps(model.model_json_schema(), sort_keys=True).encode()) == digest, f"schema v{version}"


def test_rubric_v05_says_frozen():
    assert "**frozen 2026-12-11**" in (ROOT / "references/audit-rubric-v05.md").read_text()
