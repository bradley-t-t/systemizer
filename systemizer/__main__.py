"""Charts every system you run and counts what is missing or out of date.

  systemizer install [folder]   write the /systems and /system skills where your AI agent reads them, or in a folder you name, and
                                the hook that hands it what `hints` finds; --no-hook turns the hook off, --hook on again.
                                In a repository with a systems folder it also adds the systems Systemizer comes with, sets the
                                timer that runs them and opens your index on this computer, where it stays open. --agent <name
                                or command> says which agent runs the jobs; --page off closes the index, --page on opens it and
                                --page <port> moves it; --also-at <name> lets a device of yours open it under one more name.
                                --without <names> and --with <names> switch them, by slug with commas
                                between or `all`; --here moves them to this computer; --hours chart-review=12 runs one at a pace
                                of your own, and =usual at its own again; --publish <command> names how the page goes out, with {page} for its file, and
                                --publish off drops it; --command <command> says how this computer starts Systemizer
  systemizer agents             list the AI agents Systemizer knows, what each can do and which one runs your jobs
  systemizer connect <agent>    give one more agent the skills, the session hook and the connector
  systemizer disconnect <agent>   take the hook and the connector out of it again
  systemizer method             print the method an agent follows
  systemizer upkeep [name]      run the systems Systemizer comes with that are due, or one now; the timer starts this
  systemizer routines           list the scheduled jobs of yours it watches, and how each last ended; exit 1 when one has a problem
  systemizer ran <name> <code>  keep how a scheduled job ended; a line in a crontab ends with `; systemizer ran <name> $?`
  systemizer judge              print the prompt for the second reader, a separate agent run
  systemizer recheck            print the prompt for an agent that reads again only the boxes whose proof changed; exit 1 when none waits
  systemizer proof [name]       list what waits for that, or each box and arrow of one chart with the lines that prove it
  systemizer hints              list the signs of overlap and waste nobody has answered, and change nothing; exit 1 above 0
  systemizer streamline         print the prompt for an agent that settles them, with what waits; exit 1 when nothing does
  systemizer use                print the prompt for an agent that finds systems the work goes around, and ones nothing needs; exit 1
                                when none is due for a look
  systemizer loops              print the prompt for an agent that builds the loops the charts say are missing; exit 1 when none waits
  systemizer prove              print the prompt for the second reader of what it built; exit 1 when nothing waits for one
  systemizer init               start a systems folder with the systems Systemizer comes with
  systemizer list               every system and its goal
  systemizer build              draw every chart in systems.json to drawings/
  systemizer check              count what is out of date or against the rules; exit 1 above 0
  systemizer door               the counts a pull request must leave at 0, compared with where its branch began
  systemizer png <name>         make one stored chart a PNG and print its path; add --light for a white one
  systemizer svg <name>         print one stored chart as its file holds it
  systemizer page <out.html>    write the index page
  systemizer serve [port]       show the index page on this computer until you stop it, with its alerts and approvals live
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
from systemizer.services.hints import UseService as use
from systemizer.services.loops import LoopService as loops
from systemizer.services.notices import ConnectorService as connector
from systemizer.services.pages.SystemPageService import page_hash, page_html, published
from systemizer.services.proofs import ProofService as proofs
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemCheckService import check
from systemizer.services.registers.SystemEntryService import load
from systemizer.services.registers.SystemShapeService import malformed
from systemizer.services.routines import RoutineFailureService as failures
from systemizer.services.routines import RoutineReportService as reports
from systemizer.services.setups import AgentSetupService as agent_setup
from systemizer.services.setups import SkillSetupService as setup
from systemizer.services.setups import UpkeepSetupService as upkeep_setup
from systemizer.services.upkeep import IndexPageService as index_page
from systemizer.services.upkeep import IndexSyncService as index_sync
from systemizer.services.upkeep import UpkeepService as upkeep

# What `install` takes with a value after it.
INSTALL_VALUES = ("--with", "--without", "--hours", "--agent", "--publish", "--command", "--page", "--also-at")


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
    if upkeep.state.here() is not None and index_sync.SLUG in upkeep.running():
        print(f"stamped on this computer, which keeps {index_sync.adopt(shown) or 'the page at your own address'} in step from now on")
        return
    published().write_text(page_hash(shown) + "\n", encoding="utf-8")
    print(f"stamped: {published()}")


def main(words=None):
    words = list(sys.argv[1:] if words is None else words)
    folder = "systems"
    if "--at" in words:
        at = words.index("--at")
        folder = words[at + 1] if at + 1 < len(words) else sys.exit("--at needs a folder.")
        del words[at:at + 2]
    given = {}
    for flag in INSTALL_VALUES:
        if flag in words:
            at = words.index(flag)
            given[flag[2:]] = words[at + 1] if at + 1 < len(words) else sys.exit(f"{flag} needs a value.")
            del words[at:at + 2]
    here = "--here" in words
    light = "--light" in words
    if words[:1] == ["ran"] and len(words) == 3:
        # A job's own last step: it needs no register, and never fails the job.
        reports.ran(*words[1:])
        return
    hook = False if "--no-hook" in words else True if "--hook" in words else None
    words = [word for word in words if word not in ("--light", "--hook", "--no-hook", "--here")]
    command, rest = (words[0] if words else ""), words[1:]
    if (given or here) and command != "install":
        sys.exit("Only `systemizer install` takes these options.")
    # A pull request is judged on what the repository alone holds.
    register.use(folder, private=command != "door")
    if command in ("list", "hints", "streamline", "use", "loops", "prove", "judge", "recheck", "proof", "build", "check", "door", "png", "svg", "page", "stamp", "upkeep", "routines"):
        faults = malformed(register.registry())
        if faults:
            sys.exit("\n".join([f"{register.home() / register.NAME} cannot be read as a register:", *faults]))
    if command in ("build", "check", "door", "page", "stamp"):
        lay_out_all()
    match command, rest:
        case "install", [] | [_]:
            index_page.chosen(given.get("page"), given.get("also-at"))
            setup.install(*rest, hook=hook, agents=agent_setup.set_up(given.get("agent")))
            upkeep_setup.install(given, here)
        case "agents", []:
            agent_setup.list_all()
        case "connect", [name]:
            sys.exit(agent_setup.connect(name, hook))
        case "disconnect", [name]:
            sys.exit(agent_setup.disconnect(name))
        case "upkeep", [] | [_]:
            sys.exit(upkeep.upkeep(*rest))
        case "routines", []:
            sys.exit(failures.listed())
        case "method", []:
            print(setup.text(command))
        case "judge", []:
            print(setup.prompt(command))
        case "recheck", []:
            sys.exit(streamline.prompt(setup.prompt(command), proofs.facts()))
        case "proof", []:
            print("\n".join(proofs.facts()) or "Nothing waits.")
        case "proof", [name]:
            print("\n".join(proofs.listed(name)))
        case "hints", []:
            sys.exit(streamline.list_waiting())
        case "streamline", []:
            sys.exit(streamline.prompt(setup.prompt(command), streamline.facts()))
        case "use", []:
            sys.exit(streamline.prompt(setup.prompt(command), use.facts()))
        case "loops", []:
            sys.exit(streamline.prompt(setup.prompt(command), loops.facts()))
        case "prove", []:
            sys.exit(streamline.prompt(setup.prompt(command), loops.proof_facts()))
        case "hook", [] | [_]:
            streamline.hook(*rest)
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
            index_page.serve()
        case "serve", [port] if port.isdecimal():
            index_page.serve(int(port))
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
