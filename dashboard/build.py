"""Build a standalone demo from the three repository fixtures only."""
import json
import re
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from aws_lab_audit.audit import compare

ROOT = Path(__file__).resolve().parents[1]


# Changes to the public fixtures require a fresh review before publication.
APPROVED = {
    "before": "637bc89103d850b8dd1f1cf54edd7ca67d1e5c01ed5f456a0422f463f84f8c04",
    "partial": "eddb38399bce736e9d306546f2f0b21b2f3eac18a18c00f7e7bcd6349f9ca4f8",
    "after": "002f39b8d1971ce30b9956e732618860dc2554cba52f1dac1e16def7c5694d22",
}


def fixture(source):
    text = (ROOT / "examples" / f"{source}.json").read_text(encoding="utf-8")
    if sha256(text.encode()).hexdigest() != APPROVED[source]:
        raise ValueError("Unreviewed demo fixture")
    return json.loads(text)


def check_public(html):
    if any(number != "000000000000" for number in re.findall(r"[0-9]{12,}", html)):
        raise ValueError("Unexpected account number")
    if re.search(r"arn:aws|amazonaws\.com|amazoncognito\.com|(?:AKIA|ASIA)[A-Z0-9]{16}"
                 r"|-----BEGIN .*PRIVATE KEY|X-Amz-(?:Credential|Signature)|/Users/|/home/", html, re.I):
        raise ValueError("Unexpected deployment or credential marker")


def demo():
    runs = []
    for source, minute, title in [
        ("before", "00", "정리 전"),
        ("before", "05", "재점검"),
        ("partial", "10", "일부 조회 실패"),
        ("after", "15", "정리 후"),
    ]:
        report = fixture(source)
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


def build(destination=ROOT / "dist"):
    base = ROOT / "dashboard"
    html = (base / "index.html").read_text()
    data = json.dumps(demo(), ensure_ascii=False).replace("<", "\\u003c")
    html = html.replace("/*STYLE*/", (base / "style.css").read_text())
    html = html.replace("/*APP*/", (base / "app.js").read_text()).replace("/*DATA*/", data)
    out = destination / "demo" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    check_public(html)
    content = html.encode()
    out.write_bytes(content)
    archive = out.parent.parent / "amplify.zip"
    with ZipFile(archive, "w", ZIP_DEFLATED) as bundle:
        bundle.writestr("index.html", content)
    return out, archive


if __name__ == "__main__":
    print(*build(), sep="\n")
