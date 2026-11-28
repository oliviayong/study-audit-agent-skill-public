# Pilot gold — rubric v0.4 (facts)

The same five pilot papers as `gold/pilot_v03/`, stored as **facts** (`AuditFactsV4`) rather than labels. Labels are derived with the same code the pipeline uses (`schema_v4.derive_audit`), so a rule change re-derives every gold label automatically. `tests/test_schema_v4.py` pins the derived labels to the adjudicated decisions (A1–A6, B1, C1–C6 in `docs/pilot/adjudication_log.md`).

| Paper | Derived `validation_type` | Derived threshold (status / source / role) |
|---|---|---|
| Gulshan 2016 | `internal_and_external` | reported / development_data / deployable_rule |
| Weng 2017 | `internal_validation` | insufficient_evidence / unclear / comparison_operating_point |
| Esteva 2017 | `internal_validation` | not_applicable (threshold-free) |
| Zech 2018 | `internal_and_external` | reported / final_validation_data / comparison_operating_point |
| Rajkomar 2018 | `internal_validation` | reported / development_data / deployable_rule (A6) |

- **Development split only.** These papers shaped the rubric; scores on them are not generalization estimates and they never enter the holdout set.
- **`label_evidence_location`** records where each field's decisive evidence is (`methods`, `supplement`, `main_text`). The comparison report separates "answerable from Methods" accuracy from overall accuracy.
- **Quotes:** verbatim for CC BY papers (Weng, Zech, Rajkomar); paraphrases with section locators for Gulshan (publisher copyright) and Esteva (author manuscript). Paper text is never stored here.
- Rajkomar differs from `pilot_v03` by decision A6. `pilot_v03` is kept unchanged as the v0.3 baseline gold.
