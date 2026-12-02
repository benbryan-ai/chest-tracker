import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from chest_tracker.group import protocol

CONSOLE = Path(__file__).resolve().parent.parent / "console"
PAGE = (CONSOLE / "index.html").read_text(encoding="utf-8")
node = pytest.mark.skipif(shutil.which("node") is None, reason="needs Node to run the page's counting code")


def run_js(script: str):
    """Run a little script against the console page's counting code and return what it printed as JSON."""
    code = f"const c = require({json.dumps(str(CONSOLE / 'counter.js'))});\n{script}"
    out = subprocess.run(["node", "-e", code], capture_output=True, text=True, encoding="utf-8", timeout=30, check=True)
    return json.loads(out.stdout)


@node
def test_page_messages_match_protocol():
    result = run_js("""
      console.log(JSON.stringify({
        deltas: [1, 5, -1].map(n => c.deltaMessage(n)),
        stats: [c.statsMessage(1794000000, 5, 2), c.statsMessage(1794000000, 1, 0), c.statsMessage(1794000000, 3, 9)],
      }));""")
    for amount, text in zip((1, 5, -1), result["deltas"]):
        assert text == protocol.format_delta(amount) and protocol.parse_delta(text) == amount
    assert result["stats"][0] == protocol.format_match_stats(1794000000, 5, 3, 2, 0)
    assert result["stats"][1] == protocol.format_match_stats(1794000000, 1, 1, 0, 0)
    assert result["stats"][2] == protocol.format_match_stats(1794000000, 3, 0, 3, 0)  # broken can't exceed chests
    for text in result["stats"]:
        assert protocol.parse_match_stats(text) is not None


@node
def test_counting_flow():
    result = run_js("""
      const s = c.emptyState();
      c.tap(s, "o", 1000); c.tap(s, "b", 1010); c.tap(s, "o", 1020);
      const first = c.nextMessage(s);
      const out = { total: s.total, start: s.start, firstMessage: first.content };
      c.tap(s, "o", 1030);              // a tap while the first message is sending
      first.done(s);
      out.pendingAfter = s.pending;
      c.undo(s); c.undo(s);
      out.afterUndo = { total: s.total, pending: s.pending, taps: s.taps.length };
      c.endMatch(s);
      out.lines = s.lines;
      out.taps = s.taps.length;
      const empty = c.emptyState(); c.endMatch(empty); out.emptyLines = empty.lines;
      out.hooks = [c.validHook("https://discord.com/api/webhooks/123/abc-DEF_1"), c.validHook("https://evil.example/api/webhooks/1/a")];
      console.log(JSON.stringify(out));""")
    assert result["total"] == 3 and result["start"] == 1000
    assert result["firstMessage"] == protocol.format_delta(3)
    assert result["pendingAfter"] == 1
    assert result["afterUndo"] == {"total": 2, "pending": -1, "taps": 2}
    assert result["lines"] == [protocol.format_match_stats(1000, 2, 1, 1, 0)]
    assert result["taps"] == 0 and result["emptyLines"] == []
    assert result["hooks"] == [True, False]
    assert protocol.is_webhook_url("https://discord.com/api/webhooks/123/abc-DEF_1")


def test_page_is_installable_and_offline_ready():
    assert '<script src="counter.js">' in PAGE and 'rel="manifest"' in PAGE
    manifest = json.loads((CONSOLE / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert manifest["display"] == "standalone"
    for icon in manifest["icons"]:
        assert (CONSOLE / icon["src"]).is_file()
    worker = (CONSOLE / "sw.js").read_text(encoding="utf-8")
    for name in re.findall(r'"([\w.-]+\.(?:html|js|png|webmanifest))"', worker):
        assert (CONSOLE / name).is_file(), name
