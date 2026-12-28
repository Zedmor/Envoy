"""No network calls. Check split output, interruption and identity boundaries."""

import io
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))
from native import paginate
from stream import MODEL, Preview, dialogue, exchange

from lab.example_court import example, war_assembly


class TestStream(unittest.TestCase):
    def test_fragments(self):
        reply = {
            "lines": [
                {"role": "marshal", "speech": 'Берегите "дома".\nЗащита дорог.'},
                {"role": "spouse", "speech": "Of course."},
            ],
            "offer": "none",
            "reactions": {"marshal": 1, "spouse": -1},
        }
        text = json.dumps(reply)
        members = ["marshal", "spouse"]
        for i in range(len(text)):
            partial = dialogue(text[:i], members)
            for idx, (role, speech) in enumerate(partial):
                self.assertEqual(role, reply["lines"][idx]["role"])
                self.assertTrue(reply["lines"][idx]["speech"].startswith(speech))
        self.assertEqual(dialogue(text, members)[-1], ("spouse", "Of course."))
        self.assertFalse(dialogue(text, ["guest"]))

    def test_vote_hidden(self):
        body = '{"ballots":{"marshal":{"vote":"nay","reason":"The levy is thin."},"spouse":{"vote":"aye","reason":"I offer'
        self.assertEqual(
            dialogue(body, ["marshal", "spouse"]), [("marshal", "The levy is thin."), ("spouse", "I offer")]
        )
        self.assertEqual(dialogue(body, ["marshal"]), [("marshal", "The levy is thin.")])
        self.assertEqual(dialogue('{"reactions":{"marshal":1}}', ["marshal"]), [])

    def test_guest_counsel_streams_before_six_votes_without_disclosing_them(self):
        c = war_assembly()
        members = c.witnesses("council", "war")
        raw = json.dumps(
            {
                "counsel": {r: {"speech": 'Наши "поля".'} for r in c.war_guests()},
                "ballots": {r: {"vote": "nay", "reason": "Delay."} for r in c.members("council")},
                "reactions": dict.fromkeys(members, 1),
            }
        )
        self.assertEqual(dialogue(raw, c.members("council")), [])
        full = dialogue(raw, members)
        self.assertEqual(full, [(r, 'Наши "поля".' if r in c.war_guests() else "Delay.") for r in members])
        for i in range(len(raw)):
            for j, (r, phrase) in enumerate(dialogue(raw[:i], members)):
                self.assertEqual(r, members[j])
                self.assertTrue(full[j][1].startswith(phrase))

    def test_cancel_and_identity(self):
        c = example()
        view = Preview(c, "marshal")
        view.update('{"lines":[{"role":"marshal","speech":"Halt')
        self.assertEqual(view.read(c, "marshal"), [("marshal", "Halt")])
        self.assertEqual(view.read(c, "council"), [])
        c.ticket += 1
        self.assertEqual(view.read(c, "marshal"), [])
        view.cancel()
        self.assertTrue(view.cancelled)

    def test_heading_does_not_end_page(self):
        text = [("high", "what")] * 12 + [("P", "Steward"), ("high", "I agree")]
        self.assertEqual(paginate(text)[1], text[-2:])
        self.assertEqual([row for page in paginate(text) for row in page], text)

    def test_app_protocol(self):
        final = '{"lines":[{"role":"marshal","speech":"Agreed."}]}'
        item = {"type": "agentMessage", "id": "i", "text": final}

        def msg(method, **v):
            return {"method": method, "params": {"threadId": "t", "turnId": "k", **v}}

        events = [
            {"id": 1, "result": {}},
            {"id": 2, "result": {"account": {"type": "chatgpt"}}},
            {"id": 3, "result": {"thread": {"id": "t"}, "model": MODEL, "modelProvider": "openai"}},
            {"id": 4, "result": {"turn": {"id": "k"}}},
            msg("item/started", item=item),
            msg("item/agentMessage/delta", itemId="i", delta="wrong", turnId="other"),
            msg("item/agentMessage/delta", itemId="other", delta="wrong"),
            msg("item/plan/delta", itemId="i", delta="wrong"),
            msg("item/agentMessage/delta", itemId="i", delta=final[:24]),
            msg("item/agentMessage/delta", itemId="i", delta=final[24:]),
            msg("item/completed", item=item),
            msg("turn/completed", turn={"id": "k", "status": "completed"}),
        ]

        def play(data):
            proc = SimpleNamespace(stdin=io.StringIO(), stdout=map(json.dumps, data))
            return exchange(proc, "council", {}, output.append)

        output = []
        self.assertEqual(play(events), json.loads(final))
        self.assertEqual(output, [final[:24], final])
        calls = []
        tools = SimpleNamespace(
            definitions=[{"name": "court_family"}],
            call=lambda name, args: calls.append((name, args)) or {"records": []},
        )
        request = msg("item/tool/call", tool="court_family", arguments={"speaker": "spouse"})
        wrong = msg("item/tool/call", tool="court_family", arguments={}, turnId="old")
        messages = events[:4] + [dict(request, id=77), dict(wrong, id=78)] + events[4:]
        proc = SimpleNamespace(stdin=io.StringIO(), stdout=map(json.dumps, messages))
        self.assertEqual(exchange(proc, "private", {}, output.append, tools), json.loads(final))
        results = [json.loads(s) for s in proc.stdin.getvalue().splitlines()]
        self.assertEqual(calls, [("court_family", {"speaker": "spouse"})])
        self.assertTrue(next(r for r in results if r.get("id") == 77)["result"]["success"])
        self.assertIn("error", next(r for r in results if r.get("id") == 78))
        self.assertEqual(
            next(r for r in results if r.get("method") == "thread/start")["params"]["dynamicTools"],
            tools.definitions,
        )
        with self.assertRaises(RuntimeError):
            play(events[:-1])
        events[-1]["params"]["turn"]["status"] = "interrupted"
        with self.assertRaises(RuntimeError):
            play(events)
        events[2]["result"]["model"] = "another"
        with self.assertRaisesRegex(RuntimeError, "Astra"):
            play(events)
        events[1]["result"]["account"]["type"] = "apiKey"
        with self.assertRaisesRegex(RuntimeError, "ChatGPT"):
            play(events)
