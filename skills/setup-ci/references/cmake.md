# C and C++ (CMake)

Files: `LIB/cmake/workflows/{ci,codequality,fmt,audit,release}.yml`,
`LIB/cmake/dependabot.yml`, and `pr-title.yml` from `LIB/universal`. Background
in `LIB/cmake/README.md`.

## Detect first

- **Project root (`SOURCE_DIR`):** `git ls-files '*CMakeLists.txt'`, keep the ones
  containing a `project(` call (`git grep -l 'project\s*(' -- '*CMakeLists.txt'`),
  and take the shallowest that is not under a vendored directory. Its
  directory is `SOURCE_DIR` (`.` at the root). If `pyproject.toml` uses
  `scikit-build-core` or `py-build-cmake`, the CMake project is a Python
  extension: Python owns the release (see SKILL.md, "Several languages").
- **Vendored code:** submodule paths (`git config -f .gitmodules --get-regexp '\.path$'`),
  and top-level directories named `third_party`, `thirdparty`, `3rdparty`,
  `vendor`, `extern`, `external`, `deps`, `contrib`. Everything below excludes
  these.
- **Own source directories** (for `LINT_PATHS` and `CHECK_PATH`):
  `git ls-files '*.c' '*.cc' '*.cpp' '*.cxx' '*.h' '*.hh' '*.hpp' '*.hxx' | cut -d/ -f1 | sort | uniq -c`,
  minus the vendored directories. Usually `src`, `include`, `lib`, `tests`/`test`,
  `examples`, `tools`. Sources sitting at the root itself count as `.`.
- **Languages and standard:** `LANGUAGES` in `project()` (C only, C++ only, both);
  `git grep -nE 'CMAKE_(C|CXX)_STANDARD|(c|cxx)_std_[0-9]+' -- '*CMakeLists.txt' '*.cmake' CMakePresets.json`.
  This sets `CPPCHECK_STD` in `codequality.yml`.
- **Executables vs library:** `git grep -nE '^\s*add_executable\s*\(' -- '*CMakeLists.txt' '*.cmake'`,
  ignoring targets under `test*/`, `bench*/`, `example*/` and vendored
  directories. The first argument is the target name. None, but
  `add_library` → a library (`add_library(x INTERFACE)` → header-only).
- **Install rules:** `git grep -nE '^\s*install\s*\(' -- '*CMakeLists.txt' '*.cmake'`.
  `release.yml` fails with an empty archive without them.
- **Tests:** `git grep -nE 'enable_testing|include\s*\(\s*CTest|add_test|gtest_discover_tests|catch_discover_tests|doctest_discover_tests' -- '*CMakeLists.txt' '*.cmake'`.
  Also look for a project-specific switch that gates them:
  `git grep -nE 'option\s*\(\s*\w*(TEST|WERROR|WARNINGS_AS_ERRORS)\w*' -- '*CMakeLists.txt'`.
- **Presets:** `CMakePresets.json` and the names of its `configurePresets`.
- **Old `cmake_minimum_required`:** `git grep --recurse-submodules -nE 'cmake_minimum_required\s*\(\s*VERSION\s+(2\.|3\.[0-4]([.)[:space:]]|$))'`.
  Every workflow installs the newest CMake through the get-cmake action
  (currently `gh api repos/Kitware/CMake/releases/latest --jq .tag_name`), and
  CMake 4 refuses a minimum below 3.5 — including inside a vendored
  submodule.
- **Dependencies:** `vcpkg.json` (and its `builtin-baseline`), `conanfile.txt` /
  `conanfile.py`, `git grep -nE 'FetchContent_Declare|ExternalProject_Add|CPMAddPackage'`,
  and system packages:
  `git grep -hoE '(find_package|pkg_check_modules)\s*\(\s*[A-Za-z0-9_:+-]+( +[A-Za-z0-9_:+-]+)?' -- '*CMakeLists.txt' '*.cmake'`.
  Ignore `Threads`, `GTest`/`Catch2`/`doctest` when FetchContent supplies them, and
  any marked `QUIET` without `REQUIRED`. None of the workflows installs
  anything; a `REQUIRED` system package fails every configure step.
- **Threads:** `git grep -lE 'find_package\s*\(\s*Threads|<thread>|std::(thread|jthread|async)|pthread_create|<omp\.h>'`.
- **POSIX-only code:** `git grep -lE '#\s*include\s*<(unistd|pthread|dlfcn|sys/socket|sys/mman)\.h>'`
  with no `git grep -l '_WIN32'` anywhere → it will not build with MSVC as is.
- **Formatting config:** `.clang-format`, `.clang-tidy`,
  `.cmake-format.{yaml,yml,json,py}`. clang-format's major version, first
  match wins: the `rev:` of a `mirrors-clang-format` hook in
  `.pre-commit-config.yaml`; a `clang-format-version` in an existing workflow;
  `clang-format --version` on this machine.
- **Tool versions** (plain env values, not `uses:` pins, so the pinning script
  does not see them):
  - `CPPCHECK_VERSION` in `codequality.yml`:
    `gh api 'repos/danmar/cppcheck/releases?per_page=100' --jq '.[] | select(.prerelease|not) | .tag_name'`.
  - Newest LLVM major: `gh api repos/llvm/llvm-project/releases/latest --jq '.tag_name | sub("llvmorg-"; "") | split(".")[0]'`.
  - Newest clang-format major the clang-format action can run (its
    `clang-format-version` default is the newest it ships), at the tag the
    action will be pinned to (the comment on its line in `fmt.yml`, or the
    newest release under the round-one policy):
    `gh api -H 'Accept: application/vnd.github.raw' 'repos/jidicula/clang-format-action/contents/action.yml?ref=<tag>' | grep -A3 'clang-format-version:'`.
- **Other ecosystems for Dependabot:** `.gitmodules`; `Dockerfile` /
  `Containerfile` (anywhere, via `git ls-files`).

## Questions — CI (if "Build, test, lint, format" was chosen)

One AskUserQuestion call:

1. **Test matrix** (multiSelect), header "Compilers". Maps onto the six
   rows of `ci.yml`'s `test` job:
   - "Linux GCC Release + Debug, Clang (Recommended)" → rows
     `linux gcc (Release)`, `linux gcc (Debug)`, `linux clang (Release)`.
   - "Linux arm64 GCC (Recommended)" → `linux arm64 gcc (Release)`.
   - "macOS Apple Clang (Recommended)" → `macos clang (Release)`.
   - "Windows MSVC (Recommended)" → `windows msvc (Release)`. Drop
     "(Recommended)" and say why in the description if the code is POSIX-only.
   Say in the question that "Windows arm64 MSVC" (`windows-11-arm`), "macOS
   Intel" (`macos-15-intel`) or a single row such as "Linux GCC Debug only"
   can be typed under Other. On a private repository, warn that macOS minutes
   cost 10× Linux and Windows 2×.
2. **Sanitizers** (multiSelect), header "Sanitizers":
   - "ASan + UBSan (Recommended)" → the `address,undefined` row.
   - "ThreadSanitizer" → the `thread` row. "(Recommended)" only if threads
     were detected; otherwise say it is only worth a row for threaded code.
   Nothing selected → delete the `sanitizers` job. If the user types
   "advisory" (or says the code has known findings), keep the job and add
   `continue-on-error: true` to it, as `LIB/cmake/README.md` suggests.
3. **clang-format version**, header "clang-format". Never cross a major
   silently: clang-format's output changes between majors.
   - A version was detected: "<detected major> — what your <source> uses
     (Recommended)". Then the template's `20` if different.
   - Nothing detected and no `.clang-format`: "<newest the action
     supports> (Recommended)", then "20 (library default)".
   Cap every option at the newest major the action supports; if the
   detected version is newer than that, say so and offer the newest
   supported one or pinning the action to a newer release.
4. **cmake-format**, only if there is no `.cmake-format.*` and no cmake-format
   pre-commit hook (with one, keep the `cmake-format` job without asking):
   - Existing CMake files: "Drop the cmake-format job (Recommended)" — say
     cmakelang has had no release since 2020 and its defaults will reformat
     most hand-written CMake. Then "Keep it; I'll run cmake-format -i".
   - A new project with almost no CMake yet: "Keep it (Recommended)", "Drop
     it".
   If `uvx` is available, run `uvx --from cmakelang cmake-format --check <files>`
   first; if the files are already clean, keep the job without asking.

**Dependencies** — a second AskUserQuestion call, only if a `REQUIRED`
system package, `vcpkg.json` or a Conan file was detected. One question, header
"Dependencies", listing what was found:
- System packages only: "Install them in each job with the OS package
  manager (Recommended)" — apt on Ubuntu, brew on macOS, `dnf` in the
  release's manylinux containers, vcpkg (preinstalled, `VCPKG_INSTALLATION_ROOT`)
  on Windows. "They are optional; I'll give the -D options that turn them
  off".
- vcpkg manifest: "Use the runners' preinstalled vcpkg (Recommended)",
  "Install them as system packages instead".
- Conan: "Run conan install before configure (Recommended)", "Install as
  system packages instead".
Ask the user under Other for package names you cannot map with confidence
(`find_package(OpenSSL)` → `libssl-dev` / `openssl` / `openssl-devel` is fine to
map yourself).

Decide without asking:

- **`SOURCE_DIR`, `LINT_PATHS`, `CHECK_PATH`**: from detection. Never the
  repository root when vendored code lives under it, unless excluded (see
  Edits).
- **`CMAKE_ARGS`**: start empty. Add a project test switch found above
  (`-DFOO_BUILD_TESTS=ON`) — the templates already pass `-DBUILD_TESTING=ON`;
  add `-DCMAKE_POLICY_VERSION_MINIMUM=3.5` if an old `cmake_minimum_required`
  was found (and say in the report that the real fix is raising it); add
  `--preset=<name>` only if a configure preset is clearly meant for CI (named
  `ci`, `dev`, `default`) — the `-B` and `-G` on the command line override its
  `binaryDir` and `generator`. Do not enable a "warnings as errors" option
  silently; mention it in the report.
- **`CTEST_ARGS`**: keep `--output-on-failure --timeout 300`. If no tests were
  detected, keep it and put the vacuous-pass warning in the report.
- **`CPPCHECK_VERSION`**: by the round-one action-version policy. "Library
  pins" keeps the template's value; "Latest patch" → newest `2.19.*` (cppcheck
  numbers its minors like majors: `2.19` → `2.19.1`); "Latest minor" /
  "Newest release" → newest `2.*` release. A `3.x` is a major: ask before
  taking it.
- **`CPPCHECK_STD`**: the detected C++ standard (`c++17`); for a C project
  or C sources too, add the C standard as a second space-separated value
  (`c11 c++17`, or `c11` alone for C only) — cppcheck keeps one standard per
  language. Nothing detected: leave `c++20`.

## Questions — release (if "Releases" was chosen)

One AskUserQuestion call:

1. **What to release**, header "Artifact":
   - One executable: no question, it is `BINARY_NAME`.
   - Several: one option per `add_executable` target (at most 4; the rest
     under Other). `BINARY_NAME` only names the archives — the archive holds
     everything `cmake --install` installs — so explain that, and that
     unwanted targets need `EXCLUDE_FROM_ALL` or no `install()` rule.
   - No executable (a library): "Tags and changelog only (Recommended)" → use
     `LIB/universal/workflows/release-please.yml` instead of `release.yml`;
     "Prebuilt archives of the installed library" → keep `release.yml`,
     `BINARY_NAME` = the `project()` name. Header-only: always the first,
     without asking.
2. **Release platforms** (multiSelect), only if `release.yml` is kept. Maps
   onto the `build` job's matrix rows:
   - "Linux x86_64 + aarch64, glibc 2.28 (Recommended)" → `linux-x86_64`,
     `linux-aarch64`.
   - "macOS arm64 (Recommended)" → `macos-arm64`.
   - "Windows x86_64 (Recommended)" → `windows-x86_64`. Not recommended for
     POSIX-only code.
   - "macOS x86_64 (Intel)" → `macos-x86_64`. Say `macos-15-intel` is the last
     Intel runner image.
   Say under Other: "macOS universal" (one arm64 + x86_64 binary built on
   `macos-latest`, replacing both macOS rows) and "Windows arm64"
   (`windows-11-arm`). No other Linux architecture is possible without a
   cross toolchain (see `LIB/cmake/README.md`).
3. **Version stamping**, header "Version":
   - `project(... VERSION x.y.z ...)` with an `x-release-please-version` marker
     already: no question.
   - `VERSION` without the marker: "Mark it and let release-please bump it
     (Recommended)", "Don't stamp".
   - No `VERSION`: "Add VERSION <starting version> to project() and stamp it
     (Recommended)", "Don't stamp". The value is the cross-cutting round's
     starting version.
4. **Extra files in each archive**: "README.md + LICENSE (Recommended)" —
   use the real names (`LICENSE.txt`, `COPYING`, `README.rst`); "Add more"
   (paths under Other). Only files that exist.

## Edits

`ci.yml`, `codequality.yml` and `release.yml`: `env.SOURCE_DIR` (`fmt.yml` and
`audit.yml` have none). `CMAKE_ARGS` is the same string in `ci.yml`,
`codequality.yml` and `release.yml`, except that a project test switch is
`=OFF` (or absent) in `release.yml`.

`ci.yml`:
- `test.strategy.matrix.include`: delete the rows not chosen, with their
  comments. Typed extras go in as new rows in the same shape:
  `{ name: windows arm64 msvc (Release), runner: windows-11-arm, build_type: Release }`
  (no `cc`/`cxx` for MSVC), `{ name: macos intel clang (Release), runner: macos-15-intel, cc: clang, cxx: clang++, build_type: Release }`.
- **"Set up MSVC" step** (msvc-dev-cmd, `if: runner.os == 'Windows'`): keep
  it while any Windows row remains — it picks `arm64` or `x64` from the
  runner, so a `windows-11-arm` row needs no change. No Windows row left →
  delete the step and its comment, and the "WHY THE WINDOWS ROWS NEED A
  SETUP STEP" paragraph in the header.
- `sanitizers.strategy.matrix.include`: delete the rows not chosen; none →
  delete the job and its comment.
- `CMAKE_ARGS`, `CTEST_ARGS`: as decided.

`codequality.yml`:
- `LINT_PATHS`: the own-source directories as plain paths relative to the
  repository root, prefixed with `SOURCE_DIR/` when that is not `.`. Never
  regexes: the "Run clang-tidy" step anchors them at the checkout itself.
- `CMAKE_ARGS`; `CPPCHECK_STD` (env, as decided); `CPPCHECK_VERSION` on the
  "Install cppcheck" step.
- Keep the cron; it is not tied to the audit schedule.

`fmt.yml`:
- `CHECK_PATH`: the main own-source directory (prefixed with `SOURCE_DIR/`).
  The "Check that CHECK_PATH exists" step fails the job when it is not a
  directory, so never leave `src` in a repository without one.
- "clang-format (include)" step: keep it if `include/` is own source and not
  already inside `CHECK_PATH`, else delete it. Add one step per further
  own-source directory (`tests`, `examples`, …), copying that step and its
  `hashFiles` guard.
- Sources at the root: `CHECK_PATH: "."`, delete the include step, and add
  `exclude-regex:` to the clang-format step with the vendored and build
  directories (a `grep -E` regex, `^\./(third_party|build)/`).
- `CLANG_FORMAT_VERSION`: the answer. Leave `fallback-style: LLVM` as it is;
  it only applies to files with no `.clang-format`.
- cmake-format: "Drop" → delete the `cmake-format` job (both its steps).
  Otherwise, if the vendored directories are not all in
  `^(build|out|third_party|vendor|extern)/`, extend that regex in both the
  "cmake-format" and "cmake-lint" steps.

`audit.yml`:
- No `.gitmodules` → delete the `submodules` job and its comment.
- Vendored or build directories with other names: add build directories
  only to the trivy step's `skip-dirs`; never vendored ones, they are what it
  scans.
- Do not create `.trivyignore`; mention it in the report.
- The cron from the schedule answer (Daily: `17 6 * * *`), keeping its minute.

`release.yml`:
- `BINARY_NAME`, `CMAKE_ARGS`, `EXTRA_FILES`.
- `build.strategy.matrix.include`: delete the rows not chosen, with the
  manylinux comment if both Linux rows go. Windows arm64 → add
  `{ name: windows-arm64, runner: windows-11-arm, container: "" }` (the name
  must start with `windows-` for the zip branch in "Package"). macOS
  universal → keep one row, `{ name: macos-universal, runner: macos-latest, container: "" }`,
  delete `macos-x86_64`, and in the Configure step's `case` change the
  `macos-*` branch to add `-DCMAKE_OSX_ARCHITECTURES=arm64;x86_64` after the
  deployment target. Every dependency must then be universal too.
- The manylinux image digests: the library refreshes them weekly, so
  "Library pins" keeps them as shipped. For any other action-version choice,
  run `python3 LIB/.github/tools/refresh-image-digests.py --min-age-days 7 .github/workflows/release.yml`
  after writing the file. Neither the pinning script nor Dependabot moves
  them; say so in the report.
- No job is deleted by these answers (`checksums` needs `build`, which always
  has at least one row). If no platform is chosen, use
  `LIB/universal/workflows/release-please.yml` instead.
- `release-please-config.json`: `release-type: simple`. Stamping chosen →
  `"extra-files": ["CMakeLists.txt"]` (the path of the top-level
  `CMakeLists.txt` relative to the repository root) and
  `# x-release-please-version` at the end of the line that holds the version —
  the `VERSION` line itself if `project()` spans several lines. Add
  `VERSION <starting version>` to `project()` first if it had none.

`codeql.yml`: enable `language: c-cpp`, `build-mode: autobuild`, `runner:
ubuntu-latest`. If CI needs dependency installs or `CMAKE_ARGS`, autobuild
will not reproduce them: use `build-mode: manual` and follow the worked
example at the bottom of `codeql.yml`, with the same install, configure and
build commands as `ci.yml`'s Linux GCC row. `SOURCE_DIR` not `.` → set
`source-root` on the init step.

`dependabot.yml`:
- `gitsubmodule` entry: keep it, `directory: /`, if `.gitmodules` exists;
  otherwise delete it with its comment.
- A Dockerfile and no "container" language chosen → uncomment the `docker`
  entry, `directory` = the Dockerfile's directory. With "container" chosen,
  its own entry is appended instead; do not add both.
- vcpkg, Conan and FetchContent have no ecosystem; say so in the report.

## Dependencies

Apply the dependencies answer, if one was asked:

- **System packages:** add a step "Install dependencies" right after
  checkout in `ci.yml`'s `test` and `sanitizers` jobs and `codequality.yml`'s
  `clang-tidy` job, branching on `runner.os` (`sudo apt-get install -y
  --no-install-recommends …`, `brew install …`, and on Windows
  `vcpkg install …:x64-windows` plus `-DCMAKE_TOOLCHAIN_FILE` on that row). In
  `release.yml`'s `build` job: `dnf install -y …-devel` on the Linux rows (the
  container runs as root; no `sudo`). Shared libraries from the system are
  then a runtime requirement of the released binary: say so, and suggest
  static linking for anything not universally installed.
- **vcpkg:** `CMAKE_ARGS` is expanded once by bash, so a `$VCPKG_INSTALLATION_ROOT`
  inside it is not expanded. Instead add
  `-DCMAKE_TOOLCHAIN_FILE="${VCPKG_INSTALLATION_ROOT}/scripts/buildsystems/vcpkg.cmake"`
  as its own line in each Configure step (`test`, `sanitizers`, `clang-tidy`,
  and the non-Linux release rows). The manylinux containers have no vcpkg:
  the Linux release rows need a step that installs `zip unzip` with `dnf`,
  clones vcpkg at the manifest's `builtin-baseline` into `$RUNNER_TEMP`, runs
  `bootstrap-vcpkg.sh`, and points the toolchain file there. Without binary
  caching every run builds the dependencies from source; mention it.
- **Conan:** a step running `pipx run conan install . --output-folder=build --build=missing`
  (after `conan profile detect`) before Configure, and
  `-DCMAKE_TOOLCHAIN_FILE=build/conan_toolchain.cmake` in `CMAKE_ARGS`. It
  must use the same build type as the row.
- **Optional:** add the user's `-D…=OFF` options to `CMAKE_ARGS`.

## Private repositories

On top of SKILL.md Step 5, without GitHub Advanced Security: in
`release.yml` delete the "Attest the build provenance" and "Attest the SBOM"
steps and the `attestations: write` permission; keep "Generate an SBOM" (it
is still uploaded). Mention that the cosign steps ("Sign the archive", and
"Combine and sign the checksums" in `checksums`) write the repository and
workflow name to the public Rekor transparency log; offer to delete them if
that is not acceptable, along with the `.sigstore` files in "Upload to the
release" and `checksums`.

## Report extras

- No `.clang-tidy`: offer to write the starting point from
  `LIB/cmake/README.md`, with `HeaderFilterRegex` set to the real own-source
  directories. Without it the clang-tidy job finds almost nothing.
- No `.clang-format`: offer to run `clang-format --style=llvm --dump-config > .clang-format`
  with the chosen major. On existing code, the first `fmt` run fails until
  the code is reformatted and committed; offer to run it.
- No `install()` rules and `release.yml` installed: offer the snippet from
  `LIB/cmake/README.md`; the release fails with "The install tree is empty"
  otherwise.
- No `enable_testing()`/`add_test()`: the test step passes having run nothing.
- `cmake_minimum_required` below 3.5 (own or vendored): the CMake 4 problem
  and the `CMAKE_POLICY_VERSION_MINIMUM` workaround, if added.
- An option like `FOO_WARNINGS_AS_ERRORS` exists: suggest turning it on in
  `ci.yml`'s `CMAKE_ARGS` once the matrix is green.
- `.trivyignore`, for known unfixable findings, each with a reason and a
  review date.
- vcpkg: raise `builtin-baseline` with `vcpkg x-update-baseline`; Conan:
  `conan graph outdated`; FetchContent: pin `GIT_TAG` to a SHA. Dependabot
  covers none of them.
- The manylinux digests in `release.yml` need refreshing by hand every
  few months; the script and command are under "Maintenance" in
  `LIB/cmake/README.md`. Offer to copy the script into the repository.
