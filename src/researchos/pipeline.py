"""One research run = one folder. Steps: brief → fan-out → matrix → source check → peer review → verdict.
Every step appends to run.log.jsonl and rewrites state.json, so a run can always be inspected by hand.
"""
import asyncio
import datetime as dt
import json
import pathlib
import random
import re
import secrets
import time

from . import prompts, sources
from .inputs import clip, file_text, client, fetch_page
from .models import JUDGES, MODELS, STATE, ModelError, ask, available, parse_json

SETTINGS = STATE / "settings.json"
INDEX = STATE / "runs.json"
DEFAULT_OUT = pathlib.Path.home() / "Documents" / "ResearchOS"
SOURCE_LIMIT = {1: 0, 2: 15, 3: 40, 4: 60}
CONFIRM_LIMIT = {1: 0, 2: 6, 3: 12, 4: 20}  # unconfirmed claims the judge looks up a source for
WORDS = {1: 200, 2: 300, 3: 450, 4: 600}  # answer length budget by depth
PASTE_WAIT = 1800  # seconds a failed model waits for Retry / Paste / Skip before it is skipped


def load_json(p, default):
    try:
        return json.loads(pathlib.Path(p).read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(p, data):
    p = pathlib.Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str))
    tmp.replace(p)


def settings():
    return {"outdir": str(DEFAULT_OUT), "models": ["claude", "chatgpt", "gemini", "perplexity"],
            "depth": 2, "mode": "research", "judge_idx": 0, **load_json(SETTINGS, {})}


def update_settings(**kw):
    s = settings()
    s.update(kw)
    save_json(SETTINGS, s)
    return s


QUOTA = re.compile(r"quota|RESOURCE_EXHAUSTED|usage limit|rate limit", re.I)
RESETS = re.compile(r"[Rr]esets in (?:(\d+)h)?(?:(\d+)m)?")


def note_quota(m, err):
    """A used-up plan allowance: remember until when, so judge picking skips the model (never silent)."""
    if not QUOTA.search(err):
        return False
    h = RESETS.search(err)
    secs = (int(h[1] or 0) * 3600 + int(h[2] or 0) * 60) if h and (h[1] or h[2]) else 3600
    update_settings(quota={**settings().get("quota", {}), m: time.time() + secs})
    return True


def out_of_quota(m):
    return settings().get("quota", {}).get(m, 0) > time.time()


def pick_judge(ticked):
    """Round-robin over CLI judges, preferring ones the user ticked; persisted across runs."""
    ok = [m for m in JUDGES if available(m) and not out_of_quota(m)]
    pool = [m for m in ok if m in ticked] or ok
    if not pool:
        raise ModelError("no judge available: install the claude CLI or Antigravity CLI (agy, for Gemini)")
    s = settings()
    judge = pool[s["judge_idx"] % len(pool)]
    update_settings(judge_idx=s["judge_idx"] + 1)
    return judge


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:48] or "run"


class Run:
    live = {}  # id -> Run, for runs created in this server process

    def __init__(self, folder):
        self.dir = pathlib.Path(folder)
        self.id = self.dir.name
        self.state = load_json(self.dir / "state.json", {})
        self.pending = {}  # model -> Future resolved by retry / paste / skip

    # ---- persistence ----
    def save(self):
        save_json(self.dir / "state.json", self.state)

    def log(self, event, **kw):
        rec = {"t": dt.datetime.now().isoformat(timespec="seconds"), "event": event, **kw}
        with open(self.dir / "run.log.jsonl", "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        self.state.setdefault("events", []).append(rec)
        self.state["events"] = self.state["events"][-300:]
        self.save()

    def set(self, **kw):
        self.state.update(kw)
        self.save()

    def model(self, m, **kw):
        self.state["models"][m].update(kw)
        self.save()

    def phase(self, text, typical=None):
        """What is happening right now, for the progress line (not logged: the events log covers steps)."""
        self.set(phase={"text": text, "typical": typical, "since": time.time()})

    def tagged(self, text):
        st = self.state
        return f"[ResearchOS project {st.get('tag', '?')} · {st.get('title') or st['question'][:60]}]\n\n{text}"

    async def ask_in_thread(self, m, prompt, search, timeout):
        """One chat per model per project: the first call opens it, later calls continue it."""
        threads = self.state.setdefault("threads", {})
        r = await ask(m, self.tagged(prompt), search=search, timeout=timeout,
                      thread=threads.get(m), keep=True)
        if r.get("thread") and threads.get(m) != r["thread"]:
            threads[m] = r["thread"]
            self.log("thread", model=m, thread=r["thread"])
        return r

    def write(self, name, text):
        p = self.dir / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    @classmethod
    def get(cls, run_id):
        if run_id in cls.live:
            return cls.live[run_id]
        for r in load_json(INDEX, []):
            if r["id"] == run_id and pathlib.Path(r["dir"]).exists():
                return cls(r["dir"])
        return None

    # ---- judge calls ----
    async def judge_json(self, step, prompt, search=False):
        """Call the run's judge; on failure try the other judge and record the switch (never silent)."""
        order = [self.state["judge"]] + [j for j in JUDGES if j != self.state["judge"] and available(j)
                                         and not out_of_quota(j)]
        last_err = None
        for j in order:
            for attempt in (1, 2):
                t = time.monotonic()
                try:
                    r = await ask(j, prompt, search=search, timeout=900)
                    data = parse_json(r["text"])
                    if data is None:
                        raise ModelError("reply was not valid JSON")
                    self.log("judge_step", step=step, model=j, secs=round(time.monotonic() - t, 1),
                             usage=r.get("usage"))
                    if j != self.state["judge"]:
                        self.state.setdefault("judge_switches", []).append(
                            {"step": step, "from": self.state["judge"], "to": j, "reason": str(last_err)})
                        self.log("judge_switched", step=step, to=j, reason=str(last_err))
                    return data
                except ModelError as e:
                    last_err = e
                    self.log("judge_step_failed", step=step, model=j, attempt=attempt, error=str(e))
                    if note_quota(j, str(e)):
                        break  # retrying a used-up allowance only wastes time
        raise ModelError(f"{step} failed on every judge: {last_err}")


def new_tag():
    """Project ID shown at the top of every chat this run opens on every platform."""
    return "ROS-" + "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(4))


# ---------- create + brief ----------

async def create(question, mode, depth, models, outdir, links, files):
    models = [m for m in models if m in MODELS]
    if len(models) < 2:
        raise ValueError("tick at least 2 models")
    outdir = pathlib.Path(outdir or DEFAULT_OUT).expanduser()
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M")
    folder = outdir / f"{stamp}_{slug(question)}"
    n = 2
    while folder.exists():
        folder = outdir / f"{stamp}_{slug(question)}-{n}"
        n += 1
    (folder / "inputs").mkdir(parents=True)
    run = Run(folder)
    Run.live[run.id] = run
    run.state = {"id": run.id, "dir": str(folder), "question": question, "mode": mode, "depth": depth,
                 "status": "briefing", "created": dt.datetime.now().isoformat(timespec="seconds"),
                 "judge": pick_judge(models), "models": {m: {"status": "queued"} for m in models},
                 "links_in": links, "files_in": [f[0] for f in files],
                 "tag": new_tag(), "threads": {}}
    run.save()
    idx = [r for r in load_json(INDEX, []) if r["id"] != run.id]
    save_json(INDEX, [{"id": run.id, "dir": str(folder), "question": question,
                       "created": run.state["created"]}] + idx)
    update_settings(outdir=str(outdir), models=models, depth=depth, mode=mode)
    run.log("run_created", models=models, depth=depth, mode=mode, judge=run.state["judge"])

    # materials: files + links, as text
    parts = []
    for name, data in files:
        p = folder / "inputs" / pathlib.Path(name).name
        p.write_bytes(data)
        try:
            t = file_text(p)
            if t:
                parts.append(f"## File: {p.name}\n{clip(t)}")
            run.log("input_file", name=p.name, chars=len(t))
        except Exception as e:
            run.log("input_file_failed", name=p.name, error=str(e))
    if links:
        async with client() as c:
            pages = await asyncio.gather(*(fetch_page(c, u) for u in links))
        for pg in pages:
            run.log("input_link", url=pg["url"], status=pg["status"], chars=len(pg["text"]))
            if pg["text"]:
                parts.append(f"## Link: {pg['url']}\n{clip(pg['text'])}")
    run.write("inputs/materials.md", "\n\n".join(parts))

    try:
        b = await run.judge_json("brief", prompts.brief(question, mode, depth, "\n\n".join(parts)))
    except ModelError as e:
        run.set(status="failed", error=str(e))
        run.log("run_failed", step="brief", error=str(e))
        return run
    run.set(brief=b, title=b.get("title") or question[:60], status="brief_ready")
    return run


# ---------- main pipeline ----------

async def execute(run, brief=None):
    st = run.state
    if brief:
        st["brief"] = brief
    run.set(status="researching")
    run.phase(f"Waiting for {len(st['models'])} models to research independently", "2–5 min")
    materials = (run.dir / "inputs" / "materials.md").read_text()
    depth, mode = st["depth"], st["mode"]
    prompt = prompts.research(st["brief"], mode, clip(materials, 30000), depth)
    run.write("prompt.txt", prompt)
    try:
        await _execute(run, prompt)
    except Exception as e:  # any failure is logged and shown, never swallowed
        run.set(status="failed", phase=None, error=f"{type(e).__name__}: {e}")
        run.log("run_failed", error=f"{type(e).__name__}: {e}")


async def _answer(run, m, prompt):
    timeout = 1500 if run.state["depth"] >= 4 else 600
    while True:
        run.model(m, status="running", started=time.time())
        run.log("model_started", model=m, route=MODELS[m]["route"])
        try:
            r = await run.ask_in_thread(m, prompt, search=True, timeout=timeout)
            run.model(m, status="done", secs=r["secs"], route=r["route"], usage=r.get("usage"))
            ms = run.state["models"].values()
            left = sum(x["status"] in ("queued", "running") for x in ms)
            if left and run.state["status"] == "researching":
                run.phase(f"{len(ms) - left} of {len(ms)} models answered; waiting for the rest", "a few min")
            run.log("model_done", model=m, secs=r["secs"], chars=len(r["text"]), links=len(r["links"]))
            return r
        except Exception as e:
            run.model(m, status="failed", error=str(e))
            run.log("model_failed", model=m, error=str(e))
            note_quota(m, str(e))
            fut = asyncio.get_running_loop().create_future()
            run.pending[m] = fut
            try:
                action, payload = await asyncio.wait_for(fut, PASTE_WAIT)
            except asyncio.TimeoutError:
                action, payload = "skip", None
            run.pending.pop(m, None)
            if action == "retry":
                continue
            if action == "paste" and payload and payload.strip():
                from .models import _merge_links
                run.model(m, status="done", route="paste")
                run.log("model_pasted", model=m, chars=len(payload))
                return {"text": payload, "links": _merge_links([], payload), "route": "paste"}
            run.model(m, status="skipped")
            run.log("model_skipped", model=m)
            return None


async def _execute(run, prompt):
    st = run.state
    models = list(st["models"])
    results = await asyncio.gather(*(_answer(run, m, prompt) for m in models))
    got = {m: r for m, r in zip(models, results) if r}
    real = await sources.unwrap_redirects([r["text"] for r in got.values()] + [l["url"] for r in got.values() for l in r["links"]])
    if real:
        run.log("redirects_unwrapped", count=len(real))
        for r in got.values():
            for fake, url in real.items():
                r["text"] = r["text"].replace(fake, url)
            r["links"] = [{**l, "url": real.get(l["url"], l["url"])} for l in r["links"]]
    for m, r in got.items():
        run.write(f"raw/{m}.md", r["text"])
        save_json(run.dir / f"raw/{m}.links.json", r["links"])
    if len(got) < 1:
        raise ModelError("no model produced an answer")

    # anonymise: random letters so the judge can't infer authors from order
    order = list(got)
    random.shuffle(order)
    labels = {chr(65 + i): m for i, m in enumerate(order)}
    st["labels"] = labels
    run.set(status="comparing")
    answers = "\n\n".join(f"=== Response {L} ===\n{prompts.data_block(clip(got[m]['text'], 25000))}"
                          for L, m in labels.items())

    run.phase(f"{_name(st['judge'])} is pulling out and comparing every claim", "about 1 min")
    mx = await run.judge_json("matrix", prompts.matrix(st["brief"], st["mode"], answers))
    claims = mx.get("claims", [])
    save_json(run.dir / "claims.json", mx)

    # source list: every URL any model cited, with who cited it
    to_model = labels
    cited = {}
    for m, r in got.items():
        for l in r["links"]:
            cited.setdefault(_norm(l["url"]), {"url": l["url"], "cited_by": set()})["cited_by"].add(m)
    for c in claims:
        for u in c.get("sources", []):
            e = cited.setdefault(_norm(u), {"url": u, "cited_by": set()})
            e["cited_by"].update(to_model[L] for L in c.get("made_by", []) if L in to_model)

    run.set(status="checking")
    limit = SOURCE_LIMIT[st["depth"]]
    # check claim-backing URLs first (claims more models made first), then the rest
    claims.sort(key=lambda c: -len(c.get("made_by", [])))
    claim_urls = [u for c in claims for u in c.get("sources", [])]
    ranked = list(dict.fromkeys(claim_urls + [e["url"] for e in cited.values()]))
    pages = await _check_pages(run, ranked[:limit]) if limit else {}

    # claims no fetched page backs: the judge searches for a source, then we fetch + check it ourselves
    weak = [c for c in claims if not any(pages.get(u, {}).get("status") == "ok" for u in c.get("sources", []))]
    weak = weak[:CONFIRM_LIMIT[st["depth"]]]
    if weak:
        run.phase(f"{_name(st['judge'])} is searching for sources for {len(weak)} unconfirmed claims", "1–3 min")
        try:
            found = await run.judge_json("confirm", prompts.confirm(st["brief"], weak), search=True)
        except ModelError as e:
            found = {}
            run.log("confirm_failed", error=str(e))
        by_id = {c["id"]: c for c in claims}
        new = []
        for r in found.get("results", []):
            u, c = (r.get("url") or "").strip(), by_id.get(r.get("id"))
            if c and u.startswith("http") and u not in c.setdefault("sources", []):
                c["sources"].append(u)
                cited.setdefault(_norm(u), {"url": u, "cited_by": set(), "found_by_check": True})
                new.append(u)
        run.log("confirm_done", asked=len(weak), found=len(new))
        if new:
            pages.update(await _check_pages(run, [u for u in dict.fromkeys(new) if u not in pages]))
        save_json(run.dir / "claims.json", mx)
    run.log("sources_fetched", checked=len(pages), ok=sum(p["status"] == "ok" for p in pages.values()),
            via_chrome=sum(p.get("via") == "chrome" for p in pages.values()), total_cited=len(cited))

    items = []
    for c in claims:
        for u in c.get("sources", []):
            pg = pages.get(u)
            if pg and pg["status"] == "ok":
                ex, score = sources.best_excerpt(c["text"], pg["text"])
                items.append({"key": f"{c['id']}|{u}", "claim": c["text"], "excerpt": ex})
    support = {}
    if items:
        run.phase(f"{_name(st['judge'])} is checking {len(items)} claim–page pairs", "under a minute")
        try:
            v = await run.judge_json("verify", prompts.verify(items[:80]))
            support = {r["key"]: r["verdict"] for r in v.get("results", []) if "key" in r}
        except ModelError as e:
            run.log("verify_failed", error=str(e))

    src = []
    for i, (k, e) in enumerate(sorted(cited.items(), key=lambda kv: (kv[1]["url"] not in claim_urls, kv[0])), 1):
        pg = pages.get(e["url"]) or {}
        verdicts = [vv for kk, vv in support.items() if kk.split("|", 1)[1] == e["url"]]
        src.append({"n": i, "url": e["url"], "cited_by": sorted(e["cited_by"]),
                    "fetch": pg.get("status", "not_checked"), "title": pg.get("title"),
                    "publisher": pg.get("publisher"), "date": pg.get("date"),
                    "support": verdicts, "via": pg.get("via"), "found_by_check": e.get("found_by_check", False)})
    save_json(run.dir / "sources.json", src)
    src_text = "\n".join(
        f"[{s['n']}] {s['url']} | check: {check_label(s)}"
        f" | cited by responses: {','.join(L for L, m in labels.items() if m in s['cited_by'])}" for s in src)

    reviews_text, ranking = "", {}
    if st["depth"] >= 3:
        run.set(status="reviewing")
        run.phase("Models are reviewing each other's anonymous answers", "1–3 min")
        reviewers = [m for m in got if MODELS[m]["judge"]]
        revs = await asyncio.gather(*(_review(run, m, answers) for m in reviewers))
        positions = {}
        for m, txt in zip(reviewers, revs):
            if not txt:
                continue
            run.write(f"review/{m}.md", txt)
            reviews_text += f"\n=== Reviewer {reviewers.index(m) + 1} ===\n{clip(txt, 6000)}\n"
            # the reviewer reviews in its own chat, so it can spot its own answer: drop that vote
            own = [L for L, mm in labels.items() if mm == m]
            for pos, L in enumerate([L for L in parse_ranking(txt) if L not in own], 1):
                positions.setdefault(L, []).append(pos)
        ranking = {L: round(sum(p) / len(p), 2) for L, p in positions.items()}
        st["peer_ranking"] = {labels[L]: v for L, v in ranking.items() if L in labels}

    run.set(status="judging")
    run.phase(f"{_name(st['judge'])} is weighing the evidence and writing the answer", "1–2 min")
    v = await run.judge_json("verdict", prompts.verdict(st["brief"], st["mode"], answers, claims, src_text,
                                                        reviews_text, WORDS[st["depth"]]))
    save_json(run.dir / "verdict.json", v)
    run.write("verdict.md", v.get("answer_md", ""))
    run.set(status="done", phase=None, finished=dt.datetime.now().isoformat(timespec="seconds"))
    run.log("run_done")


async def _review(run, m, answers):
    try:
        r = await run.ask_in_thread(m, prompts.peer_review(run.state["brief"], answers), search=False, timeout=600)
        run.log("review_done", model=m, secs=r["secs"])
        return r["text"]
    except ModelError as e:
        run.log("review_failed", model=m, error=str(e))
        return None


def parse_ranking(text):
    part = text.split("FINAL RANKING:")[-1] if "FINAL RANKING:" in text else text
    seen = []
    for L in re.findall(r"Response ([A-Z])\b", part):
        if L not in seen:
            seen.append(L)
    return seen


CHECK_WORDS = {"supports": "page confirms the claim", "partial": "page partly confirms the claim",
               "contradicts": "page contradicts the claim", "not_found": "page loaded but doesn't mention the claim"}
FETCH_WORDS = {"not_checked": "not checked (over this depth's limit)", "http_error": "site blocked our checker",
               "unreachable": "site unreachable", "ok": "page loaded"}


def check_label(s):
    """One plain-language line per source; shared by the judge prompt, the UI and the report."""
    if s.get("support"):
        out = "; ".join(dict.fromkeys(CHECK_WORDS.get(v, v) for v in s["support"]))
    else:
        out = FETCH_WORDS.get(s.get("fetch"), s.get("fetch") or "not checked")
    return out + (" (opened in Chrome)" if s.get("via") == "chrome" else "")


def _name(m):
    return MODELS[m]["name"]


async def _check_pages(run, urls):
    """Plain fetch first; pages that are blocked or drawn by scripts get a second try in real Chrome."""
    if not urls:
        return {}
    run.phase(f"Checking {len(urls)} cited pages", "under a minute")
    pages = await sources.fetch_all(urls, lambda n, t: run.phase(f"Checking cited pages: {n} of {t}", "under a minute"))
    retry = [u for u, pg in pages.items() if sources.needs_browser(pg)]
    if retry:
        run.phase(f"Re-checking {len(retry)} blocked pages in Chrome", "about a minute")
        try:
            again = await sources.browser_fetch(retry, lambda n, t: run.phase(
                f"Re-checking blocked pages in Chrome: {n} of {t}", "about a minute"))
            for u, pg in again.items():  # keep the Chrome copy only if it got more text
                if pg["status"] == "ok" and len(pg["text"]) > len(pages[u].get("text") or ""):
                    pages[u] = pg
        except Exception as e:
            run.log("chrome_recheck_failed", error=str(e))
    return pages


def _norm(u):
    return u.rstrip("/").replace("http://", "https://").replace("://www.", "://")


async def followup(run, question):
    st = run.state
    v = load_json(run.dir / "verdict.json", {})
    prompt = prompts.followup(st["brief"], v.get("answer_md", ""), question)
    j = st["judge"]
    try:
        r = await run.ask_in_thread(j, prompt, search=True, timeout=600)
        ans = r["text"]
    except ModelError as e:
        ans = f"Follow-up failed on {MODELS[j]['name']}: {e}"
    st.setdefault("followups", []).append({"q": question, "a": ans, "by": j})
    run.save()
    run.log("followup", model=j, q=question)
    return ans
