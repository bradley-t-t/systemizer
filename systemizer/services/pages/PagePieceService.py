"""Cuts the index page into a small `index.html` and the pieces it loads, for a place that is published to file by file. Each piece's
name holds a mark of its words, so a changed piece is a new file: only those are published, and a page never loads half of an update."""
import hashlib
import json
import re

from systemizer.services.pages.SystemPageService import PAGES

INDEX = "index.html"
LOADER = PAGES / "pieces.html"
STYLE = re.compile(r"<style>\n(.*?)</style>\n", re.S)
MAIN = re.compile(r'(<main id="main">)\n(.*?)(</main>\n)', re.S)
# The page's own script is the last one. A setup may have added others before it.
SCRIPT = re.compile(r"<script>\n(\{\n(?:(?!</script>).)*)</script>\n(?=</body>)", re.S)
# The page's own text holds no such line inside a view, since every word of a system is escaped.
VIEW = re.compile(r'^(?=<section class="view)', re.M)
NAME = re.compile(r'data-view="([\w-]+)"')


def pieces(page):
    """The files of a page by name, `index.html` last."""
    out = {}

    def keep(stem, ending, words):
        name = f"pieces/{stem}.{hashlib.sha256(words.encode()).hexdigest()[:12]}.{ending}"
        out[name] = words
        return name

    views = []
    for number, words in enumerate(VIEW.split(MAIN.search(page)[2])):
        named = NAME.search(words) if words.startswith("<section") else None
        views.append(keep(named[1] if named else f"page-{number}", "txt", words))
    app = keep("app", "js", SCRIPT.search(page)[1])
    style = keep("style", "css", STYLE.search(page)[1])
    loader = LOADER.read_text(encoding="utf-8").replace("/*PIECES*/", json.dumps(views)).replace("/*APP*/", app)
    page = SCRIPT.sub(lambda _: loader, page)
    page = MAIN.sub(lambda held: f'{held[1]}<p class="quiet">Loading the systems.</p>{held[3]}', page)
    out[INDEX] = STYLE.sub(lambda _: f'<link rel="stylesheet" href="{style}">\n', page, count=1)
    return out
