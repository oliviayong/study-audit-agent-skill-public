"""The holdout is run once per arm, with the registered settings (docs/holdout_preregistration.md §3, §7, §9)."""
import argparse
import json

import pytest

from study_audit import gold_tools, pilot_run


def ns(**kw):
    base = dict(schema_version="0.5", mode="live", runs=3, fallback=False, no_judge=False, strict_output=False,
                timeout=120.0, retry_of=None, papers="")
    return argparse.Namespace(**{**base, **kw})


@pytest.fixture
def ok(monkeypatch):
    """Final gold, the registered model, a clean tree at commit abc."""
    monkeypatch.setattr(gold_tools, "check_set", lambda *a, **k: {"ok": True, "papers": {}, "missing_files": [],
                                                                  "unexpected_files": [], "set": "holdout"})
    monkeypatch.setenv("OPENAI_MODEL", pilot_run.HOLDOUT_MODEL)
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: None)
    monkeypatch.setattr(pilot_run, "_git", lambda *a: "" if a[0] == "status" else "abc\n")


def write_run(root, label, failures, outputs=(), retry_of=None):
    d = root / label
    d.mkdir(parents=True)
    (d / "run_config.json").write_text(json.dumps({"label": label, "retry_of": retry_of}))
    (d / "failures.json").write_text(json.dumps(failures))
    for name in outputs:
        (d / name).write_text("{}")


def test_first_run_of_a_frozen_arm_records_commit_and_model(ok, tmp_path):
    for v in ("0.4", "0.5"):
        prov = pilot_run.holdout_guard(ns(schema_version=v), tmp_path / v)
        assert prov == {"git_commit": "abc", "model": pilot_run.HOLDOUT_MODEL, "retry_of": None}


def test_other_versions_are_refused(ok, tmp_path):
    for v in ("0.3", "0.6"):
        with pytest.raises(SystemExit, match="frozen arms"):
            pilot_run.holdout_guard(ns(schema_version=v), tmp_path)


def test_gold_must_be_final_for_both_versions(ok, monkeypatch, tmp_path):
    seen = []
    def check(set_name, version="0.4", require_final=False):
        seen.append((version, require_final))
        return {"ok": version != "0.4", "papers": {}, "missing_files": [], "unexpected_files": [], "set": set_name}
    monkeypatch.setattr(gold_tools, "check_set", check)
    with pytest.raises(SystemExit, match="--version 0.4 --require-final"):
        pilot_run.holdout_guard(ns(), tmp_path)
    assert ("0.4", True) in seen


@pytest.mark.parametrize("kw", [{"runs": 1}, {"fallback": True}, {"no_judge": True}, {"strict_output": True},
                                {"timeout": 60.0}])
def test_unregistered_settings_are_refused(ok, tmp_path, kw):
    with pytest.raises(SystemExit, match="registered plan"):
        pilot_run.holdout_guard(ns(**kw), tmp_path)


def test_other_model_is_refused(ok, monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_MODEL", "some-other-model")
    with pytest.raises(SystemExit, match="holdout model"):
        pilot_run.holdout_guard(ns(), tmp_path)


def test_uncommitted_changes_are_refused(ok, monkeypatch, tmp_path):
    monkeypatch.setattr(pilot_run, "_git", lambda *a: " M src/x.py\n" if a[0] == "status" else "abc\n")
    with pytest.raises(SystemExit, match="commit every change"):
        pilot_run.holdout_guard(ns(), tmp_path)


def test_a_completed_arm_is_never_rerun(ok, tmp_path):
    write_run(tmp_path, "v05_main", [])
    with pytest.raises(SystemExit, match="never repeated"):
        pilot_run.holdout_guard(ns(), tmp_path)


def test_retry_redoes_only_infrastructure_failures_without_output(ok, tmp_path):
    write_run(tmp_path, "v05_main", [
        {"paper": "h_a", "run": 2, "error_type": "APITimeoutError"},
        {"paper": "h_b", "run": 1, "error_type": "AuditFailed"},          # model failure: counts as wrong, no retry
        {"paper": "h_c", "run": 3, "error_type": "BudgetExceeded"},       # cap reached: no retry
    ])
    prov = pilot_run.holdout_guard(ns(retry_of="v05_main", runs=1), tmp_path)
    assert prov["only_runs"] == {"h_a": [2]} and prov["retry_of"] == "v05_main"


def test_retry_skips_runs_already_recovered_and_stops_after_two(ok, tmp_path):
    write_run(tmp_path, "v05_main", [{"paper": "h_a", "run": 1, "error_type": "RateLimitError"},
                                     {"paper": "h_a", "run": 2, "error_type": "RateLimitError"}])
    write_run(tmp_path, "v05_retry1", [], outputs=["h_a_run1.json"], retry_of="v05_main")
    assert pilot_run.holdout_guard(ns(retry_of="v05_main"), tmp_path)["only_runs"] == {"h_a": [2]}
    write_run(tmp_path, "v05_retry2", [], retry_of="v05_main")
    with pytest.raises(SystemExit, match="limit is 2"):
        pilot_run.holdout_guard(ns(retry_of="v05_main"), tmp_path)


def test_retry_needs_an_original_run_with_something_to_retry(ok, tmp_path):
    with pytest.raises(SystemExit, match="original holdout run"):
        pilot_run.holdout_guard(ns(retry_of="missing"), tmp_path)
    write_run(tmp_path, "v05_main", [{"paper": "h_b", "run": 1, "error_type": "AuditFailed"}])
    with pytest.raises(SystemExit, match="nothing to retry"):
        pilot_run.holdout_guard(ns(retry_of="v05_main"), tmp_path)


def test_preview_is_allowed_without_live_checks(tmp_path):
    assert pilot_run.holdout_guard(ns(mode="preview"), tmp_path) == {}


def test_holdout_subsets_are_refused(ok):
    with pytest.raises(SystemExit, match="all 20 papers"):
        pilot_run.main(["run", "--set", "holdout", "--schema-version", "0.5", "--papers", "h_x", "--mode", "preview"])


def test_only_runs_limits_the_loop(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(pilot_run.real_paper, "main", lambda a: calls.append(a))
    pilot_run.run(["h_a", "h_b"], mode="preview", runs=3, fallback=False, judge=True, label="x",
                  schema_version="0.5", gold_dir=tmp_path, results_root=tmp_path,
                  paper_meta={"h_a": {"pmid": "1", "url": "u"}, "h_b": {"pmid": "2", "url": "u"}},
                  only_runs={"h_a": [2]})
    assert len(calls) == 1 and "PMID:1" in calls[0]
