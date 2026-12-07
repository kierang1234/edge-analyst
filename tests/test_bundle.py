"""The site's one-file script bundle (app/server.py _bundled): our scripts share one global scope, so a top-level name defined in two
files would break the whole bundle (const/let) or silently pick one (function). None may repeat."""
import re
from collections import defaultdict
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"
TOP = re.compile(r"^(?:async function|function|const|let|class|var) ([A-Za-z_$][\w$]*)", re.M)


def _scripts():
    html = (STATIC / "index.html").read_text()
    return re.findall(r'<script src="/static/([a-z0-9_-]+\.js)"></script>', html)


def _top_level(src: str) -> set:
    # files wrapped in an IIFE keep their names private
    code = re.sub(r"^\s*//[^\n]*$", "", src, flags=re.M).lstrip()
    code = re.sub(r'^"use strict";\s*', "", code)
    if re.match(r"\(\s*(?:\(\)\s*=>|function\s*\(\))", code):
        return set()
    return set(TOP.findall(src))


def test_no_top_level_name_twice():
    seen = defaultdict(list)
    for name in _scripts():
        for n in _top_level((STATIC / name).read_text()):
            seen[n].append(name)
    dup = {k: v for k, v in seen.items() if len(v) > 1}
    assert not dup, f"defined in more than one script: {dup}"


def test_bundle_replaces_the_scripts():
    from app import server
    assert server._BUNDLE and b"---- cockpit.js ----" in server._BUNDLE
    assert '<script src="/bundle.js?v=' in server._INDEX
    assert not re.search(r'<script src="/static/[a-z0-9_-]+\.js\?v=', server._INDEX)
    assert "/static/vendor/lightweight-charts" in server._INDEX  # the libraries stay separate (cached a year)
