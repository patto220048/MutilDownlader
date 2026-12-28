import json
from pathlib import Path

from core import version


def test_version_info(tmp_path):
    b = version.make(Path(__file__).parent.parent)
    assert b["n"] > 0 and b["commit"] and b["ts"] > 0
    f = tmp_path / "b.json"
    f.write_text(json.dumps({"n": 40, "commit": "abc", "dirty": True, "ts": 1798431641}))
    i = version.info(f)
    assert i["build"] == "40+" and i["commit"] == "abc" and i["when"].endswith("2026 " + i["when"][-5:])
    assert version.info(tmp_path / "none.json")["build"] == ""
    f.write_text("broken")
    assert version.info(f)["build"] == ""
