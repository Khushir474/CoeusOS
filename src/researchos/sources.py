"""Source checking: fetch every cited link and find the passage that best matches each claim."""
import asyncio
import re

from . import inputs

WORD = re.compile(r"[a-z0-9][a-z0-9.%$-]+")
STOP = set("the a an and or of to in on for with by is are was were be as at that this it from its "
           "their they has have had not but than more most can will which who what when".split())


def keywords(s):
    return {w for w in WORD.findall(s.lower()) if w not in STOP and len(w) > 2}


def best_excerpt(claim, text, width=700):
    """Window of `text` sharing the most keywords with `claim` (cheap, no model call)."""
    if not text:
        return "", 0.0
    kw = keywords(claim)
    if not kw:
        return text[:width], 0.0
    step = width // 2
    best, best_score = text[:width], 0.0
    for i in range(0, max(1, len(text) - step), step):
        win = text[i:i + width]
        score = len(kw & keywords(win)) / len(kw)
        if score > best_score:
            best, best_score = win, score
    return best.strip(), round(best_score, 2)


async def fetch_all(urls, limit):
    urls = list(dict.fromkeys(urls))[:limit]
    async with inputs.client() as c:
        sem = asyncio.Semaphore(8)

        async def one(u):
            async with sem:
                return await inputs.fetch_page(c, u)
        return {r["url"]: r for r in await asyncio.gather(*(one(u) for u in urls))}
