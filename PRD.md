# ResearchOS — PRD (MVP)

Status: **Sprint 1 built (branch `spike-adapters`)** · Last updated: 2026-12-15
Working name: ResearchOS (rename anytime). Location: `~/Projects/ResearchOS`.
Long-term vision and later-sprint backlog: `docs/VISION.md`.

---

## 1. What this is, in one paragraph

A local web page where you type **one idea or question**, attach files or paste links, tick
which AIs to use (Claude, ChatGPT, Gemini, Perplexity, Muse), pick a depth on a slider, and they
work on it **independently**. A judge (a different model each run, always named) compares them,
finds where they agree, disagree or made things up, checks their sources, and hands you one
answer with a recommendation. You read it in a Perplexity-style screen, ask follow-ups, then
press **Sign off** and **Report** to get a polished, shareable consulting-style document saved to
the folder you chose. **Costs $0 beyond the subscriptions you already have.**

## 2. Problem, user, success

**Problem.** Asking 5 AIs the same thing by hand means 5 tabs, 5 long answers, no idea which
claims are true, and an hour of copy-paste to merge them into something you can act on.

**User.** You, alone, for now. Reports may later go to investors/teammates, so the report must
stand on its own.

**Two kinds of question, one pipeline:**

| Mode | You ask | You get |
|---|---|---|
| **Research** | "What's true about X?" ("Best CRMs for indie insurance brokers") | Verified findings, where models disagree, recommendation |
| **Solve** | "What's the best way to do X?" ("How should I launch a referral program for my small business?") | Several independently-designed solutions, critiqued against each other, scored on your criteria, merged into one best plan |

Why one pipeline: both are "many independent drafts → cross-examine → judge → synthesize".
Only the prompts and the report template differ, so Solve costs almost nothing extra to build.

**Success = all of these true:**
1. One question in, one decision-ready answer out, with no manual copy-paste in the normal case.
2. Every key claim shows **which AI(s) said it** and links a source that was checked.
3. Disagreements are shown, not hidden or averaged away.
4. One model failing never kills the run; the run says which one failed and why.
5. The report reads like a short consulting deck in document form: answer first, no fluff, and
   it states **which model judged**.
6. **No new money spent.** Every model runs on a subscription or free tier you already have.
   The depth slider controls how much of your plans' usage limits a run eats.

**Explicitly NOT doing (MVP):** user accounts, cloud hosting, a database server, paid APIs (kept
only as an off-by-default option), a rich in-app document editor, a desktop app wrapper,
scheduled research, multi-round debate, OCR of scanned PDFs, AI-generated images.

## 3. How we reach each AI — at $0 extra

What costs what:
- **Official CLI** on your login: uses your plan's normal usage limits. **$0 extra.** Most stable.
- **Scripted browser** (a script drives the website you're logged into, in a browser window the
  tool owns): also uses only your plan's normal limits. **$0 extra, no extra tokens.** Breaks
  when the site changes its layout; see risks.
- **AI-driven browser** (an AI reads screenshots and clicks): burns tokens every step. **Never.**
- **Paid API**: money per call. **Off by default.**

| Model | Your access | MVP route | Extra $ | Web search |
|---|---|---|---|---|
| Claude | Claude subscription | `claude -p` CLI (WebSearch + WebFetch tools) | $0 | yes |
| ChatGPT | ChatGPT plan | Scripted browser on chatgpt.com (Codex CLI refuses GPT models on this plan — see §16) | $0 | yes |
| Gemini | Google account (free) | Antigravity CLI `agy -p` (Gemini CLI dropped personal accounts 2026-06-18), Google login, free weekly quota | $0 | yes (built-in search) |
| Perplexity | Perplexity subscription | Scripted browser: opens `perplexity.ai/search?q=…` in the tool's logged-in window, waits, reads answer + source list | $0 | yes, native |
| Meta AI | meta.ai, free | Scripted browser on meta.ai | $0 | as meta.ai provides |
| Muse (Meta) | Muse Mac app, free | Keyboard/mouse events into the app, OCR (macOS Vision) of its window out; one dedicated side chat | $0 | as Muse provides |

Why this split: Claude and Gemini have official CLIs that run on your login, so they get the stable
route. ChatGPT (plan can't use Codex), Perplexity and Meta AI have no usable $0 CLI, so they get
the browser route.

**Safety net — "Paste mode".** If a browser adapter breaks (site redesign, captcha, logged out),
the run doesn't fail: that model's card shows **Open & copy** → the tool copies the brief to your
clipboard and opens the site; you paste the answer back into the card. 30 seconds of your time,
still $0, run continues. This is also how any future model with no automation gets in.

**Optional, off by default:** Perplexity Sonar API / Meta Model API adapters, for when you'd
rather pay cents than babysit a browser. Each needs a key and has a per-run $ cap.

## 4. How a run works (the pipeline)

```
You: idea/question + files + links + ticked models + depth + mode
        │
 1. Brief      one cheap call turns your input into a precise brief:
               goal, scope, your decision criteria, what "done" looks like.
               You can edit it before the expensive part runs.
        │
 2. Fan-out    same brief → every ticked model, in parallel. Each works blind
               (never sees the others). Each must cite sources.
        │
 3. Extract    each answer → atomic claims (Research) or solution proposals
               with assumptions/risks (Solve), as JSON, tagged with its model.
        │
 4. Cross-     (depth ≥ 3; llm-council pattern) answers relabelled "Response
    review     A/B/C…" so nobody knows whose is whose; each CLI model critiques
               the others' claims and ends with a strict FINAL RANKING list,
               averaged into each model's rank.
        │
 5. Check      every cited link is fetched: does it load, and does the page
    sources    actually say what the claim says?  (depth ≥ 2)
        │
 6. Judge      this run's judge builds the matrix (agree / disagree / unique /
               unsupported), scores each model, and writes the answer +
               recommendation + "what would change this" + open questions.
        │
 7. You        read it, ask follow-ups, exclude a model or claim, then Sign off.
        │
 8. Report     press Report → consulting-style HTML + PDF in your folder.
```

**Why blind:** a model shown another's answer tends to agree with it, or favour its own style.

**Judge = rotating (provisional; final choice deferred).**
- Pool: the CLI models you ticked (Claude, Gemini; ChatGPT left the pool when it moved to browser). Browser models can't be judges:
  the judge needs a very long prompt and strict JSON output, which web chat boxes handle badly.
- Rotation: round-robin across runs (stored in `settings.json`), skipping any model that failed
  this run. You can override the judge per run from a dropdown.
- The judge sees only anonymous labels, never model names, so it can't favour itself.
- **Always disclosed:** the Answer screen header and the report's cover and method appendix both
  say "Judged by: Gemini (rotating judge)". The same is written to `brief.json` and the log.
- Steps 1 and 3 (brief, extraction) run on the judge model too, to keep one run's housekeeping on
  one plan's limits.

**Solve mode** swaps steps 3–6 prompts: extract proposals, critique feasibility/cost/risk,
score on your criteria (decision matrix), then merge the best parts into one plan with a
pre-mortem ("it's a year later and this failed — why?").

## 5. Model picker and depth slider (usage control)

**Model picker:** a row of toggle chips on the Ask screen, one per model, each showing its status
(connected / not logged in / paste mode). Tick or untick any. Your last selection is remembered.
At least 2 must be ticked (one model gives nothing to compare). A model that isn't connected
can't be ticked and links to its one-step setup.

**Depth slider:** sets defaults; your ticks always win.

| Level | Default models | Cross-review | Source check | Searches/model | Rough time |
|---|---|---|---|---|---|
| 1 Quick | Claude + Perplexity | no | no | few | ~2 min |
| 2 Standard | all connected | no | top 10 links | normal | ~5 min |
| 3 Deep | all connected | yes | all links | more | ~10 min |
| 4 Max | all, deep-research modes where available | yes + 1 dispute round | all links | max | 20+ min |

Times are guesses tuned in Sprint 1. Before a run, the page shows "≈ N model calls" per plan, so
you can see what it costs your usage limits. Nothing is shown in fake dollars.

## 6. Screens (Perplexity-style)

Layout borrowed from Perplexity (centred ask box, answer-first, sources as chips). Visual
tokens from the ElevenLabs design system (`npx getdesign@latest add elevenlabs`), per your
standing rule.

1. **Ask** — one big centred box. Under it: 📎 attach, paste links, Research/Solve toggle,
   **model chips**, depth slider with "≈ N calls", output folder (remembered). Left rail: past runs.
2. **Run** — a card per model: queued / searching / done / failed / needs paste, with retry and
   Open & copy. Elapsed time. No fake percentage bars.
3. **Answer** — header: question, models used, **"Judged by: X"**. Tabs: **Answer** (synthesis;
   each claim carries small model badges, e.g. `Claude · Perplexity`, and numbered source chips) ·
   **Compare** (side-by-side raw answers) · **Matrix** (claims × models, coloured agree/disagree/
   unique/unsupported; click a claim → its source quote) · **Sources** · **Log**. Follow-up box at
   the bottom. Buttons: exclude model, **Sign off**.
4. **Report** — appears after Sign off; generates, previews, and saves.

## 7. The report (what "great" looks like)

Format to match: a McKinsey/BCG-style written brief, not a chatbot dump.

- **Answer first** (Pyramid Principle): page 1 = the recommendation in 3 sentences + 3–5
  supporting points + confidence level.
- **Action titles**: every section heading is a full-sentence takeaway ("Vendor A wins on
  price but lacks AMS integrations"), not a label ("Pricing").
- **MECE sections**, each: claim → evidence → so-what.
- **Exhibits**: comparison tables, a decision matrix (Solve), simple charts where numbers exist;
  each exhibit titled with its takeaway and sourced underneath.
- **Images only when they prove something**: e.g. a product screenshot or a cited page's chart,
  pulled from sources and credited. No decorative stock images.
- **Concrete examples** for every abstract point.
- **Honesty section**: where models disagreed, what's unverified, what would change the answer.
- **Citations**: numbered, clickable. Each one shows **which AI(s) produced it**, plus publisher,
  date and check result. Example:
  `[4] "Commercial lines CRM pricing", Agency Mgmt Weekly, 2026-10-02 — cited by Perplexity, Gemini · checked ✓`
- **Judge disclosure**: cover line "Judged by Gemini (rotating)"; method appendix lists models
  used, which failed, depth, date, and judge.
- Length: as short as the content allows; target ≤ 6 pages at depth 2.
- Output: one self-contained `report.html` (opens anywhere, shareable as a file) + `report.pdf`.

## 8. Inputs

- Files: PDF, DOCX, TXT, MD, CSV, XLSX, PNG/JPG. Text is extracted locally and put in the brief;
  images go to models that accept images. Max ~20 MB total in MVP. Browser models get the text
  only (pasted), capped to what their input box accepts; overflow is noted in the log.
- Links: pasted URLs are fetched once, readable text extracted, included as "user sources".
- **Safety:** file and web content is data, never instructions. Prompts wrap it in clearly
  marked blocks and tell every model to ignore instructions found inside.
- Privacy: your files go only to the models you ticked; the Ask screen says so.

## 9. Tech stack (and why)

| Piece | Choice | Why |
|---|---|---|
| Backend | Python 3.12 + FastAPI, run with `uv` | Async (calls 5 models at once), `uv` = one-command setup |
| Frontend | Plain HTML/CSS/JS served by FastAPI; page polls run state every 2 s | No build step; polling survives page reloads, simpler than SSE |
| CLI models | `asyncio` subprocess: `claude`, `agy` (Gemini), with a minimal environment | Official, run on your logins; minimal env keeps your personal agent hooks/styles out of answers |
| Browser models | Playwright driving your installed Google Chrome with a **persistent profile** in `~/.researchos/browser/` | You log into ChatGPT, Perplexity and meta.ai once in that window; it stays logged in. Same Chrome prints the PDF, so no extra browser download |
| Storage | **One folder per run**, plain files (JSON/Markdown/JSONL log) | Nothing to install; every run is readable and deletable by hand |
| File parsing | `pypdf`, `python-docx`, `openpyxl` | Small, standard |
| Link reading | `httpx` + `trafilatura` | Reliable article-text extraction |
| Report | Jinja2 HTML template → PDF via Playwright | Same file is the shareable HTML and the PDF |

Run folder layout (inside your chosen output folder):
```
2026-12-15_crm-for-brokers/
  brief.json        inputs/          raw/claude.md  raw/perplexity.md  ...
  claims.json       review/          sources.json   verdict.md
  report.html       report.pdf       run.log.jsonl
```

## 10. Architecture

```mermaid
flowchart LR
  UI[Browser page<br/>Ask · Run · Answer · Report] -- HTTP + SSE --> API[FastAPI on localhost]
  API --> P[Pipeline<br/>brief → fan-out → extract → review → check → judge]
  P --> C1[claude CLI]
  P --> C2[codex CLI]
  P --> C3[agy CLI - Gemini]
  P --> B[Playwright, persistent profile]
  B --> B1[perplexity.ai]
  B --> B2[meta.ai]
  P -. fallback .-> M[Paste mode<br/>you paste the answer]
  P --> V[Source checker<br/>httpx + trafilatura]
  P --> R[Report renderer<br/>Jinja2 → HTML → PDF]
  P --> F[(Run folder<br/>JSON · MD · log)]
  R --> F
```

Every adapter has the same tiny contract: `ask(prompt, files, search: bool) → {text, citations,
usage, error}`. CLI, browser, paste and API adapters all implement it, so switching a model's
route is a setting, not a rewrite.

## 11. Setup you need (one time)

| Step | For | Status |
|---|---|---|
| Claude Code logged in | Claude | installed; login not yet checked |
| Antigravity CLI installer (`~/.local/bin/agy`), then `agy` → sign in with Google | Gemini | installed ✅; logged in ✅; tested with web search ✅ |
| Google Chrome | browser models + PDF | installed ✅ |
| `uv run researchos login`: log into ChatGPT, Perplexity and Meta AI (finish Meta's birthday prompt) once | ChatGPT, Perplexity, Muse | pending |

Then: `uv run researchos` → browser opens. A model that isn't set up shows "not connected" and
can't be ticked; the run works with the rest. No API keys needed.

## 12. Logging & verification

- Every step writes one JSON line to `run.log.jsonl`: step, model, route (cli/browser/paste),
  start/end, error text. The Log tab shows it. Failures are never swallowed.
- **Golden set** (`evals/golden.yaml`): 5 questions with known answers (incl. 1 trap question
  with a false premise). After any pipeline change, run them and check: right answer reached,
  trap premise flagged, ≥ 90 % of cited links checked, every citation names its AI, the judge is
  named, report renders + PDF exists.
- Adapter smoke test: `uv run researchos check` sends each connected model a 1-line question and
  reports pass/fail + latency. Run it first whenever something seems off; browser breakage shows
  up here before it ruins a run.

## 13. Build plan

**Sprint 1 — MVP (this PRD)**
- S1.0 Spike (1 day): prove each route headless with one real question: `claude -p` with web
  tools, `codex --search exec`, `gemini -p`, Perplexity via `?q=` URL in persistent profile,
  meta.ai via typing into its box. Record latency, output shape, whether sources come back.
  Go/no-go per model; a no-go model ships as Paste mode.
- S1.1 Adapters (CLI ×3, browser ×2, paste) + `check` command + run folder + log.
- S1.2 Pipeline steps 1–3, 5, 6 + rotating judge. Research mode.
- S1.3 Ask/Run/Answer screens with SSE, model chips, depth slider, model badges on claims.
- S1.4 Solve mode prompts + decision matrix; blind peer review + aggregate ranking (depth ≥ 3).
- S1.5 Sign off → Report (HTML + PDF) with per-citation AI attribution and judge disclosure;
  golden-set run.

**Sprint 2** — dispute round (depth 4), follow-up re-runs, deep-research modes via browser
(ChatGPT Deep Research, Perplexity Deep Research, Gemini Deep Research), optional paid-API adapters.
**Sprint 3** — run library search, compare a run with an older one, report themes, DOCX export.
Further backlog: `docs/VISION.md`.

## 14. Risks

| Risk | Mitigation |
|---|---|
| **Browser automation may break a site's terms of service; worst case an account warning or suspension** | Your own account, low volume (one query per run, no parallel tabs per site), visible window, no captcha-solving or detection evasion. If a site objects, switch that model to Paste mode or the paid API. You accept this risk by enabling a browser adapter (off until you tick it in setup) |
| Site redesign breaks a browser adapter | `check` catches it; Paste mode keeps runs working; selectors kept in one file per site |
| CLI output format changes | Pin versions; adapter tests in `check` |
| Usage limits hit mid-run | Per-model failure isolation + retry; depth 1 uses 2 models; "≈ N calls" shown before run |
| Models invent citations | Source checker marks them ✗; judge down-weights unchecked claims |
| All models share one bad source | Matrix shows source overlap; judge told agreement ≠ truth |
| Judge favours its own answer | Judge sees anonymous labels only; rotation spreads any bias; judge named in output |
| Prompt injection via files/pages | Data-only wrapping + instruction to ignore embedded commands |

## 15. Prior art (checked 2026-12-15)

| Tool | What it does | Gap vs this PRD |
|---|---|---|
| Perplexity Model Council | 3 models in parallel, synthesis shows agree/disagree/unique | Max plan only; no source checking, files-to-report flow or Solve mode |
| karpathy/llm-council (OSS) | Local web app: fan-out → anonymous peer ranking → chairman answer | OpenRouter API only (pay per token); no web search, sources, files or report |
| Council AI, Anuma, usecouncil, CouncilMind | Paid web apps: many models side by side, moderator synthesis, some blind mode | Another subscription; cloud; chat output, not reports |
| Claude Code "AI Council" skills | Ask several models from Claude Code, synthesize | Terminal only; no UI, verification or report |

**llm-council decision (2026-12-15): augment, not replace, and no fork.** Read its code (812
backend lines, last commit 2025-11-22). It covers our steps 2, 4, 6 in simple form; it has none
of brief, search, files, claim extraction, source checking, Solve mode, logging or report.
- Borrow: Stage 2 pattern (anonymised "Response A/B/C" peer review ending in a strict
  `FINAL RANKING:` list, parsed and averaged into an aggregate rank) → our step 4 + model scorecard.
- Improve on it: reviewers critique claims and sources, not just rank whole answers; the judge
  also sees only anonymised labels (theirs sees model names); failures are logged, not
  `print`ed and dropped.
- Don't fork: repo has **no LICENSE file** (all rights reserved by default), unmaintained, and
  its chat-style React UI isn't our Perplexity-style flow. The idea is ~150 lines to rewrite.

Our differentiators: $0 on subscriptions you already have, fetches and checks every cited source,
per-citation AI attribution, takes files + links, Solve mode (decision matrix + pre-mortem),
sign-off → consulting report.

## 16. Decision log

- 2026-12-15 (spike): ChatGPT account's plan doesn't include Codex; Codex CLI refuses every GPT model on it
  (only an internal review model answers). ChatGPT moved to the browser route; judge pool is now Claude + Gemini.
- 2026-12-15 (spike): chatgpt.com answers via the browser even logged out; Perplexity needs login;
  meta.ai shows a one-time birthday prompt. `researchos login` handles all three once.
- 2026-12-15 (build): a browser answer only counts if our question appears on the page (prevents
  landing-page text being mistaken for an answer). Uses polling, not SSE.
- 2026-12-15 (build): report lists only sources it actually cites; the rest stay in `sources.json`.
- Deferred to Sprint 2: "exclude model" button on the Answer screen (re-judge without it), images
  pulled from sources into the report, dispute round, golden-set eval script (`evals/`).

- 2026-12-15: Local web page, not desktop app. Perplexity-style UI.
- 2026-12-16: **Evidence + progress.**
  - Live progress line under the step pills: what is happening now, elapsed time, typical duration (no fake %). Report generation shows the same line.
  - Source checks in two passes: plain fetch, then pages that are blocked or script-drawn (<1,500 chars) re-open in the tool's Chrome window. Depth 2 now checks 15 pages (was 10).
  - Gemini's Google redirect links (`vertexaisearch…/grounding-api-redirect/…`) are unwrapped to the real page before anything else, so they can be checked.
  - **Fact-check step:** up to 6/12/20 claims (depth 2/3/4) that no fetched page backs go to the judge with web search ("find the primary source"); we then fetch and verify those pages ourselves rather than trusting the model's quote. Sources found this way are badged "found by fact-check".
  - Verifier sees the two best-matching passages per page, not one.
  - **Confidence policy:** never inflated by prompt. It rates the evidence for the recommendation; the judge must name the single check that would raise it. Higher confidence comes from better evidence (above), not wording.
  - **Concise answers:** answer ≤ 200/300/450/600 words by depth (tables excluded); answer first; no restating, methodology, generic advice or disclaimers; every sentence carries a fact, number or decision. Report sections ≤ 120 words each, 3–5 sections.
  - **Tavily (not adopted yet):** free 1,000 credits/month, needs a sign-up + key. Would help as a page extractor and independent search for the fact-check step. Chrome re-check + CLI web search already cover both at $0 with no new account; revisit if blocked pages stay common.
- 2026-12-16: **Answer readability.** Citations are superscript groups (¹²³ → `<sup>1,2,3</sup>`), each linking to the source and showing its title + check result on hover; the recommendation is cited too. Claim status "unsupported" renamed **"unconfirmed"** (no source we could check backs it; not necessarily false), with a legend in the Matrix tab. Source checks are shown and sent to the judge in plain words, never as internal codes. Compare shows why a column is empty and marks the model that was also the judge. Verdict prompt asks for a 2-3 sentence bottom line, headings, bullets, ≤3-sentence paragraphs. An empty model answer counts as a failure.
- 2026-12-16: **One chat per AI per project.** Each run gets a project ID (`ROS-XXXX`). Every message sent to a platform starts with `[ResearchOS project ROS-XXXX · <title>]`, so chats are findable in each platform's history. The first research call opens one chat per model; peer review and follow-ups continue that same chat (Claude: `--session-id`/`--resume`; Gemini: agy `--conversation`; browser sites: the chat URL). Chat handles are saved in `state.json` → `threads`, shown in the UI ("Open this project's ChatGPT chat") and listed in the report's method section. Judge-only steps (brief, matrix, verify, verdict, report) stay throwaway calls and never open web chats. A reviewer can recognise its own answer in its own chat, so its vote on itself is dropped from the peer ranking. A new run = a new project = new chats; there is no reuse across projects.
- 2026-12-16: Gemini route moved from Gemini CLI to Antigravity CLI (`agy -p --output-format json --mode plan`): Google shut Gemini CLI for personal accounts. Still $0 (free weekly quota). `researchos login` opens plain Chrome because Google sign-in blocks automated Chrome.
- 2026-12-15: Models = Claude, ChatGPT, Gemini, Perplexity, Muse; user ticks which to use per run.
- 2026-12-16: Meta AI (meta.ai) and Muse are separate Meta products. Keep Meta AI (id `metaai`, browser) and add Muse (id `muse`) through `/Applications/Muse.app` (download: https://ai.meta.com/muse/download/). Muse questions go only into a side chat, never the main chat with the user's assistant.
- 2026-12-15: $0 extra is a hard requirement → CLIs + scripted browser + Paste mode; paid APIs
  optional, off by default.
- 2026-12-15: Judge rotates among CLI models for now and is always named; final judge choice deferred.
- 2026-12-15: Every citation names the AI(s) that produced it.
- 2026-12-15: llm-council: borrow the peer-review pattern, don't fork.

## 17. Open decisions

1. Name: keep "ResearchOS"?
2. Final judge policy (deferred by you; rotating until then).
3. OK to accept the browser-automation account risk for Perplexity and meta.ai (§14), or start
   those two in Paste mode only?
