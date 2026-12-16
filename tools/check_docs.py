"""Check local links and the README's repair-only introduction."""

import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
for doc in root.glob("*.md"):
    body = doc.read_text(encoding="utf-8")
    if (
        doc.name == "README.md"
        and "catalog" in "\n".join(body.splitlines()[:120]).lower()
    ):
        raise SystemExit("README introduction must focus on repair")
    for link in re.findall(r"\]\(([^ )]+)\)", body):
        if ":" not in link and not (root / link.split("#")[0]).exists():
            raise SystemExit(f"{doc.name} has a missing target {link}")
