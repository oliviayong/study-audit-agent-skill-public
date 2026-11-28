# Product scope and workflow

## What triggers it?
- The user identifies one or a **few** papers and asks whether the methodology is trustworthy or specifically questions validation, internal/external testing, data independence, leakage, thresholds, bias, or methodological limitations.
- Pronouns referring to a paper clearly selected earlier in the conversation are supported in the **integration design**, not proven in the standalone Python CLI.
- Routine summarization, "find papers", general definitions and broad cross-paper literature reviews should not activate Study Audit.

## Workflow

```mermaid
flowchart TD
    U[User names one or a few papers and asks about methods] --> R{Methods-audit intent and identifiable papers?}
    R -->|No| NORMAL[Host agent's normal answer / clarify]
    R -->|Yes| LOOP[For each explicitly named paper, independently]
    LOOP --> ID[Lock PMID/DOI and provenance]
    ID --> M[Retrieve THIS paper's Methods only]
    M --> A[LLM audit to v0.2 schema]
    A --> G{Specific criteria unresolved?}
    G -->|Yes| SAME[Retrieve relevant sections of THIS paper only]
    SAME --> A2[Re-audit using Methods + permitted sections]
    G -->|No| SCHEMA[Pydantic and literal quote-to-section checks]
    A2 --> SCHEMA
    SCHEMA --> J[Mandatory Quote-only + same-section Context Judge]
    J --> Q[Evidence Quality Gate]
    Q --> OUT[Per-paper audit, evidence, uncertainty and review flags]
    OUT --> LOOPEND[Optionally compare outcomes after independent paper audits]
```

The diagram describes the full workflow when the Skill runs inside a host agent with a paper-retrieval tool. The standalone CLI in this repository starts at user-supplied Methods text; it does not retrieve papers itself.

## Non-negotiable paper boundary
**One paper at a time; no other-publication evidence.** If the user specifies three papers, perform three independent audits. Papers B and C cannot be used to fill gaps in Paper A. Existing literature-search functions should not be used to discover extra evidence papers. Related publication citations inside a target article do not authorize reading those publications.

## Conditional supplement rules
Start with Methods. Read other same-paper sections *only* when a specific criterion remains unresolved. Data/Datasets, Study Population, Experimental Setup, Supplement and Appendix may carry methodological facts. Results may confirm what was evaluated, **not** independent controls not described; Discussion can convey authors' own limitations. Cite original section names.

## Known limitation
The v0.2.1 gap detector uses first-pass structured labels. An overconfident incorrect judgment may not trigger fallback. The quote/context judge runs **after** fallback and does not automatically repair an unsupported quotation. These are disclosed limitations, not implemented fixes.
