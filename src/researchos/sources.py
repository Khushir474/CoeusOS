"""Source checking: fetch every cited link and find the passage that best matches each claim."""
import asyncio
import re

from . import inputs

WORD = re.compile(r"[a-z0-9][a-z0-9.%$-]+")
STOP = set("the a an and or of to in on for with by is are was were be as at that this it from its "
           "their they has have had not but than more most can will which who what when".split())


def keywords(s):
    return {w for w in WORD.findall(s.lower()) if w not in STOP and len(w) > 2}


def best_excerpt(claim, text, width=700, keep=2):
    """The `keep` non-overlapping windows of `text` sharing the most keywords with `claim`, in page
    order (cheap, no model call). A price and its product name often sit in different windows."""
    if not text:
        return "", 0.0
    kw = keywords(claim)
    if not kw:
        return text[:width], 0.0
    step = width // 2
    wins = sorted(((len(kw & keywords(text[i:i + width])) / len(kw), i)
                   for i in range(0, max(1, len(text) - step), step)), reverse=True)
    chosen = []
    for score, i in wins:
        if len(chosen) == keep:
            break
        if all(abs(i - j) >= width for _, j in chosen):
            chosen.append((score, i))
    chosen.sort(key=lambda x: x[1])
    return " … ".join(text[i:i + width].strip() for _, i in chosen), round(chosen[0][0] if chosen else 0, 2)


REDIRECT = re.compile(r"https://vertexaisearch\.cloud\.google\.com/grounding-api-redirect/[A-Za-z0-9_\-]+")


async def unwrap_redirects(texts):
    """Gemini cites opaque Google redirect links; swap each for the page it points to (one request each,
    redirect not followed). Returns {redirect: real URL} for those that resolved."""
    found = list(dict.fromkeys(u for t in texts for u in REDIRECT.findall(t)))
    if not found:
        return {}
    async with inputs.client() as c:
        sem = asyncio.Semaphore(8)

        async def one(u):
            async with sem:
                try:
                    r = await c.get(u, follow_redirects=False, timeout=15)
                    return u, r.headers.get("location")
                except Exception:
                    return u, None
        return {u: loc for u, loc in await asyncio.gather(*(one(u) for u in found)) if loc and loc.startswith("http")}


async def fetch_all(urls, on_done=None):
    urls = list(dict.fromkeys(urls))
    done = 0
    async with inputs.client() as c:
        sem = asyncio.Semaphore(8)

        async def one(u):
            nonlocal done
            async with sem:
                r = await inputs.fetch_page(c, u)
            done += 1
            if on_done:
                on_done(done, len(urls))
            return r
        return {r["url"]: r for r in await asyncio.gather(*(one(u) for u in urls))}


def needs_browser(pg):
    """Blocked, errored, or so little text that the content is probably drawn by scripts (shop prices)."""
    return pg["status"] != "ok" or len(pg.get("text") or "") < 1500


async def browser_fetch(urls, on_done=None):
    """Re-open pages in the tool's real Chrome window: renders scripts, gets past most bot blocks.
    Raises ModelError if the browser can't start (e.g. the login window is still open)."""
    from .models import Browser
    ctx = await Browser.context()
    sem, done = asyncio.Semaphore(3), 0

    async def one(u):
        nonlocal done
        async with sem:
            page = await ctx.new_page()
            try:
                await page.goto(u, wait_until="domcontentloaded", timeout=30000)
                await page.wait_for_timeout(3000)  # let prices and other script-drawn content appear
                rec = inputs.page_record(u, page.url, await page.content(), await page.inner_text("body"))
                rec["via"] = "chrome"
            except Exception as e:
                rec = {"url": u, "status": "unreachable", "error": type(e).__name__, "text": "", "via": "chrome"}
            finally:
                await page.close()
        done += 1
        if on_done:
            on_done(done, len(urls))
        return rec
    return {r["url"]: r for r in await asyncio.gather(*(one(u) for u in urls))}
