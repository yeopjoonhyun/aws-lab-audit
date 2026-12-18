"""Build a standalone demo from the three repository fixtures only."""
import json
from itertools import combinations
from pathlib import Path

from aws_lab_audit.audit import compare

ROOT = Path(__file__).resolve().parents[1]


def demo():
    runs = []
    for source, minute, title in [
        ("before", "00", "정리 전"),
        ("before", "05", "재점검"),
        ("partial", "10", "일부 조회 실패"),
        ("after", "15", "정리 후"),
    ]:
        report = json.loads((ROOT / "examples" / f"{source}.json").read_text())
        if report["scope"] != {"account_id": "000000000000", "region": "ap-southeast-2", "project": "demo"}:
            raise ValueError("Only the synthetic demo scope is allowed")
        report["scanned_at"] = f"2026-11-27T07:{minute}:00+00:00"
        runs.append({"title": title, "report": report})
    pairs = {}
    for a, b in combinations(range(len(runs)), 2):
        changes = compare(runs[a]["report"], runs[b]["report"])
        if any(group.get("added") or group.get("changed") for group in changes.values()):
            raise ValueError("Demo supports unchanged, missing and unknown resources only")
        pairs[f"{a}-{b}"] = changes
    return {"runs": runs, "pairs": pairs}


def build():
    base = ROOT / "dashboard"
    html = (base / "index.html").read_text()
    data = json.dumps(demo(), ensure_ascii=False).replace("<", "\\u003c")
    html = html.replace("/*STYLE*/", (base / "style.css").read_text())
    html = html.replace("/*APP*/", (base / "app.js").read_text()).replace("/*DATA*/", data)
    out = ROOT / "dist" / "demo" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html)
    print(out)


if __name__ == "__main__":
    build()
