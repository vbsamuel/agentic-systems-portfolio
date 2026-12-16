"""Check tracked Markdown links, section targets and the repair introduction."""

import re
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


def headings(body: str) -> set[str]:
    """Return GitHub-style IDs for the simple ATX headings used here."""
    titles = re.findall(r"^#{1,6}\s+(.+)$", body, re.MULTILINE)
    return {re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-") for title in titles}


def check() -> None:
    """Resolve relative paths from the referring document, including nested guides."""
    paths = (
        subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
        .decode()
        .split("\0")
    )
    tracked = {(ROOT / name).resolve() for name in paths if name}
    docs = {p: p.read_text(encoding="utf-8") for p in tracked if p.suffix == ".md"}
    for doc, body in docs.items():
        if (
            doc == ROOT / "README.md"
            and "catalog" in "\n".join(body.splitlines()[:120]).lower()
        ):
            raise SystemExit("README introduction must focus on repair")
        prose = re.sub(r"^```.*?^```[ \t]*$", "", body, flags=re.MULTILINE | re.DOTALL)
        if len(re.findall(r"^# [^\n]+", prose, re.MULTILINE)) != 1:
            raise SystemExit(f"{doc.name} needs a single document title")
        rows = re.findall(r"^\|.*\]\(.*\|$", prose, re.MULTILINE)
        if len(rows) != len(set(rows)):
            raise SystemExit(f"{doc.name} repeats a navigation row")
        for link in re.findall(r"\]\(([^ )]+)\)", prose):
            url = urlsplit(link)
            if url.scheme or url.netloc:
                continue
            target = (doc.parent / unquote(url.path)).resolve() if url.path else doc
            if target.is_dir() and any(target in path.parents for path in tracked):
                target = target / "README.md"
                if not url.fragment:
                    continue
            if target not in tracked or not target.is_file():
                raise SystemExit(f"{doc.name} has a missing target {link}")
            if url.fragment and unquote(url.fragment) not in headings(
                docs.get(target, "")
            ):
                raise SystemExit(f"{doc.name} has a missing section {link}")
    print(f"Checked {len(docs)} Markdown documents")


if __name__ == "__main__":
    check()
