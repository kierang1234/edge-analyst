"""Every email uses one layout (1 Dec 2026): bullet points and a 'How to read this email' key with the terms it uses."""
from quantscreen.notify.layout import GLOSSARY, key_html, md_html, page, section


def test_key_lists_terms_and_always_paper():
    k = key_html(["R", "win_rate"])
    assert "How to read this email" in k and GLOSSARY["R"][:20] in k and "Paper only" in k
    assert "Turnaround Tuesday" not in k


def test_page_and_sections_are_bullets():
    h = page("T", ["one"], [section("S", ["a", "", "b"])], ["R"])
    assert h.count("<li") == 1 + 2 + 2  # summary, two section items (the empty one dropped), R + paper in the key
    assert "not personal financial advice" in h


def test_markdown_report_to_bullets():
    h = md_html("# Head\n- x\n\n| A | B |\n|---|---|\n| 1 | 2 |")
    assert "Head" in h and "<li" in h and "<b>A</b>: 1" in h and "<table" not in h
