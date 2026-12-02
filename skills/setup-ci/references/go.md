# Go

Files: `LIB/go/workflows/{ci,codequality,fmt,audit,release}.yml`,
`LIB/go/dependabot.yml`, and `pr-title.yml` from `LIB/universal`. Background
in `LIB/go/README.md`.

## Detect first

- **Modules:** `git ls-files '*go.mod' ':!:vendor/**'`. One → its directory
  is `WORKING_DIRECTORY` (`.` at the root). Several → see "Several modules"
  below.
- **`go` directive** in `go.mod` (`go 1.23` or `go 1.23.4`), and any
  `toolchain` line.
- **Current Go releases:** `curl -s 'https://go.dev/dl/?mode=json'` lists the
  two supported versions, newest first; the second is `oldstable`.
- **Main packages:** `go list -f '{{if eq .Name "main"}}{{.ImportPath}}{{end}}' ./...`
  from `WORKING_DIRECTORY`, if Go is installed. Otherwise
  `git grep -l '^package main$' -- '*.go' ':!:*_test.go'` and take the
  directories. Ignore `examples/`, `internal/tools/`, `tools.go`, and
  `hack/`. No main package means a library.
- **Version variable:** in each main package and in `internal/version`,
  `internal/build`, `pkg/version`, look for a package-level
  `var version string` / `var Version = "…"` (`git grep -nE '^\s*(var\s+)?[Vv]ersion\s*(string|=)'`).
  It has to be a `var`, not a `const`. `VERSION_VAR` is `main.version` for
  package main, otherwise the full import path plus the name
  (`github.com/you/tool/internal/build.Version`).
- **cgo:** `git grep -l 'import "C"' -- '*.go'`. Every cross-build and
  release row uses `CGO_ENABLED=0`; cgo code breaks that.
- **Existing config:** `.golangci.yml` / `.golangci.yaml`; whether the code
  is already gofumpt-clean (`go run mvdan.cc/gofumpt@latest -l .` if Go is
  installed — empty output means clean).
- **Tool versions** for `GOLANGCI_VERSION` and `GOFUMPT_VERSION` (not `uses:`
  pins, so the pinning script does not see them):
  `gh api repos/golangci/golangci-lint/releases/latest --jq .tag_name`,
  `gh api repos/mvdan/gofumpt/releases/latest --jq .tag_name`.

## Questions — CI (if "Build, test, lint, format" was chosen)

One AskUserQuestion call:

1. **Go version** for the main rows, header "Go version":
   - "stable (Recommended)" — always the newest release.
   - "<newest, e.g. 1.25>.x" — fixed minor, newest patch; reproducible, but
     you bump it by hand.
2. **Oldest Go to test**, header "Oldest Go". The extra Linux row that
   catches use of anything newer than you support:
   - If the `go` directive is older than `oldstable`: "Go <directive>.x, from
     go.mod (Recommended)" — the version you claim to support. Then
     "oldstable" and "None".
   - Otherwise: "oldstable (Recommended)", then "None".
3. **Test runners** (multiSelect): "ubuntu-latest (x86-64)",
   "ubuntu-24.04-arm", "macos-latest (arm64)", "windows-latest". Recommend
   all four on a public repository. Say in the question that
   `windows-11-arm` can be typed under Other. On a private repository, warn
   that macOS minutes cost 10× Linux.
4. **Cross-build targets** (multiSelect), header "Targets":
   - "Linux amd64, arm64, armv7 (Recommended)"
   - "Linux riscv64, ppc64le, s390x"
   - "macOS + Windows, amd64 and arm64 (Recommended)"
   - "FreeBSD amd64"
   Typed `goos/goarch` pairs (`netbsd/amd64`, `js/wasm`, `wasip1/wasm`) go in
   as they are; check them with `go tool dist list` if Go is installed. If
   nothing is selected, delete the `cross-build` job.

   **If cgo was detected**, ask this question differently: say that
   cross-building needs `CGO_ENABLED=0`, and offer "Drop cross-build; the
   test runners cover the native platforms (Recommended)", "Keep it, I'll
   make the cgo optional with build tags".

Decide without asking:

- **gofumpt:** keep `GOFUMPT: "true"` if there is no Go code yet or it is
  already gofumpt-clean. Otherwise ask one question: "gofumpt — stricter, and
  the first run will reformat files (Recommended)" or "plain gofmt".
- **Tool versions:** set `GOLANGCI_VERSION` and `GOFUMPT_VERSION` according
  to the action-version choice from round one: "Library pins" keeps the
  template's values; "Latest patch" / "Latest minor" / "Newest release" pick
  the newest release in that range (`gh api repos/<repo>/releases`).
  golangci-lint v1 configuration does not work with v2; never cross a major
  version silently.

## Questions — release (if "Releases" was chosen)

No main package (a library): Go modules are published by pushing a tag, so
there is nothing to build. Use `LIB/universal/workflows/release-please.yml`
instead of `release.yml`, ask nothing here, and say why in the report.

Otherwise one AskUserQuestion call:

1. **Which command to release**, only if there is more than one main
   package: one option per package (`./cmd/foo`). `release.yml` builds one
   binary; if the user wants several, turn `build` into a matrix over
   `{binary, package}` crossed with the platforms, keeping the archive naming,
   and say so in the report.
2. **Binary name:** the last element of the main package path (Recommended),
   or the module's last path element if different. Skip the question if they
   match.
3. **Release platforms** (multiSelect), same groups as the CI targets:
   - "Linux amd64, arm64, armv7 (Recommended)"
   - "Linux riscv64, ppc64le, s390x"
   - "macOS + Windows, amd64 and arm64 (Recommended)"
   - "FreeBSD amd64 + arm64"
4. **Version stamping:**
   - A version variable was found: "Stamp <VERSION_VAR> (Recommended)" or
     "Don't stamp".
   - None found: "Add `var version = \"dev\"` to <main package> and stamp it
     (Recommended)" or "Don't stamp". If chosen, add the variable (with the
     comment from `LIB/go/README.md`) and, if the program has no
     `--version` flag, mention that in the report rather than adding one.

## Edits

Every workflow: `env.WORKING_DIRECTORY`, `env.GO_VERSION`.

`ci.yml`:
- `matrix.os`: the chosen runners. `windows-11-arm` goes in as its own row
  (uncomment the template's line).
- `matrix.go: ["<go version>"]`.
- The oldest-Go `include` row: `go: "oldstable"`, `go: "1.23.x"` for a
  `go` directive, or delete the row and its comment for "None".
- `cross-build.strategy.matrix.include`: the chosen pairs, in the template's
  `{ goos: …, goarch: … }` form, with `goarm: "7"` on `linux/arm`. Move
  typed exotic targets out of the commented block rather than duplicating
  them.

`codequality.yml`: `GOLANGCI_VERSION` as decided above.
`fmt.yml`: `GOFUMPT`, `GOFUMPT_VERSION`.
`audit.yml`: `PACKAGES` stays `./...`; the cron from the schedule answer,
keeping its minute offset.

`release.yml`:
- `BINARY_NAME`, `MAIN_PACKAGE` (relative to `WORKING_DIRECTORY`, with
  `./`), `VERSION_VAR` (`""` for "Don't stamp"), `EXTRA_FILES` (only files
  that exist; `README.md LICENSE` by default).
- `build.strategy.matrix.include`: the chosen platforms.
- `release-please-config.json`: `release-type: simple`. Go has no version
  file for release-please to edit.

`codeql.yml`: enable `language: go`, `build-mode: autobuild`.

`dependabot.yml`: the `gomod` entry's `directory` = `/` +
`WORKING_DIRECTORY` (without a trailing `.`).

## Several modules

If there is more than one `go.mod`, ask which modules CI should cover
(multiSelect; the root module first, marked Recommended). Then follow
"Code in a subdirectory" in `LIB/go/README.md`: in `ci.yml`,
`codequality.yml`, `fmt.yml` and `audit.yml`, add a `module` matrix axis and
use `${{ matrix.module }}` wherever `env.WORKING_DIRECTORY` was used, including
`cache-dependency-path`. In `dependabot.yml`, replace `directory:` with a
`directories:` list of all of them. `release.yml` keeps the one module that
holds the released command.

## Report extras

- No `.golangci.yml`: offer to write the configuration from
  `LIB/go/README.md`. Without it, `codequality.yml` is barely more than
  `go vet`.
- `go.sum` not committed: say so; the workflows fail without it.
- gofumpt chosen on existing code: the first `fmt` run will fail until
  `gofumpt -w .` is run and committed. Offer to run it.
- For a v2 or later module, release-please tags `v2.0.0` but does not edit
  the `/v2` suffix in `go.mod`; that stays a manual step.
