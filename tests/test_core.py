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
