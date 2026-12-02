#!/usr/bin/env python3
"""Re-pin the 'uses:' lines in GitHub workflow files.

Every action reference is rewritten as 'owner/repo@<40-char SHA> # <tag>', the
format the rest of this library uses and that Dependabot and pinact keep
honest. Which tag is chosen depends on --mode:

  keep     the version already in the file (only resolves the SHA)
  patch    newest release with the same major.minor   (v4.2.1 -> v4.2.9)
  minor    newest release with the same major         (v4.2.1 -> v4.7.0)
  latest   newest release, major bumps included        (v4.2.1 -> v6.0.0)

A pin never moves backwards. Releases younger than --min-age-days are skipped,
and so are drafts and pre-releases. References whose version is not a full
X.Y.Z (a moving 'v1' branch, say) are left exactly as they are.

Needs 'gh', logged in. Standard library only.

    python3 pin_actions.py --mode minor .github/workflows/*.yml
    python3 pin_actions.py --mode latest --dry-run --json .github/workflows/*.yml
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

USES = re.compile(
    r"^(?P<lead>\s*(?:-\s*)?uses:\s*)"
    r"(?P<action>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[^@\s]*)?)"
    r"@(?P<ref>[^\s#]+)"
    r"(?P<comment>\s*#\s*(?P<tag>\S+))?"
    r"(?P<rest>.*)$"
)
SHA = re.compile(r"^[0-9a-f]{40}$")
SEMVER = re.compile(r"^(?P<prefix>v?)(?P<maj>\d+)\.(?P<min>\d+)\.(?P<pat>\d+)$")
MAX_PAGES = 20


def gh(*args: str) -> str:
    out = subprocess.run(["gh", "api", *args], capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip() or "gh api " + " ".join(args) + " failed")
    return out.stdout


def parse(tag: str | None) -> tuple[int, int, int] | None:
    m = SEMVER.match(tag or "")
    return (int(m["maj"]), int(m["min"]), int(m["pat"])) if m else None


_releases: dict[str, list] = {}


def releases(repo: str, stop_below: tuple[int, int, int]) -> list:
    """(version, tag, published_at) for full-semver releases, newest first.

    Paged lazily: GitHub lists releases newest first, so paging stops once a
    page reaches versions below the one we already have. Repositories with no
    releases fall back to tags, which carry no date (min-age is not applied).
    """
    if repo in _releases:
        return _releases[repo]
    found: list = []
    for page in range(1, MAX_PAGES + 1):
        rows = json.loads(gh(f"repos/{repo}/releases?per_page=100&page={page}"))
        for r in rows:
            v = parse(r["tag_name"])
            if v and not r["draft"] and not r["prerelease"]:
                found.append((v, r["tag_name"], r["published_at"]))
        if len(rows) < 100 or any(v < stop_below for v, _, _ in found):
            break
    if not found:
        for page in range(1, MAX_PAGES + 1):
            rows = json.loads(gh(f"repos/{repo}/tags?per_page=100&page={page}"))
            found += [(parse(t["name"]), t["name"], None) for t in rows if parse(t["name"])]
            if len(rows) < 100:
                break
    found.sort(key=lambda x: x[0], reverse=True)
    _releases[repo] = found
    return found


_shas: dict[tuple[str, str], str] = {}


def sha_of(repo: str, ref: str) -> str:
    key = (repo, ref)
    if key not in _shas:
        _shas[key] = gh(f"repos/{repo}/commits/{ref}", "--jq", ".sha").strip()
    return _shas[key]


def choose(repo: str, current: str, mode: str, min_age: int) -> str:
    cur = parse(current)
    if mode == "keep" or cur is None:
        return current
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=min_age)
    for v, tag, published in releases(repo, cur):
        if published and dt.datetime.fromisoformat(published.replace("Z", "+00:00")) > cutoff:
            continue
        if mode == "patch" and v[:2] != cur[:2]:
            continue
        if mode == "minor" and v[0] != cur[0]:
            continue
        return tag if v > cur else current  # never downgrade
    return current


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["keep", "patch", "minor", "latest"], required=True)
    ap.add_argument("--min-age-days", type=int, default=7)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--json", action="store_true", help="print the changes as JSON")
    ap.add_argument("files", nargs="+", type=Path)
    args = ap.parse_args()

    changes, skipped, errors = [], [], []
    for path in args.files:
        lines = path.read_text().splitlines(keepends=True)
        dirty = False
        for i, line in enumerate(lines):
            body = line.rstrip("\n")
            m = USES.match(body)
            if not m or m["action"].startswith(("./", "docker:")):
                continue
            action = m["action"]
            repo = "/".join(action.split("/")[:2])
            ref, tag = m["ref"], m["tag"]
            # The version we are on: the comment for a SHA pin, the ref itself
            # for a tag reference ('@v4.2.1').
            current = tag if SHA.match(ref) else ref
            if parse(current) is None:
                skipped.append({"file": str(path), "line": i + 1, "action": action, "ref": current or ref,
                                "reason": "not a full X.Y.Z version; left as is"})
                continue
            try:
                target = choose(repo, current, args.mode, args.min_age_days)
                sha = sha_of(repo, target)
            except RuntimeError as e:
                errors.append({"file": str(path), "line": i + 1, "action": action, "error": str(e)})
                continue
            new = f"{m['lead']}{action}@{sha} # {target}{m['rest']}"
            if new != body:
                old_v, new_v = parse(current), parse(target)
                changes.append({
                    "file": str(path), "line": i + 1, "action": action,
                    "from": current, "to": target,
                    "major_bump": bool(old_v and new_v and new_v[0] > old_v[0]),
                })
                lines[i] = new + line[len(body):]
                dirty = True
        if dirty and not args.dry_run:
            path.write_text("".join(lines))

    if args.json:
        print(json.dumps({"changes": changes, "skipped": skipped, "errors": errors}, indent=2))
    else:
        for c in changes:
            flag = "  MAJOR" if c["major_bump"] else ""
            print(f"{c['file']}:{c['line']}  {c['action']}  {c['from']} -> {c['to']}{flag}")
        seen = set()
        for s in skipped:
            if (s["action"], s["ref"]) not in seen:
                seen.add((s["action"], s["ref"]))
                print(f"{s['action']}@{s['ref']}  skipped: {s['reason']}")
        for e in errors:
            print(f"{e['file']}:{e['line']}  {e['action']}  ERROR: {e['error']}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
