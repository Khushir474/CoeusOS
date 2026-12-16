import re
"""Small self-checks for the parsing and safety logic (no model calls)."""
from researchos import pipeline
from researchos.models import _after_prompt, _merge_links, parse_json
from researchos.report import to_html
from researchos.sources import best_excerpt


def test_parse_json_with_prose_fences_and_escaped_quotes():
    text = 'Sure!\n```json\n{"a": "say \\"hi\\" {x}", "b": [1, {"c": 2}]}\n```\nDone.'
    assert parse_json(text) == {"a": 'say "hi" {x}', "b": [1, {"c": 2}]}
    assert parse_json("no json here") is None


def test_parse_ranking_takes_final_section_and_dedupes():
    txt = "Response B is weak. Response A great.\nFINAL RANKING:\n1. Response C\n2. Response A\n3. Response C\n4. Response B"
    assert pipeline.parse_ranking(txt) == ["C", "A", "B"]


def test_after_prompt_strips_echo():
    prompt = "Brief...\nCite sources inline and end with a Sources section."
    page = "Nav stuff\nBrief...\nCite sources inline and end with a Sources section.\nThe answer is 42."
    assert _after_prompt(page, prompt) == "The answer is 42."
    assert _after_prompt("Landing page, birthday prompt", prompt) is None


def test_merge_links_drops_tracking_and_site_links():
    links = _merge_links([], "See https://python.org/x?utm_source=chatgpt.com and https://chatgpt.com/c/1.")
    assert [l["url"] for l in links] == ["https://python.org/x"]


def test_to_html_escapes_untrusted_html_and_js_links():
    h = to_html('<script>alert(1)</script> [click](javascript:alert(1)) fact [1] [9]', [{"n": 1}])
    assert "<script>" not in h and "javascript:" not in h
    assert 'href="#ref-1"' in h and "[9]" in h


def test_best_excerpt_finds_matching_window():
    text = "x " * 800 + "Supabase pricing starts at 25 dollars per month for Pro. " + "y " * 800
    ex, score = best_excerpt("Supabase Pro pricing is 25 dollars per month", text)
    assert "Supabase pricing" in ex and score > 0.5


def test_judge_rotates(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "SETTINGS", tmp_path / "s.json")
    monkeypatch.setattr(pipeline, "available", lambda m: True)
    picks = [pipeline.pick_judge(["claude", "gemini", "chatgpt"]) for _ in range(4)]
    assert picks == ["claude", "gemini", "claude", "gemini"]


def test_lists_render_after_sentence():
    h = to_html("Evidence.\n- one\n- two", [])
    assert "<li>one</li>" in h


def test_project_tag_and_prefix():
    from researchos.pipeline import Run, new_tag
    t = new_tag()
    assert re.fullmatch(r"ROS-[A-Z2-9]{4}", t)
    r = Run.__new__(Run)
    r.state = {"tag": t, "title": "CRM pick", "question": "q"}
    assert r.tagged("hello").startswith(f"[ResearchOS project {t} · CRM pick]\n\nhello")


def test_busy_placeholder():
    from researchos.models import BUSY
    assert BUSY.match("Think") and BUSY.match("Thinking…") and BUSY.match("Searching the web")
    assert not BUSY.match("PELICAN-42") and not BUSY.match("Thinking about pricing, the best CRM is X because " + "y" * 80)


def test_muse_view_and_answer():
    from researchos.models import _muse_answer, _muse_view
    rect = (0, 0, 1200, 800)
    L = lambda t, cy, left=480: {"text": t, "left": left, "right": left + 10 * len(t), "cy": cy}
    main = [L("Cosmo", 80, 690), L("Earlier personal message", 300), L("+ Message", 756, 463)]
    assert _muse_view(main, rect)[0] == "main"  # never type here
    new = [L("New side chat", 31, 560), L("+ Message", 756, 700)]
    assert _muse_view(new, rect)[0] == "new"
    side = [L("= Research title", 31, 217), L("Cosmo", 80, 690), L("9:06 AM", 560, 690),
            L("What is the capital of", 600, 900), L("France? Answer briefly.", 620, 900),
            L("Paris is the capital.", 670, 380), L("...", 700, 380), L("=", 760, 100),
            L("Message in Research title", 756, 374)]
    view, chat, box = _muse_view(side, rect)
    assert (view, chat) == ("side", "Research title") and box["text"].startswith("Message in")
    found, ans = _muse_answer(side, rect, "What is the capital of France? Answer briefly.")
    assert found and ans == ["Paris is the capital."]


def test_quota_noted_and_skipped(tmp_path, monkeypatch):
    from researchos import pipeline
    monkeypatch.setattr(pipeline, "SETTINGS", tmp_path / "s.json", raising=False)
    store = {}
    monkeypatch.setattr(pipeline, "settings", lambda: {"judge_idx": 0, **store})
    monkeypatch.setattr(pipeline, "update_settings", lambda **kw: store.update(kw))
    assert not pipeline.note_quota("gemini", "exit 1: timeout")
    assert pipeline.note_quota("gemini", "RESOURCE_EXHAUSTED (code 429): Individual quota reached. Resets in 165h17m31s.")
    assert pipeline.out_of_quota("gemini") and not pipeline.out_of_quota("claude")
    monkeypatch.setattr(pipeline, "available", lambda m: True)
    assert pipeline.pick_judge(["claude", "gemini"]) == "claude"
