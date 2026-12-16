# CoeusOS (working name: ResearchOS)

Ask one question (or describe one idea). Claude, ChatGPT, Gemini, Perplexity, Meta AI and Muse work on it
independently; a rotating judge compares them, checks their sources, and writes one answer. Sign off and
get a consulting-style report (HTML + PDF). Runs on subscriptions you already have — $0 extra.

## Setup (once)

```bash
uv sync
curl -fsSL https://antigravity.google/cli/install.sh | bash && ~/.local/bin/agy   # Gemini: sign in with Google, then quit
uv run researchos login                      # Chrome window: log into ChatGPT, Perplexity, Meta AI (Google sign-in OK); quit Chrome (Cmd+Q)
uv run researchos check                      # every model should say "pass"
```

**Muse** (Meta's personal AI agent) runs through its Mac app, not the web. Download it from
https://ai.meta.com/muse/download/, install it to `/Applications/Muse.app` and log in. Then in Muse,
open a side chat for ResearchOS (Side chats › +); ResearchOS asks its questions there and never in
your main chat. Give the terminal you run ResearchOS from **Accessibility** and **Screen Recording**
permission (System Settings › Privacy & Security). While Muse answers, its window comes to the front
(Muse hides itself when it isn't); ResearchOS switches back to your app when Muse is done.

Claude uses the `claude` CLI (Claude Code) logged into your Claude plan. ChatGPT, Perplexity and Meta AI
run in a visible Chrome window with its own profile in `~/.researchos/browser/`.

## Use

```bash
uv run researchos        # opens http://127.0.0.1:8765
```

Headless: `uv run researchos run "question" --models claude,gemini --depth 2 --report`

Every run is a folder in your chosen output directory (default `~/Documents/ResearchOS`): brief, raw
answers, claims, sources, verdict, report, and `run.log.jsonl` (every step, timing and error).

## Tests

`uv run pytest -q`
