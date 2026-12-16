"""Sign-off → consulting-style report: one self-contained report.html plus report.pdf."""
import datetime as dt
import json
import pathlib
import re

import jinja2
import markdown as md

from .pipeline import check_label
from . import prompts
from .models import MODELS
from .pipeline import load_json, save_json

TEMPLATES = pathlib.Path(__file__).parent / "templates"
env = jinja2.Environment(loader=jinja2.FileSystemLoader(TEMPLATES), autoescape=True)


CITE_RUN = re.compile(r"(?:\[\d+\](?:\s*,\s*)?)+")


def cite_links(html, sources):
    """[3][7] → one superscript group; each number links to the source list and shows its title +
    check result on hover."""
    by_n = {s["n"]: s for s in sources}

    def one(n):
        s = by_n[n]
        tip = f"{s.get('title') or s.get('url', '')} — {check_label(s)}".replace('"', "&quot;")
        return f'<a class="cite" href="#ref-{n}" title="{tip}">{n}</a>'

    def group(m):
        ns = [int(x) for x in re.findall(r"\d+", m[0])]
        if not all(n in by_n for n in ns):
            return m[0]
        return "<sup>" + ",".join(one(n) for n in dict.fromkeys(ns)) + "</sup>" + (" " if m[0].endswith(" ") else "")
    return CITE_RUN.sub(group, html)


def to_html(text, sources):
    # Model text is untrusted: escape raw HTML before Markdown, and drop javascript: links.
    safe = _fix_lists((text or "").replace("&", "&amp;").replace("<", "&lt;"))
    html = md.markdown(safe, extensions=["tables"])
    html = re.sub(r'href="\s*javascript:[^"]*"', 'href="#"', html, flags=re.I)
    return cite_links(html, sources)


LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")


def _fix_lists(text):
    """Models often start a list right under a sentence; Markdown needs a blank line first."""
    out = []
    for ln in text.splitlines():
        if LIST_ITEM.match(ln) and out and out[-1].strip() and not LIST_ITEM.match(out[-1]):
            out.append("")
        out.append(ln)
    return "\n".join(out)


def cited_numbers(rep):
    return {int(n) for n in re.findall(r"\[(\d+)\]", json.dumps(rep))} | {
        int(n) for sec in rep.get("sections", []) for n in ((sec.get("exhibit") or {}).get("source_refs") or [])
        if str(n).isdigit()}


async def generate(run):
    st = run.state
    v = load_json(run.dir / "verdict.json", {})
    src = load_json(run.dir / "sources.json", [])
    src_text = "\n".join(f"[{s['n']}] {s.get('title') or ''} {s['url']} (fetched: {s['fetch']})" for s in src)
    run.phase(f"{MODELS[st['judge']]['name']} is writing the report", "1–2 min")
    rep = await run.judge_json("report", prompts.report(st["brief"], st["mode"], v, src_text))
    save_json(run.dir / "report.json", rep)
    return await render(run, rep)


async def render(run, rep):
    """Build report.html + report.pdf from the saved report.json (no model call)."""
    st = run.state
    v = load_json(run.dir / "verdict.json", {})
    src = load_json(run.dir / "sources.json", [])

    labels = st.get("labels", {})
    name = lambda m: MODELS[m]["name"]
    for s in src:
        s["cited_by_names"] = [name(m) for m in s["cited_by"]]
        ok = [x for x in s["support"] if x in ("supports", "partial")]
        s["check"] = ("supports claim ✓" if "supports" in s["support"] else "partly supports"
                      if ok else "doesn't support claim ✗" if s["support"] else
                      "page loads" if s["fetch"] == "ok" else
                      "not checked" if s["fetch"] == "not_checked" else "unreachable ✗")
    sections = [{**sec, "html": to_html(sec.get("body_md"), src)} for sec in rep.get("sections", [])]
    dis = [{**d, "positions": [{**p, "who": ", ".join(name(labels[L]) for L in p.get("labels", []) if L in labels)}
                               for p in d.get("positions", [])]} for d in v.get("disagreements", [])]
    scores = [{**s, "who": name(labels[s["label"]])} for s in v.get("scores", []) if s.get("label") in labels]
    dm = v.get("decision_matrix")
    if dm:
        for o in dm.get("options", []):
            o["who"] = ", ".join(name(labels[L]) for L in o.get("from", []) if L in labels)

    used = cited_numbers(rep) | cited_numbers(v)
    others = len(src) - len([s for s in src if s["n"] in used])
    src = [s for s in src if s["n"] in used]
    html = env.get_template("report.html").render(others=others,
        r=rep, v=v, st=st, sections=sections, sources=src, disagreements=dis, scores=scores, dm=dm,
        md=lambda t: to_html(t, src), judge=name(st["judge"]),
        switches=st.get("judge_switches", []), names={m: name(m) for m in st["models"]},
        models=[{"name": name(m), **info} for m, info in st["models"].items()],
        date=dt.date.today().strftime("%B %-d, %Y"), css=(TEMPLATES / "report.css").read_text())
    out = run.dir / "report.html"
    out.write_text(html)
    pdf = run.dir / "report.pdf"
    run.phase("Laying out the PDF", "a few seconds")
    await _pdf(out, pdf)
    run.set(phase=None)
    run.set(report={"html": str(out), "pdf": str(pdf),
                    "generated": dt.datetime.now().isoformat(timespec="seconds")})
    run.log("report_done", html=str(out), pdf=str(pdf))
    return out


async def _pdf(html_path, pdf_path):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(channel="chrome")  # the user's installed Chrome; no extra download
        page = await b.new_page()
        await page.goto(html_path.as_uri(), wait_until="networkidle")
        await page.pdf(path=str(pdf_path), format="A4", print_background=True,
                       margin={"top": "18mm", "bottom": "18mm", "left": "16mm", "right": "16mm"},
                       display_header_footer=True, header_template="<span></span>",
                       footer_template='<div style="font-size:8px;width:100%;text-align:center;color:#777">'
                                       '<span class="pageNumber"></span> / <span class="totalPages"></span></div>')
        await b.close()
