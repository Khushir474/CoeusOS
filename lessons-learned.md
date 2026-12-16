# Lessons learned

- 2026-12-15: Perplexity Pro's bundled $5/mo API credit reportedly ended Feb 2026 — don't assume free API usage.
- 2026-12-15: `codex` web search flag is top-level: `codex --search exec ...`, not `codex exec --search`.
- 2026-12-15: karpathy/llm-council has no LICENSE file despite third-party sites saying MIT — reuse the pattern, not the code.
- 2026-12-15: ChatGPT plan + Codex CLI: every GPT model returns "not supported when using Codex with a ChatGPT account". Check plan before assuming Codex works.
- 2026-12-15: `claude -p` spawned from inside a Claude Code / c11 session inherits hooks + the user's CLAUDE.md style (caveman). Spawn CLIs with a minimal env (PATH/HOME/USER/LANG/TMPDIR) and `--setting-sources project`.
- 2026-12-15: `codex exec` hangs on "Reading additional input from stdin" unless stdin is closed (`< /dev/null`).
- 2026-12-15: macOS has no `timeout` command; use asyncio/wait_for or the tool's own timeout.
- 2026-12-15: Browser scrape false positive: a blocked submit (login/birthday modal) leaves landing-page text that looks like an answer. Only accept text after our own question's echo.
- 2026-12-15: Port 8765 is taken by another app on this Mac; server picks the next free port.
- 2026-12-15: Playwright's bundled headless Chromium isn't downloaded; use `channel="chrome"` (installed Chrome) for PDF too.
- 2026-12-16: Google sign-in blocks Playwright-launched Chrome ("This browser or app may not be secure"). `researchos login` now opens plain Chrome on the same profile; Playwright then launches with `ignore_default_args=["--use-mock-keychain"]`, otherwise cookies saved by plain Chrome don't decrypt (verified with a cookie round-trip test).
- 2026-12-16: Gemini CLI stopped serving personal Google accounts (2026-06-18; error "This client is no longer supported for Gemini Code Assist for individuals"). Replacement: Antigravity CLI `agy -p ... --output-format json --mode plan` — works from a subprocess (non-TTY), web search included (~100s for a cited lookup). Unauthenticated `agy -p` waits for an OAuth code paste: user must run `agy` interactively once.
