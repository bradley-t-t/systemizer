"""The connector agents use: a Model Context Protocol server over standard input and output, one JSON message to a line.

It speaks the stateless protocol, where every request names its version, and the older ones that open with `initialize`."""
import json
import sys

from systemizer.services.chats import CorrectionService as corrections
from systemizer.services.chats import SkillLessonService as skill_lessons
from systemizer.services.hints import HintToolService as hint_tools
from systemizer.services.notices import NoticeService as notices
from systemizer.services.proofs import ProofToolService as proof_tools
from systemizer.services.registers import RegisterToolService as register_tools
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemShapeService import malformed
from systemizer.services.results import ResultCheckService as results
from systemizer.services.upkeep import ReleaseService as release

STATELESS, OLDER = ("2026-07-28",), ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
META = "io.modelcontextprotocol/"
PARSE, REQUEST, METHOD, PARAMS, VERSION = -32700, -32600, -32601, -32602, -32022
CACHE_MS = 300000
TOOLS = {**register_tools.TOOLS, **notices.TOOLS, **hint_tools.TOOLS, **proof_tools.TOOLS, **corrections.TOOLS, **skill_lessons.TOOLS, **results.TOOLS}
INSTRUCTIONS = ("Reads the register of systems and checks its charts. Puts alerts and approval requests in front of the owner on their Systems Index, and "
                "brings their answers back. Call read_answers at the start of a run. An owner's answer is theirs alone: never write one yourself.")


class Fault(Exception):
    def __init__(self, code, message, data=None):
        super().__init__(message)
        self.body = {"code": code, "message": message, **({"data": data} if data else {})}


def about():
    return {"name": "systemizer", "version": release.version()}


def tools():
    return [{"name": name, "description": words, "inputSchema": takes, "annotations": {"readOnlyHint": reads, "openWorldHint": False}}
            for name, (_, words, takes, reads) in TOOLS.items()]


def ran(name, values):
    """(result, whether it was refused). The register is read afresh, since an agent may have edited it since the last call."""
    register.held.cache_clear()
    try:
        faults = malformed(register.registry())
        if faults:
            return {"refused": "; ".join(faults)}, True
        return notices.call(name, values, TOOLS), False
    except (notices.Refused, register_tools.Unread) as why:
        return {"refused": str(why)}, True
    except SystemExit as why:
        # The register's own reader stops a command this way.
        return {"refused": str(why)}, True
    except OSError as why:
        return {"refused": f"A file could not be read or written: {why}"}, True


def answer(method, params):
    """The result of one request. Raises Fault for one that is not understood."""
    if method == "initialize":
        asked = params.get("protocolVersion")
        return {"protocolVersion": asked if asked in OLDER else OLDER[0], "capabilities": {"tools": {}}, "serverInfo": about(), "instructions": INSTRUCTIONS}
    if method == "ping":
        return {}
    meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
    version = meta.get(META + "protocolVersion")
    if version is not None and version not in STATELESS + OLDER:
        raise Fault(VERSION, "Unsupported protocol version", {"supported": [*STATELESS, *OLDER], "requested": version})
    if method == "server/discover":
        found = {"supportedVersions": list(STATELESS), "capabilities": {"tools": {}}, "instructions": INSTRUCTIONS, "ttlMs": CACHE_MS, "cacheScope": "private"}
    elif method == "tools/list":
        found = {"tools": tools(), "ttlMs": CACHE_MS, "cacheScope": "private"}
    elif method == "tools/call":
        if params.get("name") not in TOOLS:
            raise Fault(PARAMS, f"Unknown tool: {params.get('name')}")
        result, refused = ran(params["name"], params.get("arguments") or {})
        found = {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}], "structuredContent": result, "isError": refused}
    else:
        raise Fault(METHOD, f"Unknown method: {method}")
    return {"resultType": "complete", **found, "_meta": {META + "serverInfo": about()}}


def reply(line):
    """The message to send back for one line, or None for a notification."""
    try:
        message = json.loads(line)
    except ValueError:
        return {"jsonrpc": "2.0", "id": None, "error": {"code": PARSE, "message": "Not valid JSON"}}
    if not isinstance(message, dict) or not isinstance(message.get("method"), str):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": REQUEST, "message": "Not a request"}}
    if "id" not in message:
        return None
    head, params = {"jsonrpc": "2.0", "id": message["id"]}, message.get("params")
    try:
        return {**head, "result": answer(message["method"], params if isinstance(params, dict) else {})}
    except Fault as fault:
        return {**head, "error": fault.body}


def serve():
    """Answers requests until the agent closes the connection."""
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        found = reply(line) if line.strip() else None
        if found is not None:
            print(json.dumps(found, ensure_ascii=False), flush=True)


def once(name, text):
    """Runs one tool for a script that speaks no protocol. Prints its result, and returns 1 when it was refused."""
    if name not in TOOLS:
        sys.exit(f"No tool is named {name}. They are {', '.join(TOOLS)}.")
    try:
        values = json.loads(text)
    except ValueError as fault:
        sys.exit(f"The arguments are not valid JSON: {fault}")
    result, refused = ran(name, values)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if refused else 0
