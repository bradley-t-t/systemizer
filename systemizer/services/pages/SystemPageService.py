"""Builds the index page: one self-contained HTML file with every system's goal, stock, chart, loops, connections and last change."""
import html
import pathlib
import re

import systemizer.services.charts.SystemColorService as colors
import systemizer.services.charts.SystemNetworkService as network
from systemizer.services.charts.SystemChartService import draw
from systemizer.services.registers.SystemEntryService import by_name, categories, day_of, drawings_of, load, newest_prior, overview_drawing, projects

TEMPLATE = pathlib.Path(__file__).resolve().parents[2] / "constants" / "pages" / "index.html"


def chart_html(svg):
    """A chart at its full size, which scrolls sideways where the screen is narrower, so its words never shrink."""
    wide = re.search(r'viewBox="0 0 ([\d.]+)', svg).group(1)
    return f'<div class="chart" tabindex="0" role="group" aria-label="Chart" style="--wide:{wide}px">{svg}</div>'


def loops_html(system, heading, *kinds):
    """The loops of these kinds in words, each with what it does."""
    held = [node for node in network.parts(system["now"])[0].values() if node["kind"] in kinds]
    if not held:
        return ""
    rows = "".join(f'<li>{html.escape(network.said(node["label"]))}</li>' for node in held)
    return f"<section><h3>{heading} ({len(held)})</h3><ul>{rows}</ul></section>"


def connections_html(slug, names, found):
    rows = "".join(f'<li><a href="#{other}">{html.escape(names[other])}</a> '
                   + " ".join(html.escape(line) for _, line in words) + "</li>" for other, words in found[slug].items())
    return f"<section><h3>Connections</h3><ul>{rows}</ul></section>" if rows else ""


def change_html(system):
    prior = newest_prior(system)
    if not prior:
        return ""
    before = chart_html(draw(list(drawings_of(system))[1][1]))
    return (f'<section><h3>Last Changed {day_of(prior)}</h3><p>{html.escape(prior["why"])}</p>'
            f"<details><summary>Show the chart before this change</summary>{before}</details></section>")


def system_html(system, names, found):
    return (f'<article id="{system["slug"]}"><p class="kicker">{html.escape(system["project"])}</p><h2>{html.escape(system["name"])}</h2>'
            f'<p class="goal">{html.escape(system["goal"])}</p>'
            f'<p class="stock"><b>The stock, {colors.KEPT[system["keep"]].lower()}.</b> {html.escape(system["stock"])}</p>'
            + chart_html(draw(next(drawings_of(system))[1]))
            + loops_html(system, "Feedback Loops", "check", "gate") + loops_html(system, "Missing Loops", "miss", "nogate")
            + connections_html(system["slug"], names, found) + change_html(system) + "</article>")


def list_html(systems, overview):
    top = ([("overview", overview["name"])] if overview else []) + ([("network", "How the Systems Connect")] if systems else [])
    links = "".join(f'<a href="#{place}">{html.escape(name)}</a>' for place, name in top)
    out = [f'<div class="group"><h3>All Systems</h3>{links}</div>'] * bool(links)
    for category, members in categories():
        for project in members:
            inside = by_name(systems, project)
            if inside:
                links = "".join(f'<a href="#{s["slug"]}">{html.escape(s["name"])}</a>' for s in inside)
                out.append(f'<div class="group"><h3>{html.escape(category)} / {html.escape(project)}</h3>{links}</div>')
    return "".join(out)


def page_html():
    systems = load()
    names, found, overview = {s["slug"]: s["name"] for s in systems}, network.connections(systems), overview_drawing()
    top = f'<article id="overview"><h2>{html.escape(overview["name"])}</h2>{chart_html(draw(overview))}</article>' if overview else ""
    ordered = [s for project in projects() for s in by_name(systems, project)]
    if ordered:
        top += f'<article id="network"><h2>How the Systems Connect</h2>{chart_html(network.network(systems, projects()))}</article>'
    filled = {"/*COLORS*/": f":root {{ {colors.css()} }} @media (prefers-color-scheme: dark) {{ :root {{ {colors.css(dark=True)} }} }} "
                            + " ".join(f".r-{role} {{ --hue: var(--{role}); }}" for role in colors.ROLES),
              "<!--LIST-->": list_html(ordered, overview), "<!--SYSTEMS-->": top + "".join(system_html(s, names, found) for s in ordered)}
    page = TEMPLATE.read_text(encoding="utf-8")
    for place, markup in filled.items():
        page = page.replace(place, markup)
    return page
