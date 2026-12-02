#!/usr/bin/env python3
"""Refresh the quay.io image digests pinned in the example workflows.

pinact and Dependabot only see 'uses:' lines. A 'container:' pinned as
quay.io/OWNER/IMAGE@sha256:... is invisible to both, so this does the same
job for those: for each one, it picks the newest dated tag (2026.11.21-1)
that is at least --min-age-days old, and rewrites the line as

    quay.io/OWNER/IMAGE@sha256:<digest> # <tag>

Tags other than dated ones ('latest') are ignored: they move. Standard
library only.

    python3 .github/tools/refresh-image-digests.py --min-age-days 7 cmake/workflows/release.yml
"""

from __future__ import annotations

import argparse
import datetime as dt
import email.utils
import json
import re
import sys
import urllib.request
from pathlib import Path

PIN = re.compile(r"quay\.io/(?P<repo>[\w.-]+/[\w.-]+)@sha256:[0-9a-f]{64}(?: # \S+)?")
DATED = re.compile(r"^\d{4}\.\d{2}\.\d{2}-\d+$")


def parse_date(s: str) -> dt.datetime:
    d = email.utils.parsedate_to_datetime(s)
    # quay.io writes "-0000", which Python reads as "timezone unknown".
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def newest_tag(repo: str, min_age: int) -> tuple[str, str]:
    url = f"https://quay.io/api/v1/repository/{repo}/tag/?limit=100&onlyActiveTags=true"
    with urllib.request.urlopen(url, timeout=30) as r:
        tags = json.load(r)["tags"]
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=min_age)
    ok = [
        t for t in tags
        if DATED.match(t["name"]) and parse_date(t["last_modified"]) <= cutoff
    ]
    if not ok:
        raise SystemExit(f"{repo}: no dated tag at least {min_age} days old")
    best = max(ok, key=lambda t: tuple(int(x) for x in re.split(r"[.-]", t["name"])))
    return best["manifest_digest"], best["name"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--min-age-days", type=int, default=7)
    ap.add_argument("files", nargs="+", type=Path)
    args = ap.parse_args()

    cache: dict[str, tuple[str, str]] = {}
    for path in args.files:
        text = path.read_text()

        def repl(m: re.Match) -> str:
            repo = m["repo"]
            if repo not in cache:
                cache[repo] = newest_tag(repo, args.min_age_days)
            digest, tag = cache[repo]
            new = f"quay.io/{repo}@{digest} # {tag}"
            if new != m[0]:
                print(f"{path}: {repo} -> {tag}")
            return new

        new_text = PIN.sub(repl, text)
        if new_text != text:
            path.write_text(new_text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
