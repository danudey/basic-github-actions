# Node

Files: `LIB/node/workflows/{ci,codequality,fmt,audit,release}.yml`,
`LIB/node/dependabot.yml`, and `pr-title.yml` from `LIB/universal`.
Background in `LIB/node/README.md`.

## Detect first

Read `package.json` with `python3 -c 'import json; print(json.load(open("package.json")))'`
(or `node -p 'require("./package.json")'` if Node is installed). Everything
below comes from it unless a command is given.

- **`WORKING_DIRECTORY`:** the directory of the top-level `package.json`
  (`git ls-files '*package.json' ':!:**/node_modules/**'`). In a workspace this
  is the workspace root, never a member — see "Workspaces" below.
- **Package manager → `PACKAGE_MANAGER`**, in this order:
  1. `packageManager` field (`pnpm@10.12.1`, `yarn@4.9.2`, `npm@11.4.0`).
     Also note the exact version.
  2. The lock file next to `package.json`: `package-lock.json` → npm,
     `pnpm-lock.yaml` → pnpm, `yarn.lock` → yarn
     (`git ls-files package-lock.json pnpm-lock.yaml yarn.lock npm-shrinkwrap.json`
     from `WORKING_DIRECTORY`). Only committed lock files count.
  3. None, or more than one: ask (CI question 4).
- **Yarn flavour**, if yarn: `.yarnrc.yml` present or `packageManager`
  `yarn@2+` → Yarn 2+ ("Berry"); otherwise Yarn 1. For Berry also read
  `nodeLinker` in `.yarnrc.yml`: absent or `pnp` (or a committed
  `.pnp.cjs`) → Plug'n'Play; `node-modules` → a normal `node_modules`.
- **pnpm version**, if pnpm and no `packageManager`: `lockfileVersion` at the
  top of `pnpm-lock.yaml` (`head -1 pnpm-lock.yaml`): `'9.0'` → pnpm 9 or
  later (keep the template's major), `'6.0'` → `"8"`, `'5.4'` → `"7"`.
  `pnpm --version` if pnpm is installed locally is better still.
- **`engines.node`**, for the version matrix.
- **Current Node releases:**
  ```sh
  curl -s https://endoflife.date/api/nodejs.json | python3 -c 'import json,sys,datetime as d;t=d.date.today().isoformat();[print(r["cycle"],r["latest"],"LTS" if r["lts"] else "current","eol",r["eol"]) for r in json.load(sys.stdin) if r["eol"] is False or (r["eol"] is not True and r["eol"]>t)]'
  ```
  prints every line still in support, newest first, marked LTS or current.
- **Scripts:** `scripts.test`, `scripts.build`, `scripts.typecheck`. A
  `test` of `echo "Error: no test specified" && exit 1` (the `npm init`
  placeholder) counts as missing. Look for differently-named equivalents:
  `type-check`, `check-types`, `types`, `tsc`, `lint:types`; `test:unit`,
  `test:ci`.
- **TypeScript:** `tsconfig.json` plus `typescript` in `devDependencies`.
- **Library or application:** `"private": true` means it is never published
  (an app, or a workspace root). Otherwise note `name` (scoped if it starts
  with `@`), `version`, `files`, `publishConfig` (`access`, `registry`).
- **Already on npm?** `curl -s -o /dev/null -w '%{http_code}' https://registry.npmjs.org/<name>`
  (write a scope's `/` as `%2f`: `@scope%2fname`). `200` = published, `404`
  = never published.
- **Registry:** `publishConfig.registry`, and `registry=` /
  `@scope:registry=` lines in `.npmrc`. `https://npm.pkg.github.com` is
  GitHub Packages.
- **ESLint:** `eslint` in `devDependencies` and its version range; config
  file `eslint.config.{js,mjs,cjs,ts,mts,cts}` (flat) or `.eslintrc*` /
  `eslintConfig` in `package.json` (legacy).
- **Formatter:** `prettier` / `@biomejs/biome` in `devDependencies`;
  `.prettierrc*`, `prettier.config.*`, a `prettier` key in `package.json`;
  `biome.json` / `biome.jsonc`. If Node and the formatter are installed, check
  whether the tree is already clean: `npx prettier --check .` or
  `npx biome format .`.
- **Other `fmt.yml` steps:** whether there are Markdown files outside
  `.github/` and `node_modules/` (`git ls-files '*.md' ':!:.github/**'`) and a
  `.markdownlint*` / `.markdownlint-cli2.*` config; whether `package.json` is
  already sorted (`npx --yes sort-package-json@<SORT_PACKAGE_JSON_VERSION> --check`,
  with the version from `fmt.yml`, if Node is installed).
- **Workspaces:** `workspaces` in `package.json`, or `pnpm-workspace.yaml`.
- **Native addon:** `binding.gyp`, a `napi` key, or `node-gyp`,
  `node-addon-api`, `prebuildify`, `@napi-rs/cli` in any dependencies.
- **Tool versions** that live in `run:` lines or `env:` rather than `uses:`
  (the pinning script does not see them): `PNPM_VERSION`, `npm@12.2.3` in
  `release.yml`'s "Update npm" step, `@microsoft/eslint-formatter-sarif@3.1.0`
  in `codequality.yml`, `SORT_PACKAGE_JSON_VERSION` in `fmt.yml`, and
  `COREPACK_VERSION` (Yarn 2+ only) in every workflow. Newest release of a package at least 7 days old
  within a version prefix (`12.`, `12.2.`, or `''` for any):
  ```sh
  curl -s https://registry.npmjs.org/<package> | python3 -c 'import json,sys,datetime as d; p=sys.argv[1]; j=json.load(sys.stdin); c=(d.datetime.now(d.timezone.utc)-d.timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%S"); v=[(t,k) for k,t in j["time"].items() if k.startswith(p) and k[0].isdigit() and "-" not in k and t<c]; print(max(v)[1] if v else "none")' 12.
  ```
  (`npm`, `pnpm`, `corepack`, `sort-package-json`,
  `@microsoft%2feslint-formatter-sarif`), and
  the npm release's supported Node range:
  `curl -s https://registry.npmjs.org/npm/<version> | python3 -c 'import json,sys; print(json.load(sys.stdin)["engines"])'`.

## Questions — CI (if "Build, test, lint, format" was chosen)

One AskUserQuestion call:

1. **Node versions** (multiSelect), header "Node". One option per even (LTS)
   line still in support from the endoflife.date output, newest first, labelled
   with the major (`"26"`, `"24"`, `"22"`). Mark "(Recommended)" on every line
   `engines.node` admits; with no `engines`, on all of them. If `engines.node`
   admits a line that is already end-of-life (`>=18`), add it as an option
   saying "end-of-life, but package.json claims it". A supported odd "current"
   line can be typed under Other; say so. Never recommend an odd line.
2. **Test runners** (multiSelect): "ubuntu-latest (x86-64)",
   "ubuntu-24.04-arm", "macos-latest (arm64)", "windows-latest". Recommend all
   four on a public repository; on a private one recommend the two Linux
   runners and warn that macOS minutes cost 10× Linux. Mention that the OS
   matrix is what tests paths, case sensitivity and line endings; a native
   addon also makes the arm runner worth having.
3. **Matrix shape**, only if more than one runner and more than one Node line
   were chosen, header "Matrix":
   - "Every Node on Linux x86-64, newest elsewhere (Recommended)" — the
     template's `exclude` pattern.
   - "Every Node on every runner" — roughly ×(number of runners) the minutes.
4. **Package manager**, only if not detected (no lock file, or several):
   "npm (Recommended)" — or the one whose lock file is newest in
   `git log -1 --format=%cs -- <lockfile>` — then the other two. With no lock
   file, say that every workflow fails until one is committed, and offer to
   run the install in the report.

   If the package manager was detected, use this slot for **Formatter**
   instead (see below); otherwise put the formatter question in the
   follow-up call.

**Formatter** (header "Formatter"), only if it cannot be detected:
- Exactly one of Prettier / Biome present → use it, do not ask.
- Neither: "Prettier (Recommended)", "Biome", "No format check" (deletes the
  "Format check" step).
- Both: ask which is authoritative ("Prettier", "Biome"). Running both is the
  unwinnable check the header warns about; say in the report that the other
  should drop its formatting role.

Then, only if any of these apply, one follow-up AskUserQuestion call (at most
4 questions):

- **No ESLint** (not a devDependency, or no config): "Skip codequality.yml
  (Recommended)", "Install it, and set up ESLint from the README config" — then
  add `eslint`, `@eslint/js` (and `typescript-eslint` for TypeScript) as
  devDependencies and write `eslint.config.js` from `LIB/node/README.md`.
- **Yarn Plug'n'Play:** the workflows call `npx eslint`, `npx prettier`,
  `npx biome` and `npm install --no-save`, none of which resolve under PnP.
  "Switch to `nodeLinker: node-modules` in .yarnrc.yml (Recommended)", "Keep
  PnP and adapt the workflows" (see Edits).
- **No `test` script:** "Keep the Test step — it fails until a test script
  exists (Recommended)" (the README's deliberate choice), "Delete the Test
  step".
- **Existing code not formatter-clean** (only when the check above could be
  run): "Keep the check, and I'll run the formatter's write mode now
  (Recommended)", "Keep the check, fix it later", "Delete the Format check
  step".
- **Markdown present but `markdownlint` would fail** (no config, or
  `npx markdownlint-cli2 '**/*.md' '#node_modules' '#.github'` reports
  errors): "Delete the docs step (Recommended)", "Keep it; I'll fix the
  findings". With no Markdown at all, delete the step without asking.
- **`package.json` not sorted:** "Sort it now with
  `npx sort-package-json@<SORT_PACKAGE_JSON_VERSION>` and keep the check
  (Recommended)", "Delete the 'package.json is tidy' step".

Decide without asking:

- **`NODE_VERSION`** (every workflow): the newest line in the chosen matrix
  (an LTS line; never an odd one in codequality, fmt, audit or release). In
  `ci.yml` it also picks the coverage run and the `pack` job's Node. Never below 22 in `release.yml`: the pinned npm needs
  the Node range its `engines` gives (`^22.22.2 || ^24.15.0 || >=26` for 12.2.x),
  and npm trusted publishing needs a recent npm anyway.
- **Script names:** if `typecheck` is missing but an equivalent exists, change
  the step's script name to it (the README: change the step, not the script)
  — in both places in the step: the `package.json` lookup and the `$RUN`
  line.
  Same for `test` → `test:ci` / `test:unit` when `test` is missing. A
  TypeScript project with no type-check script at all: leave the step, and
  offer `"typecheck": "tsc --noEmit"` in the report.
- **`LINT_PATHS`:** `"."` for a flat config. Legacy `.eslintrc` on ESLint 8:
  `". --ext .js,.jsx,.ts,.tsx"` trimmed to the extensions present (the value
  is word-split on purpose, so flags work). Legacy config on ESLint 9: also
  add `ESLINT_USE_FLAT_CONFIG: "false"` to `env:`. ESLint 10 or later with
  legacy config: it will not run; say the config must move to
  `eslint.config.js` and offer to convert it.
- **`PNPM_VERSION`:** if `packageManager` names pnpm, delete `PNPM_VERSION`
  and the `version:` input from every pnpm setup step (the action reads
  `packageManager`; giving both can error), and add
  `package_json_file: <WORKING_DIRECTORY>/package.json` to those steps when
  `WORKING_DIRECTORY` is not `.`. Otherwise set the major detected from the
  lock file. For the round-one policy: "Library pins", "Latest patch" and
  "Latest minor" keep the major (the value is already a major range); "Newest
  release" moves to a newer major only if the user confirms — a pnpm major
  changes lockfile and settings defaults. Recommend adding a
  `packageManager` field in the report.
- **`npm@12.2.3`, `@microsoft/eslint-formatter-sarif@3.1.0`,
  `SORT_PACKAGE_JSON_VERSION` and `COREPACK_VERSION`:** follow the
  round-one action-version choice with the registry command above ("Library
  pins" keeps them; "Latest patch" uses prefix `12.2.`; "Latest minor" `12.`;
  "Newest release" any). Never cross a major silently: a new npm major can
  drop Node lines from its `engines`; check them against `NODE_VERSION`
  (and Corepack's `engines` against Node 22, which is what the hosted
  runners' own Node runs it with). Keep the `# zizmor: ignore[adhoc-packages]`
  comments.

## Questions — release (if "Releases" was chosen)

`"private": true` (an application): nothing goes to npm, and the tarball is
not a deliverable. Use `LIB/universal/workflows/release-please.yml` instead
of `release.yml` with `release-type: node` (it still bumps `package.json`),
ask nothing here, and say why in the report.

Otherwise one AskUserQuestion call:

1. **Publish to npm?** header "npm":
   - Public registry, package already published: "Yes, trusted publishing
     (Recommended)", "Yes, with an NPM_TOKEN secret", "No".
   - Never published (`404`): the same options, but say that trusted
     publishing is configured on the package's settings page, so the very
     first publish has to be done by hand (`npm publish` locally) or with a
     token, then switched.
   - GitHub Packages or another private registry: skip the question; these
     do not support npm trusted publishing, so use a token (see Edits).
2. **Attach to the GitHub release?** header "Release assets":
   "Signed tarball, checksums and SBOM (Recommended)", "No — npm only"
   (deletes `github-release`). If the answer to 1 was "No" and this is "No"
   too, use `LIB/universal/workflows/release-please.yml` instead.
3. **Access**, only for a scoped package (`@scope/name`) being published:
   "Public (Recommended)", "Restricted (paid npm org; no provenance)". If
   `publishConfig.access` is set, do not ask: use its value.
4. **Dist-tag**, only if `version` in `package.json` is a prerelease
   (`1.0.0-beta.2`): "next (Recommended)", "latest". Otherwise `NPM_TAG`
   stays `latest` without asking.

## Edits

Every workflow: `env.PACKAGE_MANAGER`, `env.WORKING_DIRECTORY`,
`env.PNPM_VERSION` (as decided; leave it for npm and yarn — it is ignored),
`env.NODE_VERSION`, `env.COREPACK_VERSION` (as decided for Yarn 2+; leave
it otherwise — the "Enable Corepack" steps only run for Yarn).

`ci.yml`:
- `test.strategy.matrix.os`: the chosen runners.
- `test.strategy.matrix.node`: the chosen majors as strings, oldest first
  (`["22", "24", "26"]`).
- `exclude`: "Every Node on Linux x86-64, newest elsewhere" → rebuild it as
  one `{ os: <runner>, node: "<n>" }` row for every runner except
  `ubuntu-latest` and every Node except the newest. "Every Node on every
  runner", or a single runner or a single Node → delete `exclude` and its
  comment.
- "Keep the coverage report" compares `matrix.node` with `NODE_VERSION`,
  so it follows that value. If `ubuntu-latest` was not chosen, change the
  `matrix.os` half to a runner that was.
- `pack` job: delete the whole job for a `"private": true` package.
- Script steps: "Type check" and "Build" skip themselves when the script is
  missing; delete one only to keep the file short, and rename as decided.
  "Test" — keep or delete per the answer.

`codequality.yml`: `LINT_PATHS` (and `ESLINT_USE_FLAT_CONFIG`) as
decided; the SARIF formatter version. Skipped → do not install it.

`fmt.yml`: `FORMATTER`. "No format check" → delete the "Format check"
step. Delete "docs" and "package.json is tidy" per the answers.

`audit.yml`: the cron from the schedule answer, keeping the minute offset.
`AUDIT_LEVEL`: `high`; `moderate` if the package is published to npm (it
ships to other people), said in the report. Keep `--omit=dev` / `--prod`
(the README explains why).

`release.yml`:
- `REGISTRY_URL`: from `publishConfig.registry` / `.npmrc`, else unchanged.
- `NPM_TAG`: from question 4.
- Publish "No" → delete the `publish` job (`github-release` does not need
  it). Release assets "No" → delete `github-release`.
- "With an NPM_TOKEN secret" → uncomment the `NODE_AUTH_TOKEN` line on the
  "Publish" step; keep the `npm` environment (put the secret there).
- GitHub Packages: `REGISTRY_URL: "https://npm.pkg.github.com"`; on the
  `publish` job add `packages: write` to `permissions`, add
  `scope: "@<owner>"` to its setup-node step, and set
  `NODE_AUTH_TOKEN: ${{ secrets.GITHUB_TOKEN }}`. Remove `--provenance` and
  `NPM_CONFIG_PROVENANCE` (not supported there). The package name must be
  scoped to the repository owner.
- Provenance needs a public repository and a public package: on a private or
  internal repository, or for "Restricted" access, remove `--provenance`
  from the publish command and the `NPM_CONFIG_PROVENANCE` line, or the
  publish fails.
- `NPM_ACCESS`: `public` by default; `restricted` for "Restricted". It
  overrides `publishConfig.access`, so set it to that value when it is set.
- Several packages or a pnpm/yarn `workspace:` dependency: see
  "Workspaces".
- `release-please-config.json`: `release-type: node`, `package-name` =
  `name` from `package.json`. release-please writes the version into
  `package.json` (and `package-lock.json`).

`codeql.yml`: enable `language: javascript-typescript`, `build-mode: none`.

`dependabot.yml`: the `npm` entry's `directory` = `/` +
`WORKING_DIRECTORY` (without a trailing `.`). The ecosystem is `npm` for
pnpm and Yarn as well.

## Yarn 2+ (Berry)

Every job that installs already has an "Enable Corepack" step before
setup-node. It runs only for `PACKAGE_MANAGER: "yarn"`, and only when
`WORKING_DIRECTORY` has a `.yarnrc.yml` or `package.json` has a
`packageManager` field; otherwise it leaves the runner's Yarn 1 in place. For
Berry, set `COREPACK_VERSION` in every file (see "Decide without asking").
If there is no `packageManager` field, recommend adding one in the report:
without it Corepack falls back to its own default Yarn, which works only when
`.yarnrc.yml` has a `yarnPath`.

Plug'n'Play, if the user kept it: in `codequality.yml` and `fmt.yml` replace
`npx eslint` / `npx prettier` / `npx biome` with `yarn eslint` /
`yarn prettier` / `yarn biome`; add `@microsoft/eslint-formatter-sarif` as a
devDependency and delete the "Install the SARIF formatter" step (an
`npm install --no-save` package is invisible to PnP).

## Workspaces

If `workspaces` or `pnpm-workspace.yaml` exists:

- `WORKING_DIRECTORY` stays the workspace root: the lock file and
  `cache-dependency-path` are there, and a member directory has no lock file.
- `ci.yml` script steps: if the root `package.json` has the script (often a
  turbo / nx / lerna wrapper), keep it. Otherwise the step's `package.json`
  lookup would skip it, so replace the step's `run:` with one line that runs
  it in every member:
  pnpm `pnpm -r run <script>`, npm `npm run <script> --workspaces --if-present`,
  Yarn 2+ `yarn workspaces foreach -A run <script>`, Yarn 1
  `yarn workspaces run <script>`.
- Ask one question, multiSelect: **which package is published** (one option
  per non-private member, up to 4; others can be typed). `release.yml`
  publishes one package: set `package-name` and the `packages` key in
  `release-please-config.json` to that member's path, and in `ci.yml`
  `pack` and `release.yml` `build` change the manager's line of the Pack
  step's `case` to pack only it:
  npm `npm pack --workspace <name> --pack-destination dist-pack`, pnpm
  `pnpm --filter <name> pack --pack-destination "$PWD/dist-pack"`, Yarn 2+
  `yarn workspace <name> pack --out "$PWD/dist-pack/%s-%v.tgz"` (in `ci.yml`
  use `.` / `$PWD` in place of `dist-pack` / `$PWD/dist-pack`). Several packages need release-please's
  `node-workspace` plugin and a publish per package; do not build that,
  say so in the report.
- `dependabot.yml`: `directory: /` covers a workspace; use the commented
  `directories:` list only if Dependabot misses members.

## Report extras

- No committed lock file: every workflow fails; offer to run the install and
  commit the lock file.
- Matrix and `engines.node` disagree (a dropped line still admitted, or no
  `engines` at all): offer to set `engines.node` to `>=<oldest chosen>`.
  Dependabot will not do it.
- npm publishing: create the `npm` environment (Settings → Environments),
  then npmjs.com → the package → Settings → Trusted publisher: this
  repository, workflow `release.yml`, environment `npm`. Token route:
  a granular token with publish rights as `NPM_TOKEN` in that environment;
  note its expiry date.
- Scoped public package without `publishConfig.access`: `NPM_ACCESS`
  passes `--access public` anyway, but offer to add it so a local
  `npm publish` agrees.
- No `files` field: the `pack` check passes but ships everything not in
  `.npmignore`; offer the README's `files` / `exports` block.
- ESLint installed but no `typescript-eslint` on a TypeScript project:
  offer the README's `recommendedTypeChecked` config.
- Formatter chosen on unformatted code: the first `fmt` run fails until the
  write mode is run and committed.
- A native addon: the release publishes one platform-independent tarball;
  prebuilt binaries need their own matrix (`LIB/node/README.md`
  "Architectures"), which this skill does not generate.
- pnpm in `codequality.yml`: `npm install --no-save` of the SARIF formatter
  runs npm over a pnpm tree, and fails on `workspace:` specifiers. If the
  first run fails there, add the formatter as a devDependency and delete that
  step.
