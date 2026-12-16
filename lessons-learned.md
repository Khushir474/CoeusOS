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
- 2026-12-16: ChatGPT shows Cloudflare "Verify you are human" on every run in Playwright-launched Chrome (automation flags), even with a fresh login. `Browser.context()` now starts plain Chrome with `--remote-debugging-port` and attaches via `connect_over_cdp`.
- 2026-12-16: meta.ai keeps a hidden `textarea` ahead of the real (contenteditable) input; pick the ask box with `.filter(visible=True).first`, not `.first`.
- 2026-12-16: Meta AI (meta.ai) ≠ Muse. Muse is Meta's personal agent app (Mac/mobile/WhatsApp) with memory and access to the user's Messages/Calendar/Notes; Meta's pages don't say what model meta.ai runs.
- 2026-12-16: Muse.app has no API, CLI, prompt deeplink, local chat DB or Accessibility text. Drive it with CGEvent clicks (System Events `click at` is ignored) + clipboard paste, read it with `screencapture -l <windowid>` + Vision OCR. It hides its window whenever it isn't frontmost. Its "+" for new side chats only shows on hover; scroll-wheel CGEvents didn't move its chat (long answers lose their start).
- 2026-12-16: Some ChatGPT plans show ads under answers; whole-page text extraction picks them up and rotating ads can stop the page from ever "settling". Fix needs ChatGPT's reply-bubble selector (`[data-message-author-role='assistant']` matched 0 elements). After ~8 automated ChatGPT visits in 20 min, chatgpt.com stopped loading (goto timeout): keep browser testing low-volume.
- 2026-12-16: ChatGPT's composer has a "Think" button; its label shows up as answer text. Stripped as page chrome; wait also refuses "Thinking…"-only answers and a visible Stop button.
