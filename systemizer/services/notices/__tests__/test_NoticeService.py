"""The connector from an agent's side and the owner's: cards, items, answers, the protocol and the page's own server."""
import http.client
import http.server
import json
import pathlib
import shutil
import tempfile
import threading
import unittest

from systemizer.services.notices import ConnectorService as connector
from systemizer.services.notices import IndexServerService as index_server
from systemizer.services.notices import NoticeService as notices
from systemizer.services.notices import NoticeStoreService as store
from systemizer.services.notices.NoticeStoreService import Refused
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.DefaultListService import SOURCE
from systemizer.services.registers.SystemShapeService import malformed

ALERT = {"system": "chart-review", "id": "stuck", "problem": "A job is stuck", "harm": "The report is late.", "needs": "Say whether to stop it.",
         "choices": [{"label": "Stop It", "does": "The job ends."}]}
APPROVAL = {"system": "chart-review", "id": "restart", "title": "Restart the server", "does": "It is down for a minute.", "why": "The job can then finish."}


class Case(unittest.TestCase):
    def setUp(self):
        self.top = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.top, ignore_errors=True)
        shutil.copytree(SOURCE.parent, self.top / "systems")
        self.path = self.top / "systems" / register.NAME
        register.use(self.top / "systems")
        for page, box in (("alerts", "clear"), ("approvals", "reader")):
            notices.call("install_card", {"system": "chart-review", "page": page, "box": box})

    def change(self, **fields):
        self.path.write_text(json.dumps({**json.loads(self.path.read_text(encoding="utf-8")), **fields}), encoding="utf-8")
        register.use(self.top / "systems")

    def refused(self, words, name, values):
        with self.assertRaisesRegex(Refused, words):
            notices.call(name, values)


class Items(Case):
    def test_an_answer_comes_back_once(self):
        asked = notices.call("raise_alert", ALERT)["asked"]
        self.assertEqual(notices.call("read_answers", {})["answers"], [])
        notices.answer({"page": "alerts", "id": "stuck", "asked": asked, "answer": "Stop It"})
        found = notices.call("read_answers", {})["answers"]
        self.assertEqual([(a["id"], a["answer"]) for a in found], [("stuck", "Stop It")])
        self.refused("answered stuck", "raise_alert", ALERT)
        done = {"page": "alerts", "id": "stuck", "asked": asked}
        self.refused("Stop It", "finish", done)
        self.refused("asked again", "finish", {**done, "asked": "2020-01-01T00:00:00Z", "answer": "Stop It"})
        notices.call("finish", {**done, "answer": "Stop It"})
        self.assertEqual(notices.call("read_answers", {})["answers"], [])

    def test_words_the_owner_cannot_read_are_refused(self):
        for words, harm in (("computer's date", "Nothing since 2026-12-18."), ("a file name", "It stops in backup.py."), ("a path", "It reads ~/logs."),
                            ("ticket number", "It is on #12."), ("dash", "It is late \u2014 again."), ("a link", "See https://example.com."),
                            ("over 30 words", "a " * 31 + "end.")):
            self.refused(words, "raise_alert", {**ALERT, "harm": harm})
        notices.call("raise_alert", {**ALERT, "harm": "At 7 AM on December 18, 1 of 2 sites/apps cost $4.99 more, and/or was slow."})

    def test_raising_again_updates_the_open_item(self):
        asked = notices.call("raise_alert", ALERT)["asked"]
        store.write("alerts", "stuck", dict(store.read("alerts", "stuck"), asked="2026-01-01T00:00:00Z"))
        self.assertEqual(notices.call("raise_alert", {**ALERT, "harm": "Two reports are late."})["asked"], "2026-01-01T00:00:00Z")
        self.assertNotEqual(asked, "2026-01-01T00:00:00Z")
        self.assertEqual([i["harm"] for i in store.every("alerts").values()], ["Two reports are late."])

    def test_only_a_real_answer_is_saved(self):
        asked = notices.call("ask_approval", APPROVAL)["asked"]
        for answer in ("yes", "", None):
            with self.assertRaises(Refused):
                notices.answer({"page": "approvals", "id": "restart", "asked": asked, "answer": answer})
        notices.answer({"page": "approvals", "id": "restart", "asked": asked, "answer": "approved", "words": "At night"})
        with self.assertRaisesRegex(Refused, "already"):
            notices.answer({"page": "approvals", "id": "restart", "asked": asked, "answer": "declined"})
        self.assertEqual(store.read("approvals", "restart")["decision"], "approved")

    def test_an_item_with_no_answer_can_be_withdrawn(self):
        asked = notices.call("raise_alert", ALERT)["asked"]
        self.assertTrue(notices.call("finish", {"page": "alerts", "id": "stuck", "asked": asked})["withdrawn"])
        self.assertEqual(store.every("alerts"), {})

    def test_what_cannot_be_taken_is_refused(self):
        self.refused("no alerts card", "raise_alert", {**ALERT, "system": "index-sync"})
        self.refused("slug nothing", "raise_alert", {**ALERT, "system": "nothing"})
        self.refused("over 60", "raise_alert", {**ALERT, "problem": "x" * 61})
        self.refused("https", "raise_alert", {**ALERT, "url": "javascript:alert(1)"})
        self.refused("label of its own", "raise_alert", {**ALERT, "choices": [{"label": "Do Nothing", "does": "x"}]})
        self.refused("takes no answer", "raise_alert", {**ALERT, "answer": "Stop It"})
        for name in ("../../systems", "a/b", "A", ""):
            self.refused("id", "raise_alert", {**ALERT, "id": name})
        self.assertEqual(store.every("alerts"), {})

    def test_one_system_cannot_bury_the_rest(self):
        for n in range(notices.WAITING):
            notices.call("raise_alert", {**ALERT, "id": f"stuck-{n}"})
        self.refused("already has", "raise_alert", ALERT)

    def test_a_watch_raises_items_about_other_systems(self):
        about = {**ALERT, "system": "index-sync"}
        notices.call("raise_alert", {**about, "by": "chart-review"})
        item = store.read("alerts", "stuck")
        self.assertEqual((item["system"], item["by"]), ("index-sync", "chart-review"))
        notices.answer({"page": "alerts", "id": "stuck", "asked": item["asked"], "answer": "Stop It"})
        for slug, count in (("chart-review", 1), ("index-sync", 0)):
            self.assertEqual(len(notices.call("read_answers", {"system": slug})["answers"]), count)
        self.refused("use-check has no alerts card", "raise_alert", {**about, "id": "two", "by": "use-check"})
        self.refused("slug nothing", "raise_alert", {**ALERT, "system": "nothing", "by": "chart-review"})

    def test_git_never_sees_an_item(self):
        notices.call("raise_alert", ALERT)
        self.assertEqual((self.top / "systems" / "notices" / ".gitignore").read_text(), "*\n")

    def test_an_artifact_gets_the_write_to_send(self):
        self.change(index="https://claude.ai/artifact/example")
        sent = notices.call("raise_alert", ALERT)
        self.assertFalse(sent["saved"])
        self.assertEqual((sent["write"]["op"], sent["write"]["path"]), ("set", "alerts/stuck"))
        self.assertFalse((self.top / "systems" / "notices").exists())


class Cards(Case):
    def test_a_card_changes_nothing_else_in_the_register(self):
        before = self.path.read_text(encoding="utf-8")
        for box in ("publish", "receipt"):
            notices.call("install_card", {"system": "index-sync", "page": "alerts", "box": box})
        notices.call("install_card", {"system": "index-sync", "page": "approvals", "box": "publish"})
        after = self.path.read_text(encoding="utf-8")
        line = '        "cards": [["alerts", "receipt"], ["approvals", "publish"]],\n'
        self.assertIn(line, after)
        self.assertEqual(after.replace(line, ""), before)

    def with_a_missing_loop(self):
        systems = json.loads(self.path.read_text(encoding="utf-8"))["systems"]
        systems[0]["now"]["nodes"].append(["full", "Page Size\nNothing keeps the page small.", 3, 0, "miss"])
        systems[0]["now"]["edges"].append(["full", "publish", "Never cut", "miss"])
        return systems

    def test_a_missing_loop_holds_no_card(self):
        self.change(systems=self.with_a_missing_loop())
        self.refused("missing loop", "install_card", {"system": "index-sync", "page": "alerts", "box": "full"})

    def test_a_bad_card_stops_every_command(self):
        self.change(systems=self.with_a_missing_loop())
        for cards, words in (([["alerts", "nowhere"]], "no box"), ([["news", "publish"]], "news"), ([["alerts", "full"]], "missing loop"),
                             ([["alerts", "publish"], ["alerts", "receipt"]], "two alerts"), (["alerts"], "list of")):
            data = json.loads(self.path.read_text(encoding="utf-8"))
            data["systems"][0]["now"]["cards"] = cards
            self.assertIn(words, " ".join(malformed(data)))


class Protocol(Case):
    def ask(self, method, **params):
        return connector.reply(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}))

    def test_an_older_client_opens_with_initialize(self):
        self.assertEqual(self.ask("initialize", protocolVersion="2025-06-18")["result"]["protocolVersion"], "2025-06-18")
        self.assertIsNone(connector.reply('{"jsonrpc": "2.0", "method": "notifications/initialized"}'))

    def test_a_stateless_client_names_its_version(self):
        meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}
        self.assertEqual(self.ask("server/discover", _meta=meta)["result"]["supportedVersions"], ["2026-07-28"])
        self.assertEqual(self.ask("tools/list", _meta=meta)["result"]["resultType"], "complete")
        self.assertEqual(self.ask("tools/list", _meta={**meta, "io.modelcontextprotocol/protocolVersion": "1900-01-01"})["error"]["code"], -32022)

    def test_a_refusal_reaches_the_agent_as_words(self):
        result = self.ask("tools/call", name="raise_alert", arguments={"system": "chart-review"})["result"]
        self.assertTrue(result["isError"])
        self.assertIn("needs id", result["content"][0]["text"])
        self.assertEqual(self.ask("tools/call", name="approve")["error"]["code"], -32602)


class Server(Case):
    def setUp(self):
        super().setUp()
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)
        self.port = self.server.server_address[1]
        self.server.RequestHandlerClass = index_server.handler(index_server.Index(), "key", self.port)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, method, path, body=None, **headers):
        line = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        self.addCleanup(line.close)
        line.request(method, path, body and json.dumps(body), headers)
        answer = line.getresponse()
        return answer.status, answer.read().decode()

    def test_only_the_page_reads_and_answers(self):
        asked = notices.call("raise_alert", ALERT)["asked"]
        body, key = {"page": "alerts", "id": "stuck", "asked": asked, "answer": "Stop It"}, {"X-Systemizer-Key": "key"}
        self.assertEqual(self.ask("GET", "/notices")[0], 403)
        self.assertEqual(self.ask("GET", "/", Host="elsewhere.example")[0], 403)
        self.assertEqual(self.ask("POST", "/answer", body)[0], 403)
        self.assertEqual(self.ask("POST", "/answer", {**body, "id": "../x"}, **key)[0], 409)
        self.assertEqual(self.ask("POST", "/answer", body, **key)[0], 200)
        self.assertEqual(json.loads(self.ask("GET", "/notices", **key)[1])["alerts"]["stuck"]["answer"], "Stop It")

    def test_the_page_carries_the_key(self):
        status, page = self.ask("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn('id="store-key">key</script>', page)


if __name__ == "__main__":
    unittest.main()
