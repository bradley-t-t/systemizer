"""Charts every system you run and counts what is missing or out of date.

  systemizer install [folder]   write the /systems and /system skills for an AI agent (default: ~/.claude/skills) and, for Claude
                                Code, the hook that hands it what `hints` finds; --no-hook turns the hook off, --hook on again
  systemizer method             print the method an agent follows
  systemizer judge              print the prompt for the second reader, a separate agent run
  systemizer hints              list the signs of overlap and waste nobody has answered, and change nothing; exit 1 above 0
  systemizer streamline         print the prompt for an agent that settles them, with what waits; exit 1 when nothing does
  systemizer init               start a systems folder with three worked examples
  systemizer list               every system and its goal
  systemizer build              draw every chart in systems.json to drawings/
  systemizer check              count what is out of date or against the rules; exit 1 above 0
  systemizer door               the counts a pull request must leave at 0, compared with where its branch began
  systemizer png <name>         make one stored chart a PNG and print its path; add --light for a white one
  systemizer svg <name>         print one stored chart as its file holds it
  systemizer page <out.html>    write the index page
  systemizer serve [port]       show the index page on this computer, with its alerts and approvals live
  systemizer connector          the MCP server that lets agents read systems, ask the owner and change systems safely; an agent starts it
  systemizer connector <tool> [json]   run one of its tools from a script
  systemizer stamp              record that the page as it builds now is the one published; from then on `check` counts a page that differs

Every command reads the systems folder in this directory. Name another with --at <folder>. `png` and `svg` take a slug,
`overview` or the file name of an earlier chart in drawings/prior. `stamp <out.html>` records the page that file holds instead,
so an edit made since it was written still counts.
"""
import pathlib
import sys

from systemizer.services.charts import SystemPictureService as pictures
from systemizer.services.charts.SystemStoredChartService import build, chart, lay_out_all
from systemizer.services.hints import StreamlineService as streamline
from systemizer.services.notices import ConnectorService as connector
from systemizer.services.notices import IndexServerService as index_server
from systemizer.services.pages.SystemPageService import page_hash, page_html, published
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemCheckService import check
from systemizer.services.registers.SystemEntryService import load
from systemizer.services.registers.SystemShapeService import malformed
from systemizer.services.setups import SkillSetupService as setup


def list_systems():
    for system in load():
        print(f'{system["slug"]}: {system["name"]}. {system["goal"]}')


def write_page(target):
    pathlib.Path(target).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(target).write_text(page_html(), encoding="utf-8")
    print(f"page: {target}")


def stamp(page=None):
    if page is not None and not pathlib.Path(page).is_file():
        sys.exit(f'"{page}" is not a file.')
    # The page that went out is the file's: the register may have been edited since it was written.
    shown = pathlib.Path(page).read_text(encoding="utf-8") if page is not None else page_html()
    published().write_text(page_hash(shown) + "\n", encoding="utf-8")
    print(f"stamped: {published()}")


def main(words=None):
    words = list(sys.argv[1:] if words is None else words)
    folder = "systems"
    if "--at" in words:
        at = words.index("--at")
        folder = words[at + 1] if at + 1 < len(words) else sys.exit("--at needs a folder.")
        del words[at:at + 2]
    light = "--light" in words
    hook = False if "--no-hook" in words else True if "--hook" in words else None
    words = [word for word in words if word not in ("--light", "--hook", "--no-hook")]
    command, rest = (words[0] if words else ""), words[1:]
    # A pull request is judged on what the repository alone holds.
    register.use(folder, private=command != "door")
    if command in ("list", "hints", "streamline", "build", "check", "door", "png", "svg", "page", "stamp"):
        faults = malformed(register.registry())
        if faults:
            sys.exit("\n".join([f"{register.home() / register.NAME} cannot be read as a register:", *faults]))
    if command in ("build", "check", "door", "page", "stamp"):
        lay_out_all()
    match command, rest:
        case "install", [] | [_]:
            setup.install(*rest, hook=hook)
        case "method", []:
            print(setup.text(command))
        case "judge", []:
            print(setup.prompt(command))
        case "hints", []:
            sys.exit(streamline.list_waiting())
        case "streamline", []:
            sys.exit(streamline.prompt(setup.prompt(command)))
        case "hook", []:
            streamline.hook()
        case "init", []:
            setup.start()
        case "list", []:
            list_systems()
        case "build", []:
            build()
        case "check", []:
            sys.exit(check())
        case "door", []:
            sys.exit(check(at_door=True))
        case "png", [name]:
            print(pictures.picture(chart(name), name, dark=not light))
        case "svg", [name]:
            print(chart(name))
        case "serve", []:
            index_server.serve()
        case "serve", [port] if port.isdecimal():
            index_server.serve(int(port))
        case "connector", []:
            connector.serve()
        case "connector", [tool] | [tool, _]:
            sys.exit(connector.once(tool, rest[1] if len(rest) > 1 else "{}"))
        case "stamp", []:
            stamp()
        case "page", [target]:
            write_page(target)
        case "stamp", [page]:
            stamp(page)
        case _:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
