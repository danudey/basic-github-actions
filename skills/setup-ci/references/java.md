# Java

Files: `LIB/java/workflows/{ci,codequality,fmt,audit,release}.yml`,
`LIB/java/dependabot.yml`, and `pr-title.yml` from `LIB/universal`. Background
in `LIB/java/README.md`.

## Detect first

- **Build tool and `WORKING_DIRECTORY`:**
  `git ls-files '*pom.xml' '*settings.gradle' '*settings.gradle.kts' '*build.gradle' '*build.gradle.kts'`.
  Gradle's root is the directory with `settings.gradle(.kts)` (or the only
  `build.gradle*`); Maven's root is the shallowest `pom.xml` — the others are
  normally its `<modules>`. That sets `BUILD_TOOL` (`maven` / `gradle`). Both
  tools, or several unrelated roots: see "Several builds" below.
- **Wrapper:** `git ls-files -s mvnw gradlew .mvn/wrapper/maven-wrapper.properties gradle/wrapper/gradle-wrapper.properties gradle/wrapper/gradle-wrapper.jar`
  (prefix the paths with `WORKING_DIRECTORY`). Mode `100755` is required: every
  step tests `[ -x ./mvnw ]`, so a wrapper committed as `100644` is silently
  skipped and the runner's own `mvn` / `gradle` is used. The Gradle version is
  in `distributionUrl` in `gradle-wrapper.properties`.
- **Java target T** (the oldest JDK the project claims), without a JDK:
  `git grep -nE 'maven\.compiler\.(release|source|target)|<release>|<java\.version>|sourceCompatibility|targetCompatibility|JavaVersion\.VERSION_|languageVersion|jvmToolchain|options\.release' -- '*pom.xml' '*.gradle' '*.gradle.kts' '*gradle.properties'`,
  plus `.java-version`, `.sdkmanrc`, `.tool-versions` if present. Normalise `1.8` /
  `VERSION_1_8` to 8. With Maven installed, `./mvnw -q help:evaluate -Dexpression=maven.compiler.release -DforceStdout`
  resolves inherited values (a Spring Boot parent sets it from `java.version`).
- **Toolchains:** Gradle `toolchain {` / `languageVersion` / `jvmToolchain(`,
  Maven `maven-toolchains-plugin`. With a toolchain the build compiles and tests
  on the toolchain's JDK whatever `setup-java` installs, which changes the JDK
  question below.
- **Current JDK releases:** `curl -s https://api.adoptium.net/v3/info/available_releases`
  gives `available_lts_releases`, `most_recent_lts` and
  `most_recent_feature_release`; `curl -s https://endoflife.date/api/eclipse-temurin.json`
  adds the end-of-life dates. Temurin has no macOS arm64 build of JDK 8
  (`curl -s 'https://api.adoptium.net/v3/assets/latest/8/hotspot?os=mac&architecture=aarch64&image_type=jdk'`
  returns `[]`); use the same query to check any other typed combination.
- **Gradle versus JDK:** the newest JDK row fails if the wrapper's Gradle is
  too old to run on it. Check `https://docs.gradle.org/current/userguide/compatibility.html`
  against the `distributionUrl` version; the current Gradle release is
  `curl -s https://services.gradle.org/versions/current`.
- **Distribution:** `org.graalvm.buildtools` (Gradle plugin `org.graalvm.buildtools.native`,
  Maven `native-maven-plugin`) means a native image → `graalvm` (Oracle GraalVM,
  under Oracle's licence) or `graalvm-community`. A vendor suffix in `.sdkmanrc`
  (`-tem`, `-amzn` → `corretto`, `-zulu`, `-graal`, `-graalce`) is a stated
  preference. Otherwise `temurin`.
- **Kotlin, JNI, Android:** `org.jetbrains.kotlin` in a build file (Spotless needs a
  `kotlin` block; CodeQL cannot use `build-mode: none`); native code
  (`git ls-files '*.c' '*.cpp' '*/jni/*'`, `System.loadLibrary`, a JNA dependency)
  is what makes the arm runner worth having; `com.android.application` /
  `com.android.library` means these templates do not fit — tell the user and skip
  Java rather than install workflows that cannot build it.
- **Library or application:** Maven `<packaging>` (`war`, or `pom` with
  `<modules>`), `spring-boot-maven-plugin`, `maven-shade-plugin` / `maven-assembly-plugin`
  with a `mainClass`; Gradle `application` or `org.springframework.boot` (an
  application) versus `java-library` (a library).
- **Version and coordinates:** the root pom's `<groupId>`, `<artifactId>`, `<version>`
  (note a `-SNAPSHOT` suffix); Gradle `version` / `group` in `gradle.properties` or the
  build script. For Central, whether the pom has `<name>`, `<description>`,
  `<url>`, `<licenses>`, `<developers>` and `<scm>` (Central rejects a release
  without them; Gradle: the `pom { }` block).
- **Existing config** (`git grep -n` over the build files):
  - SpotBugs: `spotbugs-maven-plugin` with `sarifOutput`; Gradle
    `com.github.spotbugs` with `sarif`.
  - PMD: `maven-pmd-plugin`; Gradle `id 'pmd'` or a bare `pmd` in `plugins { }`, and `de.aaschmid.cpd`
    (Gradle's `cpdCheck` task comes from that plugin).
  - Spotless: `spotless-maven-plugin` / `com.diffplug.spotless`, and whether its
    Maven config has a `<pom>` section; `sortpom-maven-plugin`.
  - Publishing: `central-publishing-maven-plugin` and its `<publishingServerId>`;
    `<distributionManagement>` repository `<id>`s and URLs (`oss.sonatype.org` /
    `s01.oss.sonatype.org` is the legacy OSSRH, which Sonatype has shut down);
    a `<profile><id>release</id>`; the `maven-gpg-plugin` version; Gradle
    `com.vanniktech.maven.publish`, `maven-publish`, `signing`,
    `withJavadocJar`, `withSourcesJar`.
  - `project.build.outputTimestamp` (reproducible builds).
  - `gradle.lockfile`, `gradle/verification-metadata.xml`, `gradle/libs.versions.toml`,
    `.trivyignore`, `dependency-check-maven` / `org.owasp.dependencycheck`.
- **Plugin versions** for anything you add to a build file (they are not `uses:`
  pins, so the pinning script does not see them). Maven Central:
  `curl -s https://repo1.maven.org/maven2/<group path>/<artifact>/maven-metadata.xml | grep -o '<release>[^<]*'`
  — for example `com/github/spotbugs/spotbugs-maven-plugin`,
  `com/h3xstream/findsecbugs/findsecbugs-plugin`, `com/diffplug/spotless/spotless-maven-plugin`,
  `org/sonatype/central/central-publishing-maven-plugin`,
  `org/apache/maven/plugins/maven-gpg-plugin`. Gradle plugins, same command on
  `https://plugins.gradle.org/m2/<id as path>/<id>.gradle.plugin/maven-metadata.xml`
  — for example `com/diffplug/spotless/com.diffplug.spotless.gradle.plugin`,
  `com/github/spotbugs/com.github.spotbugs.gradle.plugin`,
  `com/vanniktech/maven/publish/com.vanniktech.maven.publish.gradle.plugin`.

## Questions — CI (if "Build, test, lint, format" was chosen)

One AskUserQuestion call:

1. **JDK matrix**, header "JDK". Build the options from T and the live LTS
   list (examples assume T = 17, LTS 17/21/25, newest feature release 27):
   - "LTS from T up: 17, 21, 25 (Recommended)"
   - "LTS + newest feature release: 17, 21, 25, 27" — an early warning about
     the next LTS; the non-LTS row has to be bumped every six months.
   - "T and newest LTS only: 17, 25"
   - "T only: 17"
   Never offer a version below T. **With a toolchain** detected, say in the
   question that every row would still compile and test on the toolchain's
   JDK, and recommend "T only" instead; more rows only help if the build reads
   a property that overrides the test toolchain. If the wrapper's Gradle cannot
   run on the newest version offered, say so in that option's description.
2. **Test runners** (multiSelect): "ubuntu-latest (x86-64)",
   "ubuntu-24.04-arm", "macos-latest (arm64)", "windows-latest". Recommend all
   four on a public repository. On a private one, warn that macOS minutes cost
   10× Linux, and recommend the arm runner only if native code was detected.
   Say in the question that the other runners test only the oldest and newest
   JDK (the arm runner only the newest), and that "full matrix everywhere" or
   `windows-11-arm` can be typed under Other.
3. **Static analysis** (multiSelect), header "Analysis", for
   `codequality.yml`:
   - "SpotBugs + FindSecBugs (Recommended)" — bytecode bugs and security
     patterns, reported to code scanning.
   - "PMD + copy-paste detection (Recommended)" — annotations and a failing
     check.
   Mark an option "(already configured)" when detected. Nothing selected →
   do not install `codequality.yml` (CodeQL still covers Java) and say so. A
   chosen tool that is not configured gets the README snippet added to the
   build file (Gradle: the `pmd` plugin, without which `pmdMain` does not
   exist, plus `de.aaschmid.cpd` for `cpdCheck` — without it the job runs PMD
   alone and warns); say so in the option description.
4. **Formatter**, only if Spotless is not configured, header "Format":
   - "Spotless + google-java-format (Recommended)"
   - "Spotless + palantir-java-format"
   - "No formatting check" — do not install `fmt.yml`.
   Say that adding it means the first `fmt` run fails until
   `spotless:apply` / `spotlessApply` is run and committed. Kotlin code gets a
   `kotlin { ktlint() }` block as well.

Decide without asking:

- **`DISTRIBUTION`** from detection. GraalVM has no JDK below 17; drop such
  rows from the matrix and tell the user.
- **`JAVA_VERSION`** (`ci.yml`, where only the `reproducible` job reads it,
  `codequality.yml`, `fmt.yml`, `audit.yml`, `release.yml`; the same value in
  all five): keep `"21"` if it is in the chosen matrix and ≥ T; otherwise
  the lowest LTS in the matrix that is ≥ T and ≥ 17 (Spotless's formatters
  and current SpotBugs need 17). With a toolchain, T.
- **Plugin versions** added to build files follow the round-one action-version
  policy, measured from the version in `LIB/java/README.md`: "Library pins" uses
  the README's version; "Latest patch" / "Latest minor" / "Newest release"
  pick the newest from the metadata commands above within that range. Never
  cross a major version silently (Spotless Gradle 7 → 8 and SpotBugs Gradle
  5 → 6 both changed their DSL).
- **"pom is sorted" step** in `fmt.yml` (Maven only): keep it. It stands down
  by itself when `pom.xml` has a Spotless `<sortPom>` section (the README's
  configuration does), and otherwise runs sortpom with `SORTPOM_ARGS`
  (Spotless's defaults plus sorted dependencies). If `sortpom-maven-plugin` is
  already configured in the pom, its `<configuration>` wins over
  `SORTPOM_ARGS`; leave both alone. Delete the step only for a Gradle build or
  if the user declined formatting checks.
- **`SEVERITY`** stays `HIGH,CRITICAL`; no `.trivyignore` is created. The
  commented `dependency-check` job stays commented; if dependency-check is
  already in the build, mention the job in the report.

## Questions — release (if "Releases" was chosen)

One AskUserQuestion call:

1. **Where to publish**, header "Publish". Order the options by what was
   detected:
   - Library on a public repository: "Maven Central (Recommended)", "GitHub
     Packages", "GitHub release only".
   - Library on a private repository: "GitHub Packages (Recommended)",
     "GitHub release only", "Maven Central".
   - Application: "GitHub release only (Recommended)" — the jars, signed and
     attested, on the GitHub release; "GitHub Packages"; "Maven Central".
   Say that Central is the only one that needs stored secrets (a Central
   Portal user token and a GPG key), and that GitHub Packages makes every
   consumer authenticate, even for a public package.
2. **Publishing setup**, only for Maven Central when it is not already
   configured:
   - Maven: "Add central-publishing-maven-plugin and a `release` profile to
     pom.xml (Recommended)", "I'll configure it myself". If legacy OSSRH URLs
     were detected, say in the question that OSSRH no longer accepts uploads
     and the migration is required either way.
   - Gradle: "Add the com.vanniktech.maven.publish plugin (Recommended)" — it
     provides the `publishToMavenCentral` task the workflow runs; "I'll provide
     `publishToMavenCentral` myself".
   For GitHub Packages with Gradle and no `publishing { repositories { } }` entry,
   ask instead: "Add a GitHub Packages repository to the publishing block
   (Recommended)", "I'll configure it myself".

Decide without asking:

- **Snapshots** (Maven only): release-please's `maven` type opens a follow-up
  pull request bumping to the next `-SNAPSHOT` after every release. Keep that
  if the pom version ends in `-SNAPSHOT`; otherwise set `"skip-snapshot": true`.
- **Starting version:** if the pom says `1.3.0-SNAPSHOT` and there is no tag,
  the "last released" version for the cross-cutting question is the one before
  it, not `1.3.0`; mention that when offering the options.

## Edits

Every workflow: `env.BUILD_TOOL`, `env.WORKING_DIRECTORY`, `env.DISTRIBUTION`,
and `env.JAVA_VERSION` (every workflow has it; in `ci.yml` only the
`reproducible` job reads it).

`ci.yml`:
- `matrix.java`: the chosen versions as quoted strings, oldest first.
- `matrix.os`: the chosen runners; a typed `windows-11-arm` goes in as its own
  row (check Temurin has a Windows arm64 build of each version with the
  adoptium assets query; exclude the ones it lacks).
- `matrix.exclude`: regenerate it from the template's rule rather than editing
  the 17/21 entries by hand. With O the oldest and N the newest chosen
  version: on `macos-latest` and `windows-latest` exclude every version except O and
  N; on `ubuntu-24.04-arm` exclude everything except N; nothing on
  `ubuntu-latest`. If O is 8, also exclude `{ os: macos-latest, java: "8" }` and
  keep the next-oldest there instead (no Temurin arm64 macOS build). Drop
  entries for runners not chosen. An empty list → delete `exclude:` and its
  comment; "full matrix everywhere" → the same.
- `reproducible` job: leave it. It reads the env values, uses the
  wrapper-or-binary fallback, and handles both tools (Maven:
  `artifact:check-buildplan`; Gradle: builds twice and compares jar hashes).
  It stays gated on the `REPRODUCIBLE_BUILD` repository variable.

`codequality.yml`: delete the `spotbugs` or `pmd` job the user did not choose. Keep
the cron. Add the chosen tools' configuration from `LIB/java/README.md` to the
build file if missing (Gradle Kotlin DSL: translate the Groovy snippets).

`fmt.yml`: the "pom is sorted" step as decided above; `SORTPOM_ARGS` unchanged. Leave the Gradle-only steps;
they are gated on `BUILD_TOOL`. Add the Spotless configuration from the README if
chosen, with `palantirJavaFormat()` / `<palantirJavaFormat/>` in place of
google-java-format for that answer.

`audit.yml`: the cron from the schedule answer, keeping its minute offset.

`release.yml`:
- `build` job, "Build the artifacts" step:
  - Gradle: `javadocJar sourcesJar` only exist with
    `java { withJavadocJar(); withSourcesJar() }`. Add that block for Central or
    GitHub Packages if missing; for "GitHub release only" remove the two task
    names instead.
  - Maven, "GitHub release only": remove `source:jar javadoc:jar` (only Central
    requires them, and javadoc errors in application code would fail the
    release).
- **Maven Central:** keep `publish-central`.
  - Maven: `server-id: central` must equal `<publishingServerId>` (or the
    `<distributionManagement>` repository `<id>`); change `server-id` to match what
    is there rather than editing the pom. `maven-gpg-plugin` must be 3.2.0 or newer
    (the template's `gpg-passphrase-env-var` becomes `gpg.passphraseEnvName`,
    which older versions ignore): if the pom pins an older one, raise it and
    list that among the build-file changes. No `release` profile → add the README's profile (with the
    plugin added if that was the answer), or, if signing is already in the main
    build, drop `-Prelease` from the Publish step.
  - Gradle: the Publish step already passes the credentials and signing key
    as `ORG_GRADLE_PROJECT_*` variables; no workflow edit. The plugin only
    uploads a deployment unless the build has `publishToMavenCentral(true)`
    (Kotlin DSL: `automaticRelease = true`) or
    `mavenCentralAutomaticPublishing=true`; add the former when adding the
    plugin, and if an existing build lacks both, say in the report that each
    release must be published by hand on the Central Portal.
- **GitHub Packages:** delete `publish-central` and uncomment
  `publish-github-packages` (including the comment block above it) *before*
  running the pinning script, so its `uses:` lines are pinned too. The job
  handles both tools as it stands. Maven: the pom needs a
  `<distributionManagement>` repository with `<id>github</id>` and
  `https://maven.pkg.github.com/OWNER/REPO`. Gradle: the
  `publishing { repositories { maven { … } } }` entry needs that URL, with
  credentials from the `GITHUB_ACTOR` and `GITHUB_TOKEN` environment variables
  (both set in the job).
- **GitHub release only:** delete `publish-central`. No other job `needs:` it.
  `github-release` stays for every answer.
- Private repository without Advanced Security: delete the "Attest the build
  provenance" and "Attest the SBOM" steps and `attestations: write`; keep
  `id-token: write` for the cosign signature.
- `release-please-config.json`:
  - Maven: `release-type: maven` (it rewrites the version in every
    `pom.xml` of a multi-module build), plus `"skip-snapshot": true` as decided.
  - Gradle: release-please has no Gradle type. Use `release-type: simple`, put the
    file holding `version` (usually `gradle.properties`) in `extra-files`, and
    mark it. In `gradle.properties` use the block form, a
    `# x-release-please-start-version` line before the version line and
    `# x-release-please-end` after it: a `.properties` file has no end-of-line
    comments, so an inline marker would become part of the version. In a build
    script, `// x-release-please-version` at the end of the line works. No
    version anywhere → add `version=<starting version>` to `gradle.properties`.
    `simple` updates a `version.txt` only if one already exists; it does not
    create one.

`codeql.yml`: enable `language: java-kotlin`, `build-mode: autobuild`.
Autobuild uses the runner's default JDK (17 on `ubuntu-latest`; confirm with
`gh api repos/actions/runner-images/contents/images/ubuntu/Ubuntu2404-Readme.md --jq .content | base64 -d | grep -A8 '### Java'`).
If T is newer, add a setup-java step before "Initialise CodeQL" with
`if: matrix.language == 'java-kotlin'`, the release `JAVA_VERSION` and the
distribution, keeping its `uses:` line identical to the other workflows' so it
gets the same pin. Pure Java (no Kotlin) can use `build-mode: none` instead, if
autobuild cannot build the project.

`dependabot.yml`:
- Maven: keep the `maven` entry, delete the commented Gradle block (keep the
  file's header comment). `directory` = `/` + `WORKING_DIRECTORY` (without a
  trailing `.`) — the parent pom only; Dependabot follows `<modules>`.
- Gradle: delete the `maven` entry and uncomment the `gradle` one, keeping its
  comment. Add the same `cooldown: { default-days: 7 }` block (with its comment)
  the other entries have; the template's commented entry lacks it.

## Several builds

Maven and Gradle at the same root: ask which one CI uses (the one with a
committed wrapper first, Recommended) and treat the other as absent. Separate
roots (for example `server/pom.xml` and `plugin/build.gradle`): ask which to
cover (multiSelect). Each extra root gets its own copies named
`java-<dir>-ci.yml` and so on, with its own `BUILD_TOOL` and
`WORKING_DIRECTORY`, and its own Dependabot entry. Only one root's `release.yml`
keeps the `release-please` job, as described in SKILL.md Step 4.

## Private repositories

Without GitHub Advanced Security, the SARIF uploads in `codequality.yml` and
`audit.yml` fail with a 403. Each file's header has an "ON A PRIVATE
REPOSITORY WITHOUT ADVANCED SECURITY" section; apply it. In short:
`codequality.yml` loses its upload step and the two extra permissions;
`audit.yml` loses both upload steps and trivy's SARIF "Scan" step, osv-scanner
switches to `--format=table`, and "Fail on findings" drops
`skip-setup-trivy: true`. Then delete that header section too, since it no
longer describes the file.

## Report extras

- No wrapper, or one not committed as executable: say so; offer
  `mvn wrapper:wrapper` / `gradle wrapper`, or
  `git update-index --chmod=+x mvnw`. Dependabot does not update the Gradle
  distribution: `./gradlew wrapper --gradle-version=X`.
- Build-file changes you made (SpotBugs, PMD, Spotless, publishing, the
  `release` profile, the Gradle version line) — list them; they are the part
  the user is most likely to want to adjust.
- Spotless added to existing code: offer to run `spotless:apply` / `spotlessApply`.
- Maven Central, in order: verify the `groupId` namespace at
  central.sonatype.com (a domain you own, or `io.github.<user>`); generate a
  user token (not the account password); generate a GPG key, export it
  armoured, and send the public half to `keyserver.ubuntu.com` (commands in
  `LIB/java/README.md`); create the `maven-central` environment holding
  `MAVEN_CENTRAL_USERNAME`, `MAVEN_CENTRAL_PASSWORD`, `GPG_PRIVATE_KEY`,
  `GPG_PASSPHRASE`, with a required reviewer. Missing POM metadata
  (`<licenses>`, `<developers>`, `<scm>`, …) will fail the first upload.
- Reproducible builds: once `project.build.outputTimestamp` is set (Gradle:
  `preserveFileTimestamps = false` and `reproducibleFileOrder = true` on the
  archive tasks), set the repository variable `REPRODUCIBLE_BUILD` to `true` to
  turn on that `ci.yml` job. Until then the jar on Central is a separate build
  from the attested one on the GitHub release.
- Gradle without `gradle.lockfile` or `verification-metadata.xml`: osv-scanner
  sees only declared ranges; offer the `dependencyLocking` snippet from the README.