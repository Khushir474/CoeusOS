# ResearchOS — long-term vision (backlog, not MVP)

Source: a ChatGPT-drafted "PRD v1.0" the user pasted on 2026-12-15. Kept here as the north star;
`PRD.md` is what gets built. Items below move into PRD sprints only when chosen.

## Principles worth keeping forever
- Evidence over consensus: agreement between models ≠ truth.
- Independent research first; models don't see each other until review.
- Every material claim traceable to a source; accessible URL ≠ supporting URL.
- Never silently substitute a model; record every change.
- Surface uncertainty instead of fabricating certainty; never force unanimity.
- Uploaded files and web pages are untrusted data.

## Claim / evidence vocabulary
- Comparison: agreement, disagreement, unique, unsupported, contradiction, outdated, missing coverage.
- Evidence status: verified, supported, partially supported, conflicting, unsupported, unverifiable.
- Source hierarchy (context-dependent): primary/official → government/regulatory → peer-reviewed →
  reputable industry → established news → secondary commentary → forums/UGC.
- Provenance per source: URL, title, publisher, pub date, retrieval date, excerpt, claim IDs, status.

## Backlog (rough priority)
1. Multi-round debate (critique → rebuttal → adjudication).
2. Adaptive follow-up: detect weak/outdated findings, auto-create targeted re-research tasks, keep versions.
3. Research planner with per-model role assignments (e.g. Perplexity = source discovery).
4. Rich report editor (rewrite/regenerate sections, reorder, approve recommendations).
5. DOCX / XLSX / Markdown export; citation styles (APA, MLA, …); themes, logo, cover styles.
6. Research memory: searchable local knowledge base of past runs ("compare with last CRM research").
7. Scheduled research (monthly competitor pricing, regulatory monitoring).
8. Model benchmarking: which model is best at which research category, from run history.
9. Template library (market research, vendor eval, investment, technical review, literature review).
10. Custom agent workflows (assign models to roles, custom review criteria).
11. OCR for scanned PDFs/images; local vector retrieval for very large file sets.
12. Desktop packaging (Tauri) and OS-keychain secrets.
13. Pause/resume of in-flight runs; cost dashboards and history.

## Rejected for now (and why)
- Tauri + Python sidecar: packaging pain for a single-user local tool; a localhost page does the job.
- LangGraph: fixed pipeline doesn't need an agent framework.
- Vector DB: modern context windows hold typical file sets whole.
- SQLite: a folder per run is enough until search across runs is needed.
