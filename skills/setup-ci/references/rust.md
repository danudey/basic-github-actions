# Rust

Files: `LIB/rust/workflows/{ci,codequality,fmt,audit,release,pr-title}.yml`,
`LIB/rust/dependabot.yml`. Background in `LIB/rust/README.md`.

## Detect first

- `WORKING_DIRECTORY`: the directory holding the top-level `Cargo.toml` (the
  workspace root for a workspace).
- `rust-version` in `Cargo.toml` (`[package]` or `[workspace.package]`).
- Binary targets: `cargo metadata --no-deps --format-version 1` and the
  `targets` with `kind` `bin`; failing that, `[[bin]] name`, then
  `src/main.rs` → the package name. No binary means a library.
- Current stable Rust: `gh api repos/rust-lang/rust/releases/latest --jq .tag_name`.
- `Cargo.lock` committed? (`git ls-files Cargo.lock`). Every workflow uses
  `--locked`; if it is missing, say so in the report.
- `rustfmt.toml` / `.rustfmt.toml` using `group_imports`,
  `imports_granularity` or `wrap_comments` → `fmt.yml` needs
  `TOOLCHAIN: "nightly"`. Decide this yourself; do not ask.
- `deny.toml`, `[lints.clippy]` in `Cargo.toml`.

## Questions — CI (if "Build, test, lint, format" was chosen)

One AskUserQuestion call:

1. **MSRV** (minimum supported Rust version), header "MSRV":
   - If `rust-version` is set: "<that version> (Recommended)" — from
     Cargo.toml.
   - Otherwise offer: "No MSRV" (deletes the MSRV row), "<stable minus 4
     minor versions>.0" (about six months back), "<stable minus 8>.0" (about a
     year). The user can type another.
2. **Toolchain** for the main rows: "stable (Recommended)" — tracks each
   release; or "<current stable, e.g. 1.91.1>" — exact, reproducible, but
   clippy and rustfmt will not gain new lints until you bump it.
3. **Test runners** (multiSelect), all four pre-listed:
   "ubuntu-latest (x86-64)", "ubuntu-24.04-arm", "macos-latest (arm64)",
   "windows-latest". Recommend all four for a public repository (the arm
   runner is free there). On a private repository, warn that macOS minutes
   cost 10× Linux.
4. **Cross-build targets** (multiSelect), header "Targets":
   - "Linux musl x86-64 + arm64 (Recommended)" →
     `x86_64-unknown-linux-musl`, `aarch64-unknown-linux-musl`
   - "Linux armv7 + riscv64" → `armv7-unknown-linux-musleabihf`,
     `riscv64gc-unknown-linux-musl`
   - "s390x + ppc64le" → `s390x-unknown-linux-gnu`,
     `powerpc64le-unknown-linux-gnu`
   - "WebAssembly" → `wasm32-unknown-unknown`, `wasm32-wasip1`
   Other target triples typed by the user go in as they are; check each with
   `rustc --print target-list` if rustc is installed. If nothing is selected,
   delete the `cross-build` job.

## Questions — release (if "Releases" was chosen)

One AskUserQuestion call:

1. **Binary name** — only if there is more than one binary target (options:
   each name). One binary: use it without asking. No binary: skip, and see
   question 2.
2. **Publish to crates.io?**
   - Library: "Yes, trusted publishing (Recommended)", "Yes, with an API
     token", "No".
   - Binary only: "No (Recommended)", "Yes, trusted publishing", "Yes, with
     an API token".
3. **Release platforms** (multiSelect), only if there is a binary:
   - "Linux musl x86-64 + arm64 (Recommended)"
   - "Linux armv7 + riscv64"
   - "macOS (arm64, x86-64, universal) (Recommended)"
   - "Windows x86-64 + arm64 (Recommended)"
4. **Extra files in each archive**: "README.md + LICENSE (Recommended)",
   "Add more" (then ask for paths in Other). Only list files that exist.

A library with no binary: keep `release-please` and `publish-crate` from
`release.yml`, delete `build`, `build-macos`, `checksums` and every
`needs:` reference to them. If the user also said "No" to crates.io, use
`LIB/universal/workflows/release-please.yml` instead of `release.yml`.

## Edits

`ci.yml`:
- `env.WORKING_DIRECTORY`, `env.TOOLCHAIN`; `matrix.toolchain: ["<toolchain>"]`.
- `matrix.os`: the chosen runners.
- MSRV `include` row: set `toolchain` to the MSRV as `"X.Y.Z"` (write
  `1.80` as `"1.80.0"`), or delete the row and its comment for "No MSRV".
  If the MSRV differs from `rust-version` in Cargo.toml, or Cargo.toml has
  none, set `rust-version = "X.Y"` in Cargo.toml and say so in the report —
  the two must agree.
- `cross-build.strategy.matrix.target`: the chosen triples. Wasm and
  `thumbv*` / `*-none-*` targets cannot link with zigbuild; for them add a
  matrix flag (for example `check: true`) and a step that runs
  `cargo check --locked --target …` instead of `cargo zigbuild`, skipping
  zig setup on those rows with `if:`.

`codequality.yml`, `fmt.yml`, `audit.yml`: `WORKING_DIRECTORY`, `TOOLCHAIN`
(nightly for fmt if detected above). Audit cron: from the schedule answer;
keep the minute offset from the hour.

`release.yml`:
- `BINARY_NAME`, `EXTRA_FILES`, `WORKING_DIRECTORY`, `TOOLCHAIN`.
- `build.strategy.matrix.include`: keep only the rows for the chosen Linux
  and Windows platforms. No Windows and no Linux → delete `build`.
  No macOS → delete `build-macos`. Then fix every `needs:` list that named a
  deleted job.
- crates.io: "No" → delete `publish-crate`. "API token" → replace the
  trusted-publishing auth step with `CARGO_REGISTRY_TOKEN: ${{ secrets.CARGO_REGISTRY_TOKEN }}`
  on the publish step, as the header describes.
- `release-please-config.json`: `release-type: rust`.

`codeql.yml`: enable `language: rust`, `build-mode: none`.

`dependabot.yml`: the `cargo` entry's `directory` = `/` + `WORKING_DIRECTORY`
(without a trailing `.`).

## Report extras

- No `deny.toml`: offer to run `cargo deny init`, or to write the starting
  point from `LIB/rust/README.md`. `audit.yml` does nothing useful without it.
- No `[lints.clippy]`: offer to add the table from `LIB/rust/README.md`.
- crates.io trusted publishing: create the `crates-io` environment, then
  crates.io → crate → Settings → Trusted Publishing → this repository,
  `release.yml`, environment `crates-io`. A crate that has never been
  published needs its first release done by hand with a token.
