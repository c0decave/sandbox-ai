---
name: supply-chain
description: Audit a project's software supply chain from inside the sandbox - lockfiles and pinning, provenance and signatures, GitHub Actions pinning and dangerous triggers, install scripts, typosquats, maintainer changes, vendored code, reproducible builds. Use when asked to review dependencies, a lockfile, a CI workflow or a release process, or before adding or updating a dependency.
---

# Supply-chain audit

Find how code that nobody on the team wrote gets into the project, the build and the release, and where that path can
be changed by someone else. Report what you can show; never run what you are judging.

## Working in this sandbox

- **Read, do not execute.** Look at dependency files, workflows and scripts as text. Never run an install, a
  `postinstall`, a `setup.py`, a build script or a downloaded script to see what it does. To look inside a package,
  fetch it without installing and unpack it in a scratch folder: `npm pack NAME@VERSION`, `pip download --no-deps
  --no-binary :all: NAME==VERSION`, `cargo vendor` into a scratch folder, `go mod download -json`. Read the install
  hooks first (`scripts` in `package.json`, `setup.py`, `build.rs`, `go:generate`).
- **The package guard is on and is not yours to override.** The proxy refuses a version OSV lists as malicious
  (advisory `MAL-...`), asks the human before a version younger than 14 days, and records a name the registry does not
  know. A refusal or a question is a finding, not an obstacle: say it, do not look for another way to the package
  (no mirror, no raw download, no `--allow-package` on your own). The human decides with `sandbox-ai packages allow`.
- **Network is limited to what the sandbox allows.** A registry or host that is refused is the human's call; say which
  one and what you wanted from it.
- **The human has a command you do not: `sandbox-ai supply-chain check DIR`** (`--json`, `--online`, `--fail-on`). It
  runs on the host, reads the same files, looks versions up in the offline copy of OSV's malicious packages and lists
  findings with file and line. You cannot run it from here. Ask the human to run it and paste the output (`--json` is
  easiest), then verify its findings against the files and cover what it does not: provenance, maintainers, vendored
  code, how the build is made.
- **Findings need evidence.** An unpinned dependency is not a vulnerability by itself: show who can change what gets
  resolved, which build or machine consumes it and what runs. Use `confirmed` only for what you read in the files.
  Registry state, branch protection and hosted runners are `needs_validation` unless you saw them.

## Order of work

1. **Inventory.** Find every manifest and lockfile (`package*.json`, `pnpm-lock.yaml`, `yarn.lock`,
   `requirements*.txt`, `pyproject.toml`, `poetry.lock`, `uv.lock`, `Pipfile.lock`, `Cargo.lock`, `go.mod`,
   `go.sum`, `Gemfile.lock`, `pom.xml`, `Dockerfile`, `.github/workflows`, submodules, vendored folders). Note which
   ecosystems build the release artifact and which only run tests.
2. **Pinning and sources** (below), then **provenance**, **install scripts**, **names and maintainers**, **vendored
   code**, **CI**, **build and release**.
3. **Report** by severity with file and line, the evidence, who could exploit it and a concrete fix.

## Lockfiles and pinning

- Every ecosystem that ships has a committed lockfile, and CI installs from it strictly: `npm ci`, `pnpm install
  --frozen-lockfile`, `yarn install --immutable`, `pip install --require-hashes -r`, `uv sync --locked`, `poetry install`
  with a current `poetry.lock`, `cargo build --locked`, Go with `-mod=readonly` and a committed `go.sum`.
- `requirements.txt` with `>=`, `~=` or no version resolves anew on every install. Pins should be `==` with `--hash`
  (`uv pip compile --generate-hashes`, `pip-compile --generate-hashes`).
- Lockfile entries need a checksum (`integrity`, `hash`, `checksum`, `h1:`). Entries without one, or a lockfile edited
  by hand, deserve a look. A lockfile diff in a pull request that changes far more than the manifest does is a review
  item: new hosts in `resolved`, a registry other than the project's, a changed `integrity` for an unchanged version.
- Sources outside the registry: git URLs, tarball URLs, `file:` and path dependencies, `--extra-index-url`,
  `--find-links`, `[patch]` and `replace` directives, `.npmrc` / `pip.conf` registries. Each is unreviewed code or a
  namespace choice. A git dependency needs a full commit hash, not a branch or tag.
- Build inputs outside the lockfiles: `curl | sh` in Dockerfiles and scripts, unpinned base images (use a digest),
  `apt-get install` without versions where the build must be reproducible, tools downloaded without a checksum.

## Provenance and signatures

- npm: `npm audit signatures` checks the registry signatures and the provenance attestations of installed packages; a
  package published from CI carries a link to the repository and the workflow. Missing provenance on a package that
  used to have it is a signal. Check `npm view NAME dist` and the publish history.
- PyPI: trusted publishing and attestations (PEP 740) - the integrity API `https://pypi.org/integrity/NAME/VERSION/FILE/
  provenance` and the `pypi-attestations` tool say which repository and workflow built a file.
- Sigstore and cosign: `cosign verify-blob` / `cosign verify-attestation` with an expected identity and issuer, never
  only "a signature exists". GitHub artifact attestations: `gh attestation verify FILE --repo OWNER/REPO`. SLSA
  provenance: `slsa-verifier`. Go: `go mod verify`, the checksum database (`GOSUMDB=off`, `GONOSUMDB`,
  `GOPRIVATE` and `GOINSECURE` widen what is not checked: look for them).
- A checksum or signature fetched from the same place as the artifact proves nothing independent. Name the trusted
  root and what happens when verification fails (does the pipeline stop, or continue?).

## Install scripts and build hooks

- npm: `preinstall`, `install`, `postinstall`, `prepare` of dependencies run on install; a lockfile entry with
  `hasInstallScript: true` marks one. Prefer `--ignore-scripts` with an allow-list of packages that need a script
  (esbuild, sharp, native addons). pnpm marks `requiresBuild`; Yarn Berry has `enableScripts`.
- Python: `setup.py` and build backends run code at build time; a wheel does not. Prefer wheels (`--only-binary :all:`)
  for installs and check `pyproject.toml` `[build-system] requires` for unpinned or unusual backends.
- Rust `build.rs` and proc-macros, Go `go:generate` and cgo, Gradle and Maven plugins, Makefiles: they execute with the
  builder's permissions. Read them for network access, `eval`, environment reads and writes outside the build folder.

## Names and maintainers

- **Typosquats and confusion.** Compare each dependency name with the popular package it resembles (one letter off,
  swapped or added separators, `-js` / `-py` suffixes, a scope that is not the real one). Internal package names must
  be reserved on the public registry or pinned to the private index only (dependency confusion); check scopes in
  `.npmrc`, `--index-url` against `--extra-index-url`.
- **Young or unfamiliar packages.** Release date, number of versions, download counts, repository link that matches the
  package, a repository whose contents match the published files. A first release a few days old that a large project
  depends on is suspicious; so is a package that did one thing and now pulls in many dependencies.
- **Ownership changes.** New maintainer or publisher, a transferred repository, a release without a matching tag or
  commit, a version published right after a long silence, a sudden jump in version number, a changed `repository`
  field. `npm view NAME maintainers time`, the PyPI project page and the release history show most of it.
- A package that is abandoned or archived is a risk of its own: nobody will fix or yank it.

## Vendored and generated code

- Vendored folders, copied libraries, minified bundles and checked-in binaries (`.so`, `.dll`, `.jar`, `.wasm`,
  `*.min.js`) have no lockfile. Find the origin, the version and whether it can be rebuilt from source and compared.
- Generated clients, schemas and code that is checked in: is the generator pinned, and is the output reproducible?
- Git submodules: pinned to a commit, from a URL the project controls? A submodule URL that changed in a pull request
  is a review item.

## GitHub Actions and other CI

- `uses:` pinned to a full 40-hex commit SHA (a tag or branch can move; `owner/repo@v4` is mutable). Local `./` actions
  and `docker://` references with a digest are fine. Also check reusable workflows and the actions inside
  composite actions.
- `pull_request_target` (and `workflow_run`) run with secrets and a write token: they must never check out or run the
  pull request's head (`ref: ${{ github.event.pull_request.head.sha }}`), install its dependencies or build it.
  `issue_comment` and `issues` triggers likewise run with the repository's trust.
- Expression injection: attacker-controlled text (`github.event.pull_request.title`, `head_ref`, branch names, issue
  bodies, commit messages) interpolated into a `run:` script. Pass it through `env:` and quote it.
- `permissions:` - least privilege per job, not `write-all` and not the default; `id-token: write` only where a
  provenance or cloud login needs it. Secrets passed to steps that do not need them, `secrets: inherit`.
- `curl ... | sh`, tools downloaded without a checksum, caches shared between untrusted and trusted workflows,
  self-hosted runners on public repositories, artifacts from forks consumed by privileged workflows.

## Build and release

- Who can publish (registry accounts, 2FA, trusted publishing instead of long-lived tokens), who can change the
  release workflow, and whether a tag, a branch protection rule or an environment approval stands in between.
- Reproducibility: pinned toolchain and base image, no timestamps or absolute paths baked in, same artifact from a
  clean checkout twice (compare checksums). If it cannot be reproduced, say what differs.
- The release artifact is signed or attested from the CI build, and consumers verify it (updaters, install scripts,
  `install.sh`): an update path that downloads and runs without a pinned key is the weakest link of the chain.
- An SBOM (CycloneDX, SPDX) or the lockfiles themselves should let someone answer "do we use version X of Y?" quickly.

## Report

For each finding: severity, the files and lines, the dependency or step, the evidence you read, who can exploit it and
how, and the fix (pin, verify, remove, scope the permission, ask the human to run `sandbox-ai supply-chain check`).
List what you did not check (no registry access, no branch-protection view) so the human knows the limits. The
`security-audit` kit's `SUPPLY-CHAIN-AND-RELEASE.md` has the attack classes in depth when the target is large.
