"""Builds the index page: the directory of systems, and a view each for the overview, the network and every system.

The page is constants/pages/index.html with the files in constants/pages/parts put where it names them. A file of the same name
in the systems folder's own page/ takes the place of a part, and a slot (`SLOT <name>`) is filled by page/<name>, or left empty."""
import base64
import datetime
import hashlib
import html
import json
import pathlib
import re
import sys

from systemizer.services.charts import SystemColorService as colors
from systemizer.services.charts import SystemNetworkService as network
from systemizer.services.charts.SystemBoxService import KINDS, box_kinds
from systemizer.services.charts.SystemChartService import draw, key_html
from systemizer.services.charts.SystemLayoutService import views
from systemizer.services.hints import UseService as use
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemEntryService import by_name, categories, day_of, drawings_of, load, mark, newest_prior, overview_drawing, projects

PAGES = pathlib.Path(__file__).resolve().parents[2] / "constants" / "pages"
# A line a part or a slot takes the place of, its line end included: /*PART x.css*/, <!--SLOT x.html-->.
NAMED = re.compile(r"^(?:/\*|<!--)(PART|SLOT) (\w+\.(?:css|js|html))(?:\*/|-->)\n", re.M)
# Where the page's own server puts the key that lets the page reach its store. A page written to a file holds none.
STORE_KEY = '<script type="text/plain" id="store-key"></script>'
# The picture of the page's tab and of its installed app, by the ending of the file, with the most a file may hold.
ICONS, ICON_BYTES = {".svg": "image/svg+xml", ".png": "image/png"}, 256_000
# What the page shows only when the register has an overview chart.
OVERVIEW = re.compile(r"^<!--OVERVIEW ONLY-->\n(.*?)^<!--END OVERVIEW ONLY-->\n", re.M | re.S)


def list_html(systems, found):
    """The directory: each category, the projects in it, and a card for each system in a project."""
    out = []
    for category, members in categories():
        blocks, total = [], 0
        for project in members:
            inside = by_name(systems, project)
            if not inside:
                continue
            total += len(inside)
            cards = "".join(card_html(s, category, len(found[s["slug"]])) for s in inside)
            blocks.append(f'<div class="proj" data-proj="{html.escape(project)}"><h3 class="proj-n">{html.escape(project)}</h3>'
                          f'<div class="cards">{cards}</div></div>')
        if blocks:
            out.append(f'<section class="cat" data-cat="{html.escape(category)}"><h2 class="cat-n">{html.escape(category)} '
                       f'<span class="n">{total}</span></h2>{"".join(blocks)}</section>')
    return "".join(out)


def loops_of(drawing, kind):
    """The label of every loop of one kind on a chart, by box id: `check` is in place and `miss` is missing. A loop drawn
    as a row inside another box counts too."""
    kinds = {"check": ("check", "gate"), "miss": ("miss", "nogate")}.get(kind, (kind,))
    return {name: node["label"] for name, node in network.parts(drawing)[0].items() if node["kind"] in kinds}


def day_html(prior):
    day = datetime.date.fromisoformat(day_of(prior))
    return f'<time datetime="{day.isoformat()}">{day:%b} {day.day}</time>'


def facts_html(system, drawing, joined=None):
    """The facts beside a chart: its stock and its counts, and for a system (`joined` given) its links and newest redraw."""
    keep = colors.KEPT[system.get("keep", "low")]
    rows = [(' class="r-loop"', "Loops in Place", len(loops_of(drawing, "check"))), (' class="r-miss"', "Missing Loops", len(loops_of(drawing, "miss")))]
    gates = len(loops_of(drawing, "gate"))
    if gates:
        rows.insert(1, (' class="r-loop"', "Loops That Are Gates", gates))
    if joined is not None:
        rows.append(("", "Connected Systems", joined))
        if system.get("ask_first"):
            rows.append(("", "Approval Gates", len(system["ask_first"])))
    nums = "".join(f'<div{role}><dt>{label}</dt><dd>{n}</dd></div>' for role, label, n in rows)
    prior = newest_prior(system) if joined is not None else None
    change = (f'<div class="fact-b change"><h2>Last Changed</h2><b class="tag" hidden></b>{day_html(prior)}'
              f'<p>{html.escape(prior["why"])}</p></div>') if prior else ""
    idle = use.unused().get(system.get("slug")) if joined is not None else None
    if idle:
        change += (f'<div class="fact-b"><h2>Not in Use</h2><p>{html.escape(idle["why"])}</p>'
                   '<p>Nothing was changed. Ask your agent to retire it or to keep it.</p></div>')
    return (f'<aside class="facts" aria-label="Facts"><div class="fact-b stock"><h2>The Stock</h2>'
            f'<p class="sn">{html.escape(network.stock_name(drawing))}</p><span class="pill">{keep}</span>'
            f'<p class="sd">{html.escape(system["stock"])}</p></div><dl class="nums">{nums}</dl>{change}</aside>')


def card_html(system, category, joined):
    """A system's card in the directory: its name, its goal, and how many loops and links it has."""
    words = html.escape(f'{system["name"]} {system["slug"]} {system["project"]} {system["stock"]} {system["goal"]}'.lower())
    loops, missing = len(loops_of(system["now"], "check")), len(loops_of(system["now"], "miss"))
    facts = f'<span class="fact r-loop"><i class="dot"></i>{loops} Loop{"" if loops == 1 else "s"}</span>'
    if missing:
        facts += f'<span class="fact r-miss"><i class="dot"></i>{missing} Missing</span>'
    if system["slug"] in use.unused():
        facts += '<span class="fact"><i data-lucide="power-off"></i>Not in Use</span>'
    facts += f'<span class="fact"><i data-lucide="waypoints"></i>{joined} Link{"" if joined == 1 else "s"}</span>'
    return (f'<a class="card item" href="#{system["slug"]}" data-open="{system["slug"]}" data-mark="{mark(system)}" data-k="{words}" '
            f'data-cat="{html.escape(category)}" data-proj="{html.escape(system["project"])}" data-name="{html.escape(system["name"])}" '
            f'data-miss="{missing}"><span class="card-h"><b class="card-n">{html.escape(system["name"])}</b><b class="tag" hidden></b></span>'
            f'<span class="card-g">{html.escape(system["goal"])}</span><span class="card-f">{facts}</span></a>')


def last_change(system):
    """The boxes the newest redraw added, changed and removed, which the page marks when the reader compares charts."""
    prior = newest_prior(system)
    if not prior:
        return ""
    added, changed, removed = changes(prior, system["now"])
    ids = lambda found: html.escape(" ".join(found), quote=True)
    return (f' data-added="{ids(added)}" data-changed="{ids(changed)}" data-removed="{ids(removed)}"')


def changes(before, after):
    """The boxes a redraw added, changed and removed. A box changed when its words, its kind, the systems it points to or any
    arrow into or out of it differ; a box that only moved did not change."""
    def boxes(drawing):
        nodes, edges = drawing["nodes"], [tuple(e) for e in drawing["edges"]]
        return {n[0]: (tuple(map(str, n[1:2] + n[4:])), sorted(e for e in edges if n[0] in (e[0], e[1]) or
                                                                 any(n[0] in str(end).split(">") for end in e[:2])))
                for n in nodes}
    was, now = boxes(before), boxes(after)
    return ([k for k in now if k not in was], [k for k in now if k in was and now[k] != was[k]], [k for k in was if k not in now])


def loops_html(drawing):
    """Every feedback loop and missing loop of a chart in words."""
    out, gates = [], loops_of(drawing, "gate")
    for kind, role, heading in (("gate", "r-loop", "Gates"), ("check", "r-loop", "Loops in Place"), ("miss", "r-miss", "Missing Loops")):
        rows = []
        for name, label in loops_of(drawing, kind).items():
            if kind == "check" and name in gates:
                continue
            head, _, rest = label.partition("\n")
            rest = f'<p>{html.escape(" ".join(rest.split()))}</p>' if rest.strip() else ""
            rows.append(f'<li class="loop {role}" data-box="{html.escape(name)}"><b>{html.escape(head)}</b>{rest}</li>')
        if rows:
            out.append(f'<h2>{heading}</h2><ul class="loops">{"".join(rows)}</ul>')
    return "".join(out)


def changed_html(system, prior):
    """The note on a system's newest redraw and its chart before it, with the switch between that chart and the one now."""
    before = dict(prior, slug=f'{system["slug"]}-before', title=f'{system["name"]} Before', keep=system.get("keep", "low"))
    return (f'<p class="why">{day_html(prior)} {html.escape(prior["why"])}</p><div class="flip" role="group" aria-label="Chart Version">'
            f'<button type="button" data-flip="before" aria-pressed="false">Before</button>'
            f'<button type="button" data-flip="now" aria-pressed="true">Now</button></div>'
            f'<div class="plate was">{draw(before, inline=True)}</div>')


def switches(drawing):
    """The row above a chart on the page that hides each kind of box, with its arrows. It shows only the kinds this chart
    has, and what a reader switches off stays off on every chart. Arrow labels always show."""
    nodes, edges = network.parts(drawing)
    kinds = box_kinds(nodes, colors.roles(nodes, edges)[0])
    rows = [(key, words, hue, sum(key in held for held in kinds.values())) for key, words, hue in KINDS]
    buttons = "".join(
        f'<button type="button" class="chip" data-kind="{key}" aria-pressed="true">'
        + f'<i class="dot" style="--hue:{hue}"></i>'
        + f'{words}<span class="n">{count}</span></button>' for key, words, hue, count in rows if count)
    return f'<div class="chips" role="group" aria-label="Show on the Chart"><span class="lead"><i data-lucide="sliders-horizontal"></i>Show</span>{buttons}</div>'


def plate(drawing):
    """A chart as the page shows it, with how it lays out under every mix of switched-off kinds beside it."""
    mixes = json.dumps(views(drawing), separators=(",", ":")).replace("</", "<\\/")
    return f'{draw(drawing, inline=True)}{key_html(drawing)}<script type="application/json" class="mixes">{mixes}</script>'


def view_html(system, category, systems, found):
    """One system's view: its heading, then a tab each for its chart, loops, connections and last change."""
    slug, name, project = system["slug"], html.escape(system["name"]), html.escape(system["project"])
    now, joined, prior = system["now"], len(found[slug]), newest_prior(system)
    loops = len(loops_of(now, "check")) + len(loops_of(now, "miss"))
    chart = plate(next(drawings_of(system))[1])
    panels = [("chart", "Chart", f'<div class="tools">{switches(now)}</div><div class="plate">{chart}</div>'),
              ("loops", f'Loops<span class="n">{loops}</span>', loops_html(now)),
              ("links", f'Connections<span class="n">{joined}</span>',
               f'<button type="button" class="map" data-pick="{slug}"><i data-lucide="share-2"></i>Show It in the Network</button>'
               f'{network.connections_html(slug, systems, found)}')]
    if prior:
        panels.append(("changed", "What Changed", changed_html(system, prior)))
    tabs = "".join(f'<button type="button" class="tab" role="tab" id="tab-{slug}-{key}" aria-controls="panel-{slug}-{key}" data-tab="{key}" '
                   f'aria-selected="{"true" if key == "chart" else "false"}">{label}</button>' for key, label, _ in panels)
    bodies = "".join(f'<section class="panel" role="tabpanel" id="panel-{slug}-{key}" aria-labelledby="tab-{slug}-{key}" '
                     f'data-panel="{key}">{body}</section>' for key, _, body in panels)
    return (f'<section class="view sys" id="view-{slug}" data-view="{slug}" data-cat="{html.escape(category)}" data-proj="{project}" '
            f'data-name="{name}"{last_change(system)}><header class="sys-h"><div class="sys-n"><nav class="trail" aria-label="You Are Here">'
            f'<a href="#systems">All Systems</a><span>{html.escape(category)}</span><span>{project}</span></nav></div>'
            f'<div class="sys-t"><h1 tabindex="-1">{name}</h1></div><p class="lede">{html.escape(system["goal"])}</p></header>'
            f'<div class="tabset" role="tablist" aria-label="About {name}">{tabs}</div>'
            f'<div class="sys-b"><div class="panels">{bodies}</div>{facts_html(system, now, joined)}</div></section>')


def box_links(systems):
    """The systems each linked box stands for, by system and box, which the page's canvas draws its lanes from."""
    held = {s["slug"]: {n[0]: network.linked(n) for n in s["now"]["nodes"] if network.linked(n)} for s in systems}
    return json.dumps(held, separators=(",", ":")).replace("</", "<\\/")


def own_parts():
    """The systems folder's own page files, by name."""
    folder = register.home() / "page"
    return {file.name: file for file in folder.iterdir() if file.suffix in (".css", ".js", ".html") and not file.name.startswith(".")} if folder.is_dir() else {}


def own_icons():
    """`icon.svg` or `icon.png` in the systems folder's own page/, when it has one."""
    own = [file for file in (register.home() / "page" / f"icon{ending}" for ending in ICONS) if file.is_file()]
    if len(own) > 1:
        sys.exit(f"{own[0].parent} holds two icons. Keep one of them.")
    return own


def icon_url():
    """The page's icon as a data link: the setup's own, or Systemizer's logo."""
    own = own_icons()
    file = own[0] if own else PAGES / "icon.svg"
    words = file.read_bytes()
    if len(words) > ICON_BYTES:
        sys.exit(f"{file} is larger than {ICON_BYTES // 1000} KB. Save it smaller: 512 pixels a side is enough.")
    return f"data:{ICONS[file.suffix]};base64,{base64.b64encode(words).decode()}"


def page_template():
    """The page before its values go in, with every part and slot in its place. A part no line names, or named and not there, stops it."""
    own, used = own_parts(), set()

    def filled(line):
        kind, name = line[1], line[2]
        file = own.get(name) or PAGES / "parts" / name
        if not file.is_file():
            if kind == "SLOT":
                return ""
            sys.exit(f"The page names {name}, which is neither in {register.home() / 'page'} nor one of its own parts.")
        if name in used:
            sys.exit(f"The page names {name} twice.")
        used.add(name)
        return NAMED.sub(filled, file.read_text(encoding="utf-8"))

    page = NAMED.sub(filled, (PAGES / "index.html").read_text(encoding="utf-8"))
    if set(own) - used:
        sys.exit(f"No line of the page names {', '.join(sorted(set(own) - used))}, kept in {register.home() / 'page'}.")
    return page


def page_html():
    """The index page: the directory of systems, and one view each for the overview, the network and every system."""
    systems, overview = load(), overview_drawing()
    if not systems:
        sys.exit(f"{register.NAME} holds no system yet, so there is no page to build.")
    found = network.connections(systems)
    category = {project: name for name, members in categories() for project in members}
    shown = [view_html(system, category.get(system["project"], ""), systems, found) for system in systems]
    values = {"<!--LIST-->": list_html(systems, found), "<!--VIEWS-->": "\n".join(shown), "<!--COUNT-->": str(len(systems)),
              "<!--NETWORK-->": network.network(systems, projects()), "<!--NETSIDE-->": network.summary_html(systems, projects()),
              "/*LIGHT*/": colors.css(), "/*DARK*/": colors.css(dark=True), "/*ROLES*/": colors.css_classes(),
              "<!--LINKS-->": str(len(network.pairs(systems))), "<!--BOXLINKS-->": box_links(systems),
              "/*ICON*/": json.dumps(icon_url()), "/*ICON TILE*/": json.dumps(not own_icons())}
    if overview:
        values.update({"<!--STATS-->": facts_html(overview, overview), "<!--SWITCHES-->": switches(overview), "<!--OVERVIEW-->": plate(overview),
                       "<!--OVERVIEW NAME-->": html.escape(overview["name"])})
    page = OVERVIEW.sub(lambda block: block[1] if overview else "", page_template())
    # In one pass, so a system's own words are never taken for a place to fill.
    return re.sub("|".join(map(re.escape, values)), lambda place: values[place[0]], page)


def page_hash(page):
    return hashlib.sha256(page.encode()).hexdigest()


def published():
    """The file that records which page was last published. Once `stamp` has made it, `check` counts a page that differs."""
    return register.home() / "published.txt"
