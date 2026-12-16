"""Local web app. Binds to 127.0.0.1 only. The page polls GET /api/runs/{id} for live status."""
import asyncio
import json
import pathlib
import subprocess

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from . import pipeline, report
from .pipeline import check_label
from .report import cite_links, to_html
from .models import MODELS, available
from .pipeline import Run, load_json

STATIC = pathlib.Path(__file__).parent / "static"
app = FastAPI(title="ResearchOS")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
tasks = set()  # keep background tasks referenced so they aren't garbage-collected


def spawn(coro):
    t = asyncio.create_task(coro)
    tasks.add(t)
    t.add_done_callback(tasks.discard)


def get_run(run_id):
    run = Run.get(run_id)
    if not run:
        raise HTTPException(404, "run not found")
    return run


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/config")
def config():
    return {"models": [{"id": m, "name": v["name"], "route": v["route"], "judge": v["judge"],
                        "web": v["web"], "available": available(m),
                        "quota_until": pipeline.settings().get("quota", {}).get(m)} for m, v in MODELS.items()],
            "settings": pipeline.settings()}


@app.post("/api/pick-folder")
def pick_folder():
    """Native macOS folder picker."""
    r = subprocess.run(["osascript", "-e", 'POSIX path of (choose folder with prompt "Save runs and reports in…")'],
                       capture_output=True, text=True)
    return {"path": r.stdout.strip() or None}


@app.get("/api/runs")
def runs():
    out = []
    for r in load_json(pipeline.INDEX, [])[:50]:
        st = load_json(pathlib.Path(r["dir"]) / "state.json", None)
        if st:
            out.append({"id": r["id"], "title": st.get("title") or r["question"][:60],
                        "status": st.get("status"), "created": r["created"], "mode": st.get("mode")})
    return out


@app.post("/api/runs")
async def create_run(question: str = Form(...), mode: str = Form("research"), depth: int = Form(2),
                     models: str = Form(...), outdir: str = Form(""), links: str = Form(""),
                     files: list[UploadFile] = File(default=[])):
    if not question.strip():
        raise HTTPException(400, "question is empty")
    if mode not in ("research", "solve") or depth not in (1, 2, 3, 4):
        raise HTTPException(400, "bad mode or depth")
    blobs = [(f.filename, await f.read()) for f in files if f.filename]
    if sum(len(b) for _, b in blobs) > 25 * 2**20:
        raise HTTPException(400, "files over 25 MB in total")
    try:
        run = await pipeline.create(question.strip(), mode, depth, json.loads(models), outdir,
                                    [u.strip() for u in links.split() if u.startswith("http")], blobs)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return run.state


@app.get("/api/runs/{run_id}")
def run_state(run_id: str):
    run = get_run(run_id)
    st = dict(run.state)
    st["awaiting"] = list(run.pending)
    for name in ("claims.json", "sources.json", "verdict.json"):
        st[name.split(".")[0]] = load_json(run.dir / name, None)
    src = st["sources"] or []
    st["raw_html"] = {m: to_html((run.dir / f"raw/{m}.md").read_text(), [])
                      for m in st.get("models", {}) if (run.dir / f"raw/{m}.md").exists()}
    for x in src:
        x["check"] = check_label(x)
    st["verdict_html"] = to_html((st["verdict"] or {}).get("answer_md"), src)
    rec = (st["verdict"] or {}).get("recommendation")
    st["recommendation_html"] = cite_links(rec.replace("&", "&amp;").replace("<", "&lt;"), src) if rec else ""
    st["followups_html"] = [{**f, "a": to_html(f["a"], [])} for f in st.get("followups", [])]
    return st


@app.post("/api/runs/{run_id}/start")
async def start(run_id: str, body: dict):
    run = get_run(run_id)
    if run.state.get("status") != "brief_ready":
        raise HTTPException(409, f"run is {run.state.get('status')}")
    run.set(status="researching")
    spawn(pipeline.execute(run, body.get("brief")))
    return {"ok": True}


@app.get("/api/runs/{run_id}/prompt", response_class=PlainTextResponse)
def prompt(run_id: str):
    p = get_run(run_id).dir / "prompt.txt"
    return p.read_text() if p.exists() else ""


@app.post("/api/runs/{run_id}/models/{model}")
def model_action(run_id: str, model: str, body: dict):
    """Resolve a failed model: {"action": "retry" | "paste" | "skip", "text": "..."}"""
    run = get_run(run_id)
    fut = run.pending.get(model)
    if not fut or fut.done():
        raise HTTPException(409, "that model isn't waiting")
    if body.get("action") not in ("retry", "paste", "skip"):
        raise HTTPException(400, "bad action")
    fut.set_result((body["action"], body.get("text")))
    return {"ok": True}


@app.post("/api/runs/{run_id}/followup")
async def followup(run_id: str, body: dict):
    run = get_run(run_id)
    q = (body.get("q") or "").strip()
    if not q:
        raise HTTPException(400, "empty question")
    return {"a": await pipeline.followup(run, q)}


@app.post("/api/runs/{run_id}/report")
async def make_report(run_id: str):
    run = get_run(run_id)
    if run.state.get("status") != "done":
        raise HTTPException(409, "sign off once the run is done")
    run.set(signed_off=True, report_status="writing")
    try:
        await report.generate(run)
    except Exception as e:
        run.set(report_status="failed", report_error=str(e), phase=None)
        run.log("report_failed", error=f"{type(e).__name__}: {e}")
        raise HTTPException(500, f"report failed: {e}")
    run.set(report_status="done")
    return run.state["report"]


@app.get("/api/runs/{run_id}/report.html")
def report_html(run_id: str):
    p = get_run(run_id).dir / "report.html"
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p)


@app.get("/api/runs/{run_id}/report.pdf")
def report_pdf(run_id: str):
    p = get_run(run_id).dir / "report.pdf"
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p, filename=f"{run_id}.pdf")


@app.post("/api/runs/{run_id}/reveal")
def reveal(run_id: str):
    subprocess.run(["open", str(get_run(run_id).dir)])
    return {"ok": True}
