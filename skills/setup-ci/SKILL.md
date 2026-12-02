---
name: setup-ci
description: Add GitHub Actions workflows and a Dependabot config to a repository from the basic-github-actions library — CI, lint, format, audit, release, CodeQL, scorecard — asking the user what they want (languages, Rust MSRV, CI targets, release platforms) and pinning every action to a commit SHA at the version policy they choose. Use when someone wants CI, GitHub workflows, Dependabot, or release automation set up for a new or existing Go, Python, Rust, Node, Java, C/C++ (CMake), Zig or container project.
---

# Set up GitHub Actions from the basic-github-actions library

You are installing workflow templates into the user's repository (the current
working directory, not this library). The templates are bundled with this skill.

**The library root is `${CLAUDE_SKILL_DIR}/../..`.** Call it `LIB` below.
It holds one directory per language (`go`, `python`, `rust`, `node`,
`java`, `cmake`, `zig`, `container`) plus `universal`. Each has
`workflows/*.yml`, a `dependabot.yml`, and a `README.md`. If `LIB/universal`
does not exist, stop and tell the user the plugin install looks broken.

## Ground rules

- **Ask with the AskUserQuestion tool**, never with a plain-text question. Batch
  up to 4 questions per call; each has 2–4 options and the user can always
  type "Other". Put the recommended option first and add "(Recommended)" to
  its label. Pre-fill options from what you detected so most answers are one
  click.
- **Never ask what you can detect.** Read `Cargo.toml`, `go.mod`,
  `pyproject.toml`, `package.json` and so on first.
- **Every workflow file starts with a comment block** (`WHAT TO CHANGE`,
  `WHAT IT NEEDS`, `WHAT IT PRODUCES`). That block is the source of truth for
  what to edit. Read it for every file you copy, and apply each item either
  from an answer, from detection, or by leaving the default and listing it in
  the final report.
- **Keep the explanatory comments** in the copied files. Edit values, delete
  matrix rows or jobs, but do not strip the documentation.
- **Do not commit, push, or change repository settings.** Write files; the
  user reviews them.

## Step 1 — Inspect the repository (no questions yet)

Run these together:

- `git rev-parse --show-toplevel` — work from the repository root.
- Language markers: `Cargo.toml` → rust, `go.mod` → go, `pyproject.toml` /
  `setup.py` / `setup.cfg` → python, `package.json` → node, `pom.xml` /
  `build.gradle*` → java, `CMakeLists.txt` → cmake, `build.zig` → zig,
  `Dockerfile` / `Containerfile` → container. Check the root first, then one
  level down (a monorepo or a `WORKING_DIRECTORY` other than `.`).
- `ls .github/workflows .github/dependabot.yml` — existing files to avoid
  clobbering.
- `gh repo view --json nameWithOwner,visibility` — a private repository
  changes several files (see Step 5). If `gh` is missing or not logged in,
  say so; the pinning step needs it.
- `git tag --list 'v*' --sort=-v:refname | head -1` — an existing release
  version, for the release-please manifest.

## Step 2 — First round of questions

One AskUserQuestion call:

1. **Languages** (multiSelect). Detected languages first, marked
   "(Recommended)". If more than 4 candidates, offer the detected ones plus
   the closest others; the user can type the rest.
2. **What to install** (multiSelect). Exactly these four options:
   - "Build, test, lint, format (Recommended)" — the language's `ci.yml`,
     `codequality.yml`, `fmt.yml`, plus `universal`'s `workflow-lint.yml`.
   - "Security scanning" — the language's `audit.yml`, plus `universal`'s
     `codeql.yml`, `dependency-review.yml`, `scorecard.yml`.
   - "Releases" — the language's `release.yml` (and any other `release-*.yml`
     in that directory, after asking), `pr-title.yml`, and the two
     release-please JSON files. If none of the chosen languages has a
     `release.yml`, use `universal/workflows/release-please.yml` instead.
     Never install both: two release-please runs fight over one release PR.
   - "Dependabot" — `.github/dependabot.yml`.
3. **Action versions.** How to pin every `uses:`:
   - "Library pins (Recommended)" — keep the SHAs shipped with this library.
     They are moved to each action's latest release weekly, once that
     release is at least 7 days old.
   - "Latest patch" — newest vX.Y.* of the version the library uses.
   - "Latest minor" — newest vX.*.* of the version the library uses.
   - "Newest release" — includes major bumps, which can change an action's
     inputs; you will check each one.
4. Only if files already exist in `.github/workflows` with the same names, or
   `.github/dependabot.yml` exists: **Existing files** — "Skip existing
   (Recommended)", "Overwrite", "Show me each conflict". For
   `dependabot.yml`, "merge" means appending the missing `updates:` entries.

## Step 3 — Language-specific questions

For each chosen language, if `references/<language>.md` exists next to this
file, follow it: it lists the exact questions and edits. Otherwise build the
questions yourself from the `WHAT TO CHANGE` blocks of the files being
installed and from `LIB/<language>/README.md`:

- Ask only about values with real choices (a version matrix, target
  platforms, whether to publish to a registry). Settle the rest by detection
  (`WORKING_DIRECTORY`, binary or package name).
- Prefer multiSelect for matrices (OS runners, language versions, targets).
  Group related targets into one option when there are more than 4.
- Detect the current language versions instead of trusting your memory: for
  example `gh api repos/python/cpython/tags`, `gh api repos/golang/go/tags`, or
  the endoflife.date API (`curl -s https://endoflife.date/api/<product>.json`).

Then one more AskUserQuestion call for the cross-cutting settings that apply to
what was chosen (skip any that do not apply):

- **Starting version** for `.release-please-manifest.json`: the latest
  `v*` tag if one exists (Recommended), else `0.1.0`; "1.0.0" as an option.
- **Audit schedule**: "Weekly (Recommended)" or "Daily" (daily suits
  something people deploy, and containers already default to it).
- **Scorecard results public?** Only on a public repository: "Publish +
  badge (Recommended)" or "Keep private".
- **Dependabot lane**, only if the user chose "Latest patch" or "Latest
  minor": should Dependabot follow the same rule? "Yes (Recommended)" adds an
  `ignore` rule to the `github-actions` entry; "No" lets it propose every
  release.

## Step 4 — Write the files

- Workflows go to `.github/workflows/`, with the template's filename.
  `pr-title.yml` is identical in `universal` and in a few language
  directories; copy it once.
- **Several languages:** `ci.yml`, `fmt.yml` and so on would collide. Name
  them `<language>-ci.yml`, `<language>-fmt.yml`, …, change the workflow
  `name:` to match, and set each `WORKING_DIRECTORY`. Only one
  release workflow can own release-please. Ask which language's
  `release.yml` is the primary one. Merge each other language's build and
  publish jobs into that same file (rename them, e.g. `build` →
  `image-build`, so job names do not collide, and point their `needs:` at
  the primary `release-please` job). Do **not** trigger a second workflow
  from the release tag: a tag or release created by release-please with
  `GITHUB_TOKEN` does not start other workflows, so it would never run. If
  merging is too invasive, ask the user whether to skip the other release
  workflows instead.
- **Dependabot:** exactly one `.github/dependabot.yml`. Start from the first
  language's `dependabot.yml` (it already has the `github-actions` entry),
  then append the non-`github-actions` entries from each other language. Set
  each entry's `directory` to where that ecosystem's manifest lives. With
  no language, use `universal/dependabot.yml`.
- **Dependabot lane** (if chosen): add to the `github-actions` entry
  `ignore: [{dependency-name: "*", update-types: [...]}]` with
  `version-update:semver-major` for "Latest minor", and both
  `version-update:semver-major` and `version-update:semver-minor` for
  "Latest patch". Add a comment saying why.
- **release-please:** copy `release-please-config.json` and
  `.release-please-manifest.json` to the repository root. Set `release-type`
  from the table in `LIB/universal/README.md`, `package-name` to the
  project's name, and the manifest version to the chosen starting version.
- **CodeQL:** enable the matrix rows for the chosen languages with the
  `build-mode` the file's header gives; keep `actions`. Zig has no CodeQL
  support.
- Apply every `WHAT TO CHANGE` item, as described in Ground rules.

## Step 5 — Private repositories

If `visibility` is `PRIVATE` or `INTERNAL` and SARIF uploads are installed
(code quality, audit, CodeQL, workflow-lint, dependency-review, scorecard),
ask once: "Does this repository have GitHub Advanced Security?" If not, apply
each file's own fallback from its `WHAT IT NEEDS` block (for example
`publish_results: false` in scorecard, `advanced-security: false` on the
zizmor step) and skip CodeQL and dependency-review, telling the user why.

Also for a private repository, if a release workflow is installed:

- **Artifact attestations** (the attest steps) need GitHub Enterprise Cloud on
  a private repository; Advanced Security does not cover them. Check the
  owner's plan with `gh api orgs/<owner> --jq .plan.name` (a personal account
  has no Enterprise Cloud). Without it, delete the attest steps and say why.
- **Cosign keyless signatures** record the repository and workflow names in
  the public Rekor transparency log. Say so and ask whether to keep the
  signing steps; the language reference file may already cover it.

## Step 6 — Pin the actions

Unless the choice was "Library pins", run:

```sh
python3 "${CLAUDE_SKILL_DIR}/scripts/pin_actions.py" --mode <patch|minor|latest> .github/workflows/<each file you wrote>.yml
```

With "Library pins", run it with `--mode keep` anyway: it re-resolves every
SHA and errors on any that no longer exist.

Then:

- For every line the script marks **MAJOR**, read the action's release notes
  (`gh release view <tag> -R owner/repo`) and its `action.yml` at the new tag
  for renamed or removed inputs, and fix the workflow. If it is not safe to
  fix, re-pin that one action to its previous version and say so.
- References the script skips (a moving `v1` branch, for example) are left as
  the library has them; do not "fix" them.

## Step 7 — Check the result

Run whatever is available, and say which were not:

- `actionlint .github/workflows/*.yml`
- `uvx zizmor --persona regular .github/workflows/`
- `python3 -c 'import yaml,sys; [yaml.safe_load(open(f)) for f in sys.argv[1:]]' <files>`
  as a minimum if neither tool is installed.

Fix anything they report that your edits caused.

## Step 8 — Report

Keep it short. In this order:

1. The files written (skipped ones marked as skipped).
2. Pins that changed, from the script's output; major bumps first.
3. **What the user still has to do, by hand**, as a numbered list. Only the
   items that apply, taken from the `WHAT IT NEEDS` blocks and
   `LIB/universal/README.md` "First-time repository setup". Typically:
   squash-merge with the PR title as the commit message; Settings → Actions →
   "Allow GitHub Actions to create and approve pull requests" for
   release-please; the publish environment (`crates-io`, `pypi`, `npm`, …)
   and the registry's trusted-publisher entry; config files the workflows
   expect (`deny.toml`, `.golangci.yml`, `[tool.ruff]`, …), offering to
   create them from the language README.
4. One next action, such as: "Commit on a branch and open a PR to watch the
   workflows run."
