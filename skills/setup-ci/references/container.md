# Container

Files: `LIB/container/workflows/{ci,codequality,audit,release}.yml`,
`LIB/container/dependabot.yml`, and `pr-title.yml` from `LIB/universal`.
Background in `LIB/container/README.md`. There is no `fmt.yml`: hadolint in
`codequality.yml` stands in for it. "Build, test, lint, format" therefore
installs `ci.yml` and `codequality.yml`; "Security scanning" installs
`audit.yml`.

This directory is additive: a repository with a Dockerfile almost always has an
application language as well. If round one chose another language too, read
"Alongside a language" below before writing anything.

## Detect first

- **Dockerfiles:** `git ls-files '*Dockerfile' '*Dockerfile.*' '*Containerfile' '*.dockerfile'`,
  ignoring `.devcontainer/`, `vendor/`, `testdata/`, `test/fixtures/` and
  `examples/`. One → it is `DOCKERFILE` (as `./path`). Several → see
  "Several Dockerfiles" below.
- **`BUILD_CONTEXT`:** the Dockerfile's own directory, unless its `COPY` /
  `ADD` sources only make sense from somewhere else (`COPY go.mod ...` with
  `go.mod` at the root and the Dockerfile in `build/` → context `.`). Check
  where a `.dockerignore` sits too: it is read from the context root (or as
  `<Dockerfile>.dockerignore` beside the Dockerfile).
- **Base images:** `grep -inE '^\s*FROM\s' <Dockerfile>`. For each line, drop
  `--platform=...`, resolve `${VAR}` from the `ARG` default above it, and
  skip `scratch` and names that are earlier stages (`FROM builder`). Note
  which are unversioned (`:latest`, no tag, or a moving name like
  `stable-slim`, `lts`, `edge`) and which carry an `@sha256:` digest.
- **Architectures each base image has**, which bounds the platform question.
  Stages with `FROM --platform=$BUILDPLATFORM` run on the runner's own
  architecture and do not count.
  - Without Docker, for a Docker Hub image:
    `curl -s 'https://hub.docker.com/v2/repositories/library/<name>/tags/<tag>' | jq -r '[.images[] | select(.architecture != "unknown") | "linux/\(.architecture)\(if .variant then "/"+.variant else "" end)"] | unique | .[]'`
    (`library/` only for official images; otherwise `<user>/<name>`).
  - Any registry, with Docker:
    `docker buildx imagetools inspect <image:tag> --format '{{range .Manifest.Manifests}}{{.Platform.OS}}/{{.Platform.Architecture}}{{with .Platform.Variant}}/{{.}}{{end}} {{end}}'`;
    or with crane: `crane manifest <image:tag> | jq -r '.manifests[].platform | "\(.os)/\(.architecture)\(if .variant then "/"+.variant else "" end)"' | sort -u`.
    Ignore `unknown/unknown` entries (attestation manifests), and read
    `linux/arm64/v8` as `linux/arm64`.
- **Hard-coded architecture:** `grep -nE 'amd64|x86_64|aarch64|arm64' <Dockerfile>`.
  A download URL with a fixed architecture and no `TARGETARCH` / `TARGETPLATFORM`
  in the file will break every non-matching platform.
- **Build args:** `grep -nE '^\s*ARG\s' <Dockerfile>`. Ignore the automatic
  ones (`TARGETPLATFORM`, `TARGETOS`, `TARGETARCH`, `TARGETVARIANT`,
  `BUILDPLATFORM`, `BUILDOS`, `BUILDARCH`, `BUILDVARIANT`) and ones used
  only to choose a base image tag with a default. Note those with no default,
  any that look like a version (`VERSION`, `APP_VERSION`, `BUILD_VERSION`),
  and any that look like a secret (`*TOKEN*`, `*SECRET*`, `*PASSWORD*`,
  `*_KEY`, `NPM_AUTH*`).
- **What the image runs:** the final stage's `ENTRYPOINT`, `CMD`, `EXPOSE`
  and `HEALTHCHECK`. A Go/Rust/… binary as entrypoint with no `EXPOSE` is a
  CLI; `EXPOSE` or a server binary (`nginx`, `gunicorn`, `uvicorn`,
  `node server.js`, `java -jar`) is a server.
- **Stages:** `grep -inE '^\s*FROM\s.*\sAS\s' <Dockerfile>`. The workflows
  build the last stage. If a stage named `runtime`, `release`, `prod` or
  `final` is not the last one (a `test` or `dev` stage follows it), add
  `target: <that stage>` to every build step; decide this, do not ask.
- **Where the image is published today:**
  `git grep -nE '(ghcr\.io|docker\.io|registry\.hub\.docker\.com|\.dkr\.ecr\.|-docker\.pkg\.dev|gcr\.io|azurecr\.io|quay\.io)/' -- .github '*.md' '*compose*.y*ml' 'charts/' 'deploy/' 'k8s/'`,
  plus `docker pull` / `image:` lines. This pre-fills the registry question
  and decides what `audit.yml` scans.
- **Existing config:** `.hadolint.yaml` / `.hadolint.yml`, `.trivyignore`,
  `trivy.yaml` / `trivy-config.yaml`, `.dockerignore`. If `hadolint` is
  installed, run `hadolint <Dockerfile>` (or
  `docker run --rm -i hadolint/hadolint < <Dockerfile>` with Docker) to see
  what the first CI run will report.
- **Infrastructure files** trivy's config scan will pick up:
  `git ls-files '*.tf' '*compose*.y*ml' 'Chart.yaml' '*/Chart.yaml' '*.yaml' | head`.
  Vendored ones outside `vendor`, `node_modules`, `third_party` (a
  checked-in `.terraform/`, `charts/*/charts/` subcharts) go into
  `skip-dirs`.
- **Current base image versions**, only needed for an unversioned `FROM` (see
  Report extras); never from memory:
  - Distributions: `curl -sL https://endoflife.date/api/<product>.json | jq -r '.[0].latest'`
    (`alpine-linux`, `debian`, `ubuntu`; `-L` matters, `alpine`
    redirects to `alpine-linux`). For Ubuntu, take the newest LTS:
    `jq -r '[.[] | select(.lts)][0].latest'`.
  - Any Docker Hub image, newest tags in a series:
    `curl -s 'https://hub.docker.com/v2/repositories/library/<name>/tags?page_size=100&name=<prefix>' | jq -r '.results[].name'`.
  - The digest for a tag: `crane digest <image:tag>`, or
    `curl -s 'https://hub.docker.com/v2/repositories/library/<name>/tags/<tag>' | jq -r .digest`.

No tool versions are pinned as plain `env:` values in these workflows:
hadolint and trivy come from their actions, which the pinning script handles.
Do not add a `version:` input to the trivy action.

## Questions — CI (if "Build, test, lint, format" was chosen)

One AskUserQuestion call:

1. **Platforms** (multiSelect), header "Platforms". The answer goes into both
   `ci.yml` and `release.yml`, so ask it here even if only releases were
   chosen (then ask it in the release call instead). Offer only platforms
   every counted base image has; say in the question which ones a base image
   rules out, and warn if a hard-coded architecture was found.
   - "linux/amd64 (Recommended)" — native `ubuntu-latest`.
   - "linux/arm64 (Recommended)" — native `ubuntu-24.04-arm`, free on public
     repositories. On a private repository say arm runners are billed.
   - "linux/arm/v7 (QEMU, slow)"
   - "linux/ppc64le + linux/s390x (QEMU, slow)"
   Typed under Other: `linux/riscv64`, `linux/386`, `linux/arm/v6`; each
   goes in on `ubuntu-latest`.
2. **Smoke test**, header "Smoke test". Pre-select from what the image runs:
   - CLI: "Run it with --version, then --help (Recommended)" — the template
     as it is.
   - Server: "Start it and wait until it answers (Recommended)" — see Edits
     for what is written, which depends on `HEALTHCHECK` / `EXPOSE`.
   - Always offer "No smoke test" (a base or builder image nothing runs
     directly), and put the other kind second. A specific command
     (`validate --config /etc/x.yaml`) can be typed under Other.
3. **Build args**, header "Build args", only if `ARG`s with no default (other
   than version-like and secret-like ones) were found. Name them in the
   question:
   - "Leave unset (Recommended)" — the Dockerfile's own handling applies.
   - "Set values" — the user types `KEY=value` lines under Other.
   Never ask for a secret-like `ARG`; see Report extras.

Decide without asking:

- **`target:`** per "Stages" in Detect first.
- **hadolint threshold:** keep `failure-threshold: warning`. If the dry run
  above reported only `DL3008` (apt pin) or `DL3018` (apk pin), write
  `.hadolint.yaml` ignoring that rule, with the comment from
  `LIB/container/README.md`, and say so in the report. Anything else it
  reports goes in the report as "the first run will fail on: …".
- **trivy `skip-dirs`:** append any vendored directories found above to
  `"vendor,node_modules,third_party"`.

## Questions — security (if "Security scanning" was chosen)

One AskUserQuestion call:

1. **Severity floor**, header "Fail at":
   - "HIGH and CRITICAL (Recommended)"
   - "CRITICAL only" — for a large distribution-based image that would
     otherwise be red on day one.
   - "MEDIUM and above" — say it means a permanently red check on a Debian or
     Ubuntu base; only sensible on `scratch`, distroless or Alpine.
2. **Unfixed vulnerabilities**, header "Unfixed":
   - "Only report fixable ones (Recommended)"
   - "Report everything" — for a compliance audit, where unfixable CVEs have
     to be listed and accepted in `.trivyignore`.
3. **What to scan**, only if "Releases" was not chosen and Detect first found
   no published image:
   - "A fresh build on every run (Recommended)" — nothing is published to
     scan, so the scheduled runs build the image themselves.
   - "A published image" — the user types the reference
     (`registry/name:tag`) under Other.
   If a published image was found, use it without asking. If "Releases" was
   chosen, `IMAGE` and `TAG_TO_SCAN` follow the release answers.

## Questions — release (if "Releases" was chosen)

One AskUserQuestion call:

1. **Platforms**, only if the CI call did not already ask it: the same
   question as CI question 1.
2. **Registry**, header "Registry". Pre-select what Detect first found:
   - "GHCR, ghcr.io/<owner>/<repo> (Recommended)" — no secrets; the
     workflow's token is enough.
   - "Docker Hub" — needs a token secret; ask for the image name
     (`<user>/<repo>`, pre-filled lower-case) under Other if it cannot be
     detected.
   Say in the question that ECR, GAR or ACR can be typed under Other.
3. **Tags**, header "Tags":
   - "1.2.3, 1.2, 1 and latest (Recommended)" — the template.
   - "1.2.3 and latest only"
   - "1.2.3, 1.2 and 1, no latest" — for images people should never pull
     unpinned.
   The `sha-<commit>` tag stays in every case.
4. **Signing**, only on a private or internal repository, header "Signing":
   - "Drop the cosign signature (Recommended)" — a keyless signature is
     recorded in the public Rekor transparency log, which publishes the image
     name and the repository's identity.
   - "Keep it" — fine if the names are not secret.
5. **Attestation**, only on a private or internal repository, and only if
   `gh api orgs/<owner> --jq .plan.name` did not print `enterprise` (it
   fails for a user account or a non-owner; then ask). Header "Attestation".
   GitHub artifact attestations on a private repository need GitHub
   Enterprise Cloud; Advanced Security does not unlock them, so the Step 5
   GHAS answer does not decide this.
   - "Drop the GitHub attestation (Recommended)" — the BuildKit provenance
     and SBOM stay.
   - "Keep it — the organisation is on GitHub Enterprise Cloud"

## Edits

Every workflow that has them: `env.DOCKERFILE`, `env.BUILD_CONTEXT`.

`ci.yml`:
- `env.BUILD_ARGS`: the typed `KEY=value` lines as a YAML block scalar
  (`BUILD_ARGS: |`), or `""`.
- `build.strategy.matrix.include`: one `{ platform, runner }` row per chosen
  platform. `linux/amd64` → `ubuntu-latest`, `linux/arm64` →
  `ubuntu-24.04-arm`, everything else → `ubuntu-latest`. Uncomment the
  template's rows for arm/v7, ppc64le and s390x rather than writing new ones;
  delete the rows and the comment block for platforms not chosen (keep the
  comment if any QEMU row is in use).
- Smoke test step, by answer:
  - CLI: leave it.
  - A typed command: replace the `run:` body with
    `docker run --rm ci-build:test <command>` under `set -euo pipefail`.
  - Server: replace the step body, keeping its comment. With a
    `HEALTHCHECK`, wait for it; otherwise probe the first `EXPOSE`d port
    (any HTTP status counts as started); with neither, check it is still
    running after a few seconds:

    ```yaml
          - name: Smoke test
            run: |
              set -euo pipefail
              docker run -d --name smoke -p 8080:<port> ci-build:test
              for _ in $(seq 1 30); do
                # With a HEALTHCHECK: [ "$(docker inspect -f '{{.State.Health.Status}}' smoke)" = healthy ] && exit 0
                # Without, but with EXPOSE:
                curl -s -o /dev/null http://localhost:8080/ && exit 0
                # With neither: sleep 5; [ "$(docker inspect -f '{{.State.Running}}' smoke)" = true ] && exit 0
                [ "$(docker inspect -f '{{.State.Running}}' smoke)" = true ] || break
                sleep 2
              done
              echo "::error::The container did not come up."
              docker logs smoke
              exit 1
    ```
    Keep only the one probe line that applies.
  - "No smoke test": delete the step and say so in the report.
- `target:` on the Build step if decided above.

`codequality.yml`: `env.DOCKERFILE`; `skip-dirs` as decided. A
`trivy.yaml` at the repository root is read on its own; a trivy config
under any other name (`trivy-config.yaml`) needs
`trivy-config: <path>` on the "Scan the configuration" step. Leave the
weekly cron.

`audit.yml`:
- `env.IMAGE`: the release image (`ghcr.io/${{ github.repository }}` as the
  template has it for GHCR; `docker.io/<user>/<repo>` for Docker Hub), or the
  detected / typed published image.
- `env.TAG_TO_SCAN`: `latest`, unless the tag answer was "no latest": then the
  major-version tag (`1`, or `0` before 1.0.0), and say in the report that it
  has to be changed on every major release.
- `env.SEVERITY`: `HIGH,CRITICAL`, `CRITICAL`, or `MEDIUM,HIGH,CRITICAL`.
- "Report everything": `ignore-unfixed: false` on both trivy steps.
- `env.BUILD_ARGS`: the same value as in `ci.yml`. `target:` on "Build
  the pull request's image" if decided above.
- Cron: "Daily" keeps `27 7 * * *`; "Weekly" is `27 7 * * 1`.
- Docker Hub: the "Log in to the registry" step gets `registry: docker.io`,
  `username: ${{ vars.DOCKERHUB_USERNAME }}`,
  `password: ${{ secrets.DOCKERHUB_TOKEN }}`; `packages: read` can go. Any
  other registry: replace the login with that registry's, or delete it for a
  public image.
- "A fresh build on every run": delete the `if: github.event_name == 'pull_request'`
  lines on the buildx setup and on "Build the pull request's image", delete
  "Log in to the registry" and the "Normalise the image reference" step, set
  both `image-ref:` inputs to `audit-target:pr`, and delete `IMAGE` and
  `TAG_TO_SCAN` from `env`. Also delete `packages: read`.

`release.yml`:
- `build.strategy.matrix.include`: exactly the rows written to `ci.yml`
  (platform and runner). The two must stay identical.
- The build job's "Image metadata" step: leave its single
  `type=semver,pattern={{version}}` tag line whatever the tag answer. It
  only sets the version label; nothing is pushed under it.
- `env.BUILD_ARGS`: the same value as in `ci.yml`. If the Dockerfile has a
  version-like `ARG`, turn "Build and push by digest"'s
  `build-args:` into a block scalar holding `${{ env.BUILD_ARGS }}` and a
  second line `<ARG>=${{ needs.release-please.outputs.version }}` (decide,
  do not ask; workflow-level `env` cannot read `needs`). Same `target:`
  as CI.
- **Registry:**
  - GHCR: nothing to change.
  - Docker Hub: `REGISTRY: docker.io`, `IMAGE_NAME: <user>/<repo>`; in both
    login steps (in `build` and in `manifest`) `registry: ${{ env.REGISTRY }}`
    stays, `username: ${{ vars.DOCKERHUB_USERNAME }}`,
    `password: ${{ secrets.DOCKERHUB_TOKEN }}`. `packages: write` can go
    from both jobs.
  - ECR / GAR / ACR: set `REGISTRY` and `IMAGE_NAME`, and in both jobs put
    the cloud's OIDC credentials step before the login (by name:
    aws-actions/configure-aws-credentials then aws-actions/amazon-ecr-login;
    google-github-actions/auth with `token_format: access_token`;
    azure/login then `az acr login`), removing the GHCR login. Ask for the
    role ARN / workload identity provider / client IDs in a follow-up
    question; store them as repository variables, not inline. Pin the new
    actions with the pinning script like the rest.
- **Tags** (manifest job, "Tags" step):
  - "1.2.3 and latest only": delete the `{{major}}.{{minor}}` and `{{major}}`
    lines.
  - "no latest": delete `type=raw,value=latest`. Nothing else: "Create
    and push the manifest" reads the digest back through the first tag it
    pushed, not through `latest`.
- **Signing dropped:** delete the cosign installer step and "Sign the
  manifest". Keep `id-token: write` if the attest step stays.
- **Attestation dropped:** delete "Attest the build provenance" and
  `attestations: write` from the `manifest` job (the only job that has
  it). If signing was also dropped, delete `id-token: write` there too. The
  BuildKit provenance and SBOM stay.
- `release-please-config.json`: `release-type: simple`; `package-name` the
  image's last path element. If the Dockerfile hard-codes the version
  (`LABEL org.opencontainers.image.version="1.2.3"`, `ARG VERSION=1.2.3`),
  prefer the build arg above; otherwise add the Dockerfile to `extra-files`
  and put `# x-release-please-version` at the end of that line.

Private repository without GHAS (Step 5): `codequality.yml` and `audit.yml`
each spell out their fallback in `WHAT IT NEEDS`; apply it as written. The
attestation in `release.yml` is not part of this; it follows the
"Attestation" answer above.

`codeql.yml`: nothing for containers; CodeQL does not read Dockerfiles. Keep
`actions` and the application language's row.

`dependabot.yml`:
- The `docker` entry's `directory`: the Dockerfile's directory (`/` +
  path, no trailing `.`), not the build context.
- Uncomment the `ignore:` block with one entry per base image name found in
  the `FROM` lines (the name as written, without tag or digest), holding
  back `version-update:semver-major`. Decide this; the README recommends it,
  and a distribution or runtime major is a deliberate change. List them in
  the report.
- If a Compose file with `image:` lines exists, append a
  `package-ecosystem: docker-compose` entry with the same schedule, cooldown
  and labels as the `docker` entry, `directory` where the Compose file is.

## Several Dockerfiles

Ask which to build (multiSelect, header "Images"; up to 4 options, the root
`Dockerfile` first and Recommended; the rest can be typed under Other). Give
each a short `name` (its directory, or the suffix of `Dockerfile.<name>`).
Then:

- `ci.yml`: replace the `include`-only matrix with
  `image: [{ name, dockerfile, context }, …]` and
  `platform: [<chosen platforms>]`, keeping an `include:` list that maps each
  `platform` to its `runner` (include rows that match an existing platform
  add `runner` to every image on it). Use `matrix.image.dockerfile` /
  `matrix.image.context` in place of the env values, delete `DOCKERFILE` and
  `BUILD_CONTEXT` from `env`, and put `${{ matrix.image.name }}` in the job
  name.
- `codequality.yml`: make `hadolint` a matrix,
  `image: [{ name, dockerfile }, …]`; the SARIF `category` becomes
  `hadolint-${{ matrix.image.name }}` (categories must differ). `trivy-config` already scans the whole repository.
- `release.yml`: the same matrix in `build`; the artifact becomes
  `digest-${{ matrix.image.name }}-<slug>`; `manifest` gets a
  `matrix.image` over the names, downloads `digest-${{ matrix.image }}-*`,
  and pushes to `${IMAGE_NAME}/${{ matrix.image }}` (GHCR) or one Docker Hub
  repository per image. All images share one release-please version.
- `audit.yml`: a matrix over the images, `IMAGE` per image, SARIF category
  `trivy-image-${{ matrix.image.name }}`.
- `dependabot.yml`: `directories:` with every Dockerfile's directory.

## Alongside a language

- Name the files `container-ci.yml`, `container-codequality.yml`,
  `container-audit.yml` and change each `name:` to match.
- **Releases.** Every language `release.yml` already has a `release-please`
  job and a job called `build`. Do not install a second release workflow
  triggered by the tag: a tag or release created by release-please with
  `GITHUB_TOKEN` does not start other workflows, so it would never run.
  Instead merge the container jobs into the language's `release.yml`:
  rename `build` → `image-build` and `manifest` → `image-manifest` (and
  `needs: [release-please, build]` → `needs: [release-please, image-build]`),
  add `REGISTRY`, `IMAGE_NAME`, `DOCKERFILE`, `BUILD_CONTEXT` to that file's
  `env` (prefix them `IMAGE_` if any name is taken), and add `version` to
  the `release-please` job's `outputs` if it is missing. If the Dockerfile
  only copies a binary the language release built, make `image-build` need
  that job too and download its artifact instead of compiling again; say so
  rather than doing it silently if the Dockerfile compiles from source.
  `release-type` is the language's, not `simple`.
- `dependabot.yml`: Step 4 of SKILL.md merges the entries; the `docker`
  entry comes from here.

## Report extras

- Unversioned base image (`FROM x:latest`, no tag, `stable-slim`): Dependabot
  silently does nothing for it. Offer to pin the current version, fetched as
  in Detect first, with its digest (`FROM alpine:3.24@sha256:…`).
- A secret-like `ARG`: it is recorded in the image history and in the
  `mode=max` provenance. Offer to move it to `RUN --mount=type=secret,id=…`
  and a `secrets:` input on the build steps, as `LIB/container/README.md`
  describes.
- GHCR: the first push creates a private package even on a public
  repository; Package settings → Change visibility, once. Until the first
  release, `audit.yml` fails on pushes to `main` and on schedule; that is
  expected.
- Docker Hub: a `DOCKERHUB_USERNAME` repository variable and a
  `DOCKERHUB_TOKEN` secret (Docker Hub → Account Settings → Personal access
  tokens, read/write, not the account password); the repository must exist
  on Docker Hub first.
- hadolint findings from the dry run that will fail the first run, and the
  `.hadolint.yaml` written, if any.
- Server smoke test without `EXPOSE` or `HEALTHCHECK`: the test only proves
  the process stays up; offer to add a `HEALTHCHECK` to the Dockerfile.
- Branch protection: require the `build (<platform>)` checks and
  `hadolint`, not `trivy (image)` (it goes red on upstream advisories).
- Verifying a release: the `gh attestation verify` and `cosign verify`
  commands from `LIB/container/README.md`, with the real image name; offer
  the Kyverno policy if the user deploys to Kubernetes.
