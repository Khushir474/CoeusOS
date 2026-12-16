"""ResearchOS command line.

  researchos            start the app (http://127.0.0.1:8765, or the next free port) and open it
  researchos login      open the tool's Chrome window to log into ChatGPT / Perplexity / Meta AI once (Muse: see README)
  researchos check      ping every model with a one-line question, report pass/fail + seconds
  researchos run "question" [--models claude,chatgpt] [--depth 2] [--mode research|solve] [--report]
                        run the whole pipeline without the UI (failed models are skipped)
"""
import argparse
import asyncio
import sys
import webbrowser

PORT = 8765


def free_port(start=PORT):
    import socket
    for port in range(start, start + 20):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise SystemExit("no free port in 8765-8784")


def main() -> None:
    ap = argparse.ArgumentParser(prog="researchos")
    ap.add_argument("cmd", nargs="?", default="serve", choices=["serve", "login", "check", "run"])
    ap.add_argument("question", nargs="?")
    ap.add_argument("--models", default="claude,chatgpt")
    ap.add_argument("--depth", type=int, default=2)
    ap.add_argument("--mode", default="research", choices=["research", "solve"])
    ap.add_argument("--outdir", default="")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    if a.cmd == "serve":
        import uvicorn
        port = free_port()
        print(f"ResearchOS → http://127.0.0.1:{port}")
        webbrowser.open(f"http://127.0.0.1:{port}")
        uvicorn.run("researchos.server:app", host="127.0.0.1", port=port, log_level="warning")
    elif a.cmd == "login":
        asyncio.run(_login())
    elif a.cmd == "check":
        sys.exit(asyncio.run(_check()))
    else:
        if not a.question:
            ap.error("run needs a question")
        sys.exit(asyncio.run(_run(a)))


async def _login():
    # Plain Chrome, not Playwright: Google sign-in refuses automation-flagged browsers
    # ("This browser or app may not be secure"). Same profile, so runs reuse these logins.
    import subprocess
    from .models import CHROME, PROFILE, SITE
    PROFILE.mkdir(parents=True, exist_ok=True)
    print("Log into each tab (and finish any one-time prompts). Quit Chrome (Cmd+Q) when done.")
    subprocess.run([CHROME, f"--user-data-dir={PROFILE}", "--no-first-run",
                    *(s["home"] for s in SITE.values())])


async def _check():
    from .models import MODELS, Browser, ask, available
    q = "Reply with just the word OK."

    async def one(m):
        if not available(m):
            return m, "FAIL", None, "not set up (see README: Setup)"
        try:
            r = await ask(m, q, search=False, timeout=180)
            return m, "pass", r["secs"], r["text"].strip()[:60]
        except Exception as e:
            return m, "FAIL", None, str(e)[:160]
    res = await asyncio.gather(*(one(m) for m in MODELS))
    await Browser.close()
    for m, ok, secs, note in res:
        print(f"{m:11} {ok:5} {secs or '':>6}  {note}")
    return 0 if all(r[1] == "pass" for r in res) else 1


async def _run(a):
    from . import pipeline, report
    from .models import Browser
    pipeline.PASTE_WAIT = 0  # headless: a failed model is skipped immediately
    run = await pipeline.create(a.question, a.mode, a.depth, a.models.split(","), a.outdir, [], [])
    print("run:", run.dir, "| judge:", run.state["judge"])
    if run.state["status"] == "brief_ready":
        await pipeline.execute(run)
    if a.report and run.state["status"] == "done":
        await report.generate(run)
    await Browser.close()
    print("status:", run.state["status"], run.state.get("error", ""))
    return 0 if run.state["status"] == "done" else 1
