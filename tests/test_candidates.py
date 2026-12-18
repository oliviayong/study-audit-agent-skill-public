"""Candidate finder: reproducible sampling, exclusions, seeded split, Methods extraction. No network."""
import json
from urllib.parse import parse_qs, urlparse

import pytest

from study_audit import candidates as c

CONFIG = {
    "common_filter": "OPEN_ACCESS:y",
    "exclude_pmids": ["999"],
    "strata": {
        "alpha": {"query": "a", "targets": {"discovery": 1, "holdout": 2}},
        "beta": {"query": "b", "targets": {"discovery": 1, "holdout": 1}},
        "manual_s": {"manual": True, "targets": {"discovery": 0, "holdout": 1}},
    },
}


def fake_epmc(n=20):
    calls = []

    def get(url):
        q = parse_qs(urlparse(url).query)["query"][0]
        calls.append(q)
        if q.startswith("EXT_ID:"):
            pmid = q.split(":")[1].split()[0]
            res = [{"pmid": pmid, "pmcid": "PMC1", "title": "Manual", "license": "cc by"}]
        else:
            tag = q[1]
            res = [{"pmid": f"{tag}{i}", "pmcid": f"PMC{tag}{i}", "title": f"T {tag}{i}", "pubYear": "2020",
                    "license": "cc by", "pubTypeList": {"pubType": ["research-article"]}} for i in range(n)]
            res.append({"pmid": "999", "pmcid": "PMC999", "title": "pilot paper"})
            res.append({"pmid": "nopmc", "title": "abstract only"})
        return json.dumps({"hitCount": 1234, "resultList": {"result": res}}).encode()
    get.calls = calls
    return get


def test_search_is_seeded_reproducible_and_records_provenance():
    a = c.search(None, n=3, pool=50, seed=7, config=CONFIG, existing=[], get=fake_epmc())
    b = c.search(None, n=3, pool=50, seed=7, config=CONFIG, existing=[], get=fake_epmc())
    assert [r["pmid"] for r in a] == [r["pmid"] for r in b]
    assert len(a) == 6 and {r["stratum"] for r in a} == {"alpha", "beta"}     # manual stratum not searched
    r = a[0]
    assert r["query"] == "(a) AND OPEN_ACCESS:y" and r["hit_count"] == 1234 and r["seed"] == 7 and r["pool_rank"]


def test_search_excludes_pilot_papers_records_without_pmc_and_existing_candidates():
    rows = c.search(["alpha"], n=50, pool=50, seed=1, config=CONFIG, existing=[{"pmid": "a0"}], get=fake_epmc())
    pmids = {r["pmid"] for r in rows}
    assert "999" not in pmids and "nopmc" not in pmids and "a0" not in pmids
    assert len(pmids) == 19


def test_different_seed_gives_a_different_sample():
    a = c.search(["alpha"], n=3, pool=50, seed=1, config=CONFIG, existing=[], get=fake_epmc())
    b = c.search(["alpha"], n=3, pool=50, seed=2, config=CONFIG, existing=[], get=fake_epmc())
    assert [r["pmid"] for r in a] != [r["pmid"] for r in b]


def test_manual_add_records_source_and_rejects_duplicates():
    row = c.add_manual("123", "manual_s", "Roberts et al. 2021", config=CONFIG, existing=[], get=fake_epmc())
    assert (row["pmid"], row["source"], row["stratum"]) == ("123", "Roberts et al. 2021", "manual_s")
    with pytest.raises(SystemExit, match="already"):
        c.add_manual("123", "manual_s", "x", config=CONFIG, existing=[row], get=fake_epmc())
    with pytest.raises(SystemExit, match="Unknown stratum"):
        c.add_manual("5", "nope", "x", config=CONFIG, existing=[], get=fake_epmc())


def screened(stratum, n, eligible="yes"):
    return [{"stratum": stratum, "pmid": f"{stratum}{i}", "pmcid": "P", "title": "t", "license": "cc by",
             "eligible": eligible} for i in range(n)]


def test_assign_only_uses_eligible_rows_is_seeded_and_reports_shortfall():
    rows = screened("alpha", 5) + screened("alpha", 3, eligible="no") + screened("beta", 1)
    out1, short1 = c.assign(rows, config=CONFIG, seed=3)
    out2, _ = c.assign(rows, config=CONFIG, seed=3)
    assert out1 == out2
    sets = [(r["stratum"], r["set"]) for r in out1]
    assert sets.count(("alpha", "holdout")) == 2 and sets.count(("alpha", "discovery")) == 1
    assert sets.count(("beta", "holdout")) == 1                       # holdout is filled first
    assert short1 == {"beta": {"discovery": 1}, "manual_s": {"holdout": 1}}
    assert len({r["paper_key"] for r in out1}) == len(out1)


JATS = b"""<article><front><abstract><p>Abstract text.</p></abstract></front><body>
<sec><title>Introduction</title><p>Intro.</p></sec>
<sec><title>Materials and Methods</title><p>We split  data 80/20.</p>
  <sec><title>Statistical analysis</title><p>Threshold set on <italic>validation</italic> set.</p></sec></sec>
<sec sec-type="results"><title>Results</title><p>AUC 0.9.</p></sec>
</body></article>"""


def test_extract_methods_by_title_keeps_subsections_and_skips_other_sections():
    text = c.extract_methods(JATS)
    assert text.splitlines() == ["Materials and Methods", "We split data 80/20.",
                                 "Statistical analysis", "Threshold set on validation set."]


def test_extract_methods_by_sec_type():
    jats = b'<article><body><sec sec-type="methods"><title>Study design</title><p>X.</p></sec></body></article>'
    assert c.extract_methods(jats) == "Study design\nX."


def test_extract_methods_fails_loudly_without_body_or_methods():
    with pytest.raises(ValueError, match="no <body>"):
        c.extract_methods(b"<article><front/></article>")
    with pytest.raises(ValueError, match="no Methods"):
        c.extract_methods(b"<article><body><sec><title>Results</title><p>x</p></sec></body></article>")


def test_prescreen_fills_columns_keeps_ai_copy_and_never_overwrites_human_rows():
    rows = [dict(screened("alpha", 1, eligible="")[0], candidate_id="c1", journal="J", pub_types="x"),
            dict(screened("alpha", 1, eligible="no")[0], candidate_id="c2", pmid="human", journal="J", pub_types="x",
                 screen_notes="human says no")]
    prompts = []

    def gen(prompt):
        prompts.append(prompt)
        return json.dumps({"eligible": "no", "failed_criteria": ["not_primary_ml_human_biomedical"],
                           "reason": "Welding defects, not human data."})
    get = lambda url: json.dumps({"hitCount": 1, "resultList": {"result": [{"abstractText": "<p>We study welds.</p>"}]}}).encode()
    n = c.prescreen(rows, config=CONFIG, generate=gen, model="m2", get=get)
    assert n == 1 and len(prompts) == 1 and "We study welds." in prompts[0] and "<p>" not in prompts[0]
    assert rows[0]["eligible"] == "no" and rows[0]["ai_eligible"] == "no" and rows[0]["screen_notes"].startswith("AI(m2):")
    assert rows[1]["screen_notes"] == "human says no" and not rows[1].get("ai_eligible")
    assert c.prescreen(rows, config=CONFIG, generate=gen, model="m2", get=get) == 0      # idempotent


def test_import_screen_tolerates_wrapped_lines_and_validates_ids(tmp_path):
    f = tmp_path / "g.csv"
    f.write_text('"candidate_id,gemini_eligible,failed_criteria,reason"\n'
                 '"c1,no,does_not_fit_stratum,""Develops a new model."""\n'
                 '"c2,yes,,""Fits."""\n', encoding="utf-8")
    screen = c.read_external_screen(f)
    rows = [{"candidate_id": "c1"}, {"candidate_id": "c2"}]
    left = c.import_screen(rows + [{"candidate_id": "c3"}], screen)            # partial batch is fine
    assert left == ["c3"]
    assert rows[0]["gemini_eligible"] == "no" and rows[0]["gemini_notes"] == "Develops a new model. [failed: does_not_fit_stratum]"
    with pytest.raises(SystemExit, match="already screened"):                  # never silently overwrite
        c.import_screen(rows, screen)
    c.import_screen(rows, screen, redo=True)
    with pytest.raises(SystemExit, match="unknown"):
        c.import_screen(rows, screen + [{"candidate_id": "c9", "gemini_eligible": "yes"}], redo=True)


def test_agreement_and_kappa():
    rows = [{"candidate_id": f"c{i}", "ai_eligible": a, "gemini_eligible": b}
            for i, (a, b) in enumerate([("yes", "yes"), ("no", "no"), ("yes", "no"), ("unsure", "yes")])]
    s = c.agreement(rows)
    assert (s["n"], s["agree"], s["disagreements"]) == (4, 2, ["c2", "c3"])
    assert c.cohen_kappa(["yes", "no"], ["yes", "no"]) == 1.0
    assert s["kappa_yes_vs_rest"] == pytest.approx(0.0)


FULL = b"""<article><front><abstract><p>Abstract with the external cohort.</p></abstract></front><body>
<sec><title>Introduction</title><p>""" + b"I" * 300 + b"""</p></sec>
<sec><title>Materials and Methods</title><p>We split data 80/20.</p></sec>
<sec sec-type="results"><title>Results</title><p>""" + b"The external cohort from Hospital B had AUC 0.8. " * 6 + b"""</p>
  <sec><title>Subgroups</title><p>Sub.</p></sec></sec>
<sec><title>Discussion</title><p>""" + b"We did not tune on the test set. " * 8 + b"""</p></sec>
<sec><title>Conclusions</title><p>""" + b"C" * 300 + b"""</p></sec>
</body><back>
<sec><title>Data Availability</title><p>""" + b"Data from Hospital B are available on request. " * 5 + b"""</p></sec>
<sec><title>Supplementary Material</title><supplementary-material><caption><p>Click here.</p></caption></supplementary-material></sec>
<sec><title>Funding</title><p>""" + b"F" * 300 + b"""</p></sec>
<app-group><app><title>Training details</title><p>""" + b"Learning rate 0.001 chosen on validation. " * 6 + b"""</p></app></app-group>
<ref-list><title>References</title><ref><mixed-citation>Other paper.</mixed-citation></ref></ref-list>
</back></article>"""


def test_companion_sections_keep_allowed_non_methods_text_only():
    sections, skipped = c.extract_companion_sections(FULL)
    assert list(sections) == ["Results", "Discussion", "Data Availability", "Appendix: Training details"]
    assert "Subgroups" in sections["Results"] and "Hospital B" in sections["Results"]
    joined = " ".join(sections.values())
    assert "We split data" not in joined and "Abstract" not in joined and "Other paper" not in joined
    reasons = {s["title"]: s["reason"] for s in skipped}
    assert set(reasons) == {"Introduction", "Conclusions", "Funding", "Supplementary Material"}
    assert "characters" in reasons["Supplementary Material"]


def test_companion_record_loads_with_the_runner_scope_rules(tmp_path):
    from study_audit.scope import load_same_paper_sections
    row = {"pmid": "1", "pmcid": "PMC9", "license": "cc by"}
    rec = c.companion_record(row, FULL, "Materials and Methods\nWe split data 80/20.")
    assert rec["provenance"]["methods_file_matches_jats"] is True
    assert c.companion_record(row, FULL, "hand-edited")["provenance"]["methods_file_matches_jats"] is False
    path = tmp_path / "x_same_paper.json"
    path.write_text(json.dumps(rec))
    loaded = load_same_paper_sections(path, "PMID:1", "https://pmc.ncbi.nlm.nih.gov/articles/PMC9/")
    assert list(loaded) == list(rec["sections"])


def test_full_text_marks_methods_and_drops_abstract_references_and_admin_sections():
    text = c.extract_full_text(FULL)
    assert "## [METHODS] Materials and Methods" in text and "We split data 80/20." in text
    assert "## Introduction" in text and "### Subgroups" in text and "## Supplement > Appendix" not in text
    assert "## Supplement > Training details" in text and "## Supplement > Data Availability" in text
    for gone in ("Abstract with", "Other paper", "FFFF", "Click here"):
        assert gone not in text


def test_largest_remainder_is_proportional_and_sums_to_total():
    q = c.largest_remainder({"a": 27, "b": 14, "c": 10}, 30)
    assert sum(q.values()) == 30 and q == {"a": 16, "b": 8, "c": 6}
    with pytest.raises(ValueError):
        c.largest_remainder({"a": 2}, 3)


def test_assign_round2_skips_round1_papers_and_uses_every_eligible_paper():
    rows = screened("alpha", 6) + screened("beta", 3) + screened("beta", 2, eligible="no")
    out, quota = c.assign_round2(rows, config=CONFIG, seed=7, holdout_total=4, exclude_pmids={"alpha0"})
    assert out == c.assign_round2(rows, config=CONFIG, seed=7, holdout_total=4, exclude_pmids={"alpha0"})[0]
    assert "alpha0" not in {r["pmid"] for r in out} and len(out) == 8
    assert quota == {"alpha": 3, "beta": 1, "manual_s": 0}
    assert sum(r["set"] == "holdout2" for r in out) == 4
    assert all(r["paper_key"].startswith(("h2_", "d2_")) for r in out)
