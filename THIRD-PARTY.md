# Third-party components shipped with sandbox-ai

sandbox-ai itself is MIT-licensed (LICENSE). These parts of the repository and of every installation come from
others, unchanged, under their own licences. Each built-in kit keeps the upstream licence text (`LICENSE`), a
`NOTICE` and `kit.json` (repository, commit, every file's SHA-256 and git blob id); the security review of all of
them is [docs/skills-review.md](docs/skills-review.md).

## Skills (sandbox/builtin/kits)

| Kit | Upstream | Commit | Licence | Copyright / notes |
|---|---|---|---|---|
| hallmark | https://github.com/Nutlope/hallmark (`skills/hallmark`) | `8f6969f8922caabde9de1784959eae11ddf68073` | MIT | Copyright (c) 2026 Hallmark contributors; `scripts/photos.json` lists Wikimedia Commons photos (CC0, public domain, CC BY, CC BY-SA), credited where a page uses one |
| superpowers | https://github.com/obra/superpowers (`skills/`) | `2ce8aa15d05bd57213e6f746f953aafb7ded7a8b` (v7.0.1) | MIT | Copyright (c) 2025 Jesse Vincent |
| playwright-skill | https://github.com/lackeyjb/playwright-skill (`skills/playwright-skill`) | `dd47a6a023e249eb1b36e9e943eab89d0900865d` | MIT | Copyright (c) 2025 lackeyjb |
| hyperframes | https://github.com/heygen-com/hyperframes (`skills/`, 7 skills) | `cfa653af4d0f95d751286fb25c8d38bdb56ef663` | Apache-2.0 | HeyGen; no NOTICE file upstream. Bundled with the skills: fonts under the SIL Open Font License 1.1 (EB Garamond, Inter, JetBrains Mono; their OFL texts beside them) and sound effects from Pixabay under the Pixabay Content License (`media-use/audio/assets/sfx/CREDITS.md`) |
| security-audit | https://github.com/cloudflare/security-audit-skill (`skills/security-audit`) | `c1c8a8c1471069fb0e188eeaff69b8e8db6564a8` | MIT | Copyright (c) 2025-2026 Cloudflare, Inc. |
| design-system | https://github.com/anthropics/knowledge-work-plugins (`design/skills/design-system`) | `2574e29377c7173d0cecffef29a6ecbd7f8ccb5d` | Apache-2.0 | Anthropic; no NOTICE file upstream |
| ffuf | https://github.com/jthack/ffuf_claude_skill (`ffuf-skill`) | `50fd4af4d8bd60cfc48fd84eda1720fbd718857d` | MIT, as stated in the upstream README (no LICENSE file upstream; the README is kept as `UPSTREAM-README.md`) | jthack |
| tdd | https://github.com/mattpocock/skills (`skills/engineering/tdd`) | `59db609eb1e18aaf59b63284d0e52255aff0c63c` | MIT | Copyright (c) 2026 Matt Pocock |
| bughunter | https://github.com/elementalsouls/Claude-BugHunter (`skills/`, `commands/`, licence files, `docs/credits.md`) | `64410edb7f445e1837665e2fd713d47958a51094`; four files from the fix commits `18670ab9dc9c171e2b198a2b7d3dadbc5e1d4af5` and `396cf485af6d26986b349d891a9190e87f4147b2` | MIT (code), CC BY 4.0 (documentation and skill content: attribution to Sachin Sharma, https://github.com/elementalsouls/Claude-BugHunter, unchanged) | Copyright (c) 2026 Sachin Sharma; parts derive from shuvonsec/claude-bug-bounty (MIT), see `UPSTREAM-credits.md`; the font `archivo-black.woff2` is SIL OFL 1.1 (Omnibus-Type) |
| cloudflare | https://github.com/cloudflare/skills (`skills/`, 24 skills, and `LICENSE`) | `ff191de7d903788eceaf516a514ae7d3b56b924a` (plugin version 1.0.4) | Apache-2.0 | Cloudflare, Inc.; no NOTICE file upstream. Left out: plugin manifests, the MCP configurations (`mcp.cloudflare.com`), the Cursor rule, CI, and turnstile-spin's `persist-skill.sh`, tests and README |
| trailofbits | https://github.com/trailofbits/skills (`plugins/*/skills/`, 75 skills; the `ct_analyzer/` of constant-time-analysis in that skill's folder) | `149d7b21f4067765b82e67029730b42d228ef4b4` | CC BY-SA 4.0 (Attribution-ShareAlike 4.0 International, one `LICENSE` upstream, kept; **share-alike applies to these files** and to adaptations of them that you share) | Trail of Bits (https://www.trailofbits.com/) and the authors named in the plugin manifests; the files are unchanged, `NOTICE` gives the attribution |
| specterops | https://github.com/SpecterOps/skills (60 of 81 `skills/`; see `kit.json`/`docs/skills-review.md` for what is left out) | `8d7ba514c342758b0c31878080be73a431d5e678` | Apache-2.0 for SpecterOps' own files; the files named in the kit's `NOTICE` carry their sources' terms (see the following) | SpecterOps; `skills/owasp-security-code-review/references/owasp-*.md` (13 files, "Local summary based on the OWASP ... Cheat Sheet") are adaptations of the OWASP Cheat Sheet Series, **CC BY-SA 4.0 (share-alike applies to them)**; `skills/openssf-python-review/references/openssf-python-rule-index.md` condenses the OpenSSF Secure Coding One Stop Shop for Python (CC BY 4.0); `skills/cpp-core-guidelines/references/core-guidelines-condensed.md` condenses the ISO C++ Core Guidelines (Standard C++ Foundation, a permissive MIT-style licence); the Cobalt Strike Aggressor function documentation converted from Fortra's, and the Malleable C2 references that read like Fortra's user guide (copyright Fortra, no open licence), are **not vendored**; `skills/cobalt-strike-beacon-interpreter/LICENSE` is a second, separate Apache-2.0 licence covering only that skill's files, taken from Cobalt-Strike/beacon-interpreter; `skills/cwe-code-review/references/cwe-records.jsonl` and `cwe-catalog-metadata.json` are MITRE's CWE 4.20 catalogue under the [CWE Terms of Use](https://cwe.mitre.org/about/termsofuse.html), copyright The MITRE Corporation (not Apache-2.0) |
| osint | https://github.com/elementalsouls/Claude-OSINT (`skills/osint-autopilot`, the `SKILL.md` of six more skills, licence files) | `c359ec1b44d01d324ba98698277e96ccbcd3e890` | MIT (code: the scripts, `LICENSE`), CC BY 4.0 (documentation and skill content: SKILL.md, README.md, the wordlist; `LICENSE-CONTENT`; attribution to Sachin Sharma, https://github.com/elementalsouls/Claude-OSINT, unchanged; share-alike does not apply to CC BY) | Copyright (c) 2026 Sachin Sharma; seven of nine upstream skills (osint-methodology and offensive-osint are bughunter's names; a description over 1024 characters is shortened in the staged copy for the agents with that limit, the files are unchanged) |
| elevenlabs | https://github.com/elevenlabs/skills (13 skill folders and `LICENSE`) | `19f67eb4da5a6f66466f2f57baf01909d137241f` | MIT | Copyright (c) 2024 ElevenLabs; no NOTICE file upstream. Left out: the maintainers' skill `update-skills-from-changelog`, the evaluations, the hosted MCP server's `mcp.json`, repository files |

Not shipped: https://github.com/chrisvoncsefalvay/claude-d3js-skill has no licence, so it may not be redistributed.

The kit `hallmark-hook` and every kit's `README.md`, `NOTICE`, `kit.json` and agent markers are sandbox-ai's own.

## npm lockfiles of the image recipes (sandbox/recipes)

Only the lockfiles are part of sandbox-ai; the packages are downloaded from registry.npmjs.org when you build the
image variant (`sandbox-ai images recipe hyperframes|playwright`), each checked against the SHA-512 in the lockfile.

- `recipes/hyperframes`: hyperframes 0.8.214 (Apache-2.0, HeyGen) and its 125 packages: MIT 81, Apache-2.0 20,
  LGPL-3.0-or-later 10 (sharp's prebuilt libvips binaries), ISC 6, Apache-2.0 AND LGPL-3.0-or-later 3,
  BSD-3-Clause 2, CC0-1.0 1, 0BSD 1, Apache-2.0 AND LGPL-3.0-or-later AND MIT 1 (the `license` of every package is
  in the lockfile).
- `recipes/playwright`: playwright and playwright-core 1.64.1 (Apache-2.0, Microsoft).

## The Android SDK of the image recipe android-dev (sandbox/recipes/android-dev)

None of the Android SDK is part of sandbox-ai: `install.sh` downloads its packages from dl.google.com when you build
the image variant (`sandbox-ai images recipe android-dev`), each checked against the size and checksums in
`sdk.lock`; by building it you accept the Android Software Development Kit License Agreement
(https://developer.android.com/studio/terms), which they are published under. Gradle 9.8.2 (Apache-2.0, Gradle Inc.)
and the Kotlin compiler 2.4.21 (Apache-2.0, JetBrains) are downloaded from their GitHub releases the same way.

- `recipes/android-dev/package-xml/*.xml`: the `package.xml` sdkmanager writes beside a package it installs, made by
  `scripts/android_dev_lock.py` from Google's SDK repository as nixpkgs keeps it
  (`pkgs/development/mobile/androidenv/repo.json`, MIT; the format follows its `deploy-androidpackages.nix`). Each
  carries the text of the Android Software Development Kit License Agreement (Google LLC), as sdkmanager's own does.
- `recipes/android-dev/android-sdk-license`: the acceptance sdkmanager records for that license (the SHA-1 of its text).

The same holds for the toolchain `android-sdk` (`sandbox-ai toolchain add android-sdk`: the signed catalog of
sandbox-ai-mcp holds a recipe - URLs, sizes, hashes -, never the files) and for the service image
`android-emulator` (`sandbox/service-images/android-emulator`: built on your machine from the emulator, one system
image, platform-tools and the command-line tools of the same `sdk.lock`). Both ask you to accept the Android
Software Development Kit License Agreement before anything is fetched; its section 3.4 forbids redistributing the
SDK, so sandbox-ai publishes no archive and no image with any part of it. The service image `adb`
(`sandbox/service-images/adb`) holds Debian's own `adb` and `fastboot` (android-platform-tools, Apache-2.0), built
by Debian from the Android Open Source Project: nothing of Google's SDK downloads.
## Tor Browser (sandbox/Containerfile.torbrowser)

None of Tor Browser is part of sandbox-ai: `sandbox-ai build torbrowser` downloads the Tor Project's own build for
Linux (x86_64 or aarch64) from archive.torproject.org (dist.torproject.org second) at the version
`sandbox/torbrowser_fetch.py` pins (16.0.3 of 2026-11-24; its SHA-256s written on 2026-12-21 from the release's
signed checksum list, whose signature verified), and installs it into that image only when its
SHA-256 is the pinned one and its signature verifies against the Tor Browser Developers' signing key. Tor Browser is
Mozilla Public License 2.0 (Firefox ESR and the Tor Project's changes) with the licences of its bundled parts (its
`Browser/TorBrowser/Docs/Licenses`); its own tor and pluggable transports are removed from the image.

- `sandbox/torbrowser-signing-key.asc`: the public key "Tor Browser Developers (signing key)
  <torbrowser@torproject.org>", primary key `EF6E286DDA85EA2A4BA7DE684E2C6E8793298290`, as the Tor Project's
  torbrowser-launcher repository has it (`share/torbrowser-launcher/tor-browser-developers.asc`, commit
  `1ade0acb7a` of 2026-08-26; SHA-256 `dec5a4df...ae418`). Its fingerprint was checked against Debian's
  torbrowser-launcher 0.3.9-2 (deb.debian.org, signed by Debian's archive key) and Kicksecure's tb-updater
  (`usr/share/torbrowser-updater-keys.d/tbb-team.asc`, commit `afdee2f424`).

## The SSH image's proxy (sandbox/Containerfile.ssh, `sandbox-ai build ssh`)

The SSH proxy (mode proxy of `sandbox-ai ssh-keys`, sandbox/ssh_proxy_server.py) is sandbox-ai's own code on these libraries,
installed when you build the image, nothing of them is part of a release file. Each is pinned to a release uploaded at least 14
days before it was pinned (2026-12-12), by the SHA-256 of every wheel in `sandbox/Containerfile.ssh.lock` (`pip install
--require-hashes --no-deps --only-binary=:all:`):

| Component | Version (uploaded) | Licence | Use |
|---|---|---|---|
| asyncssh (https://github.com/ronf/asyncssh) | 2.24.2 (2026-11-27) | EPL-2.0 OR GPL-2.0-or-later (sandbox-ai uses it as a library, under the EPL-2.0: unchanged; a change to asyncssh's own files would have to be published) | the proxy's SSH server (the agent's side) and client (the target's side) |
| cryptography (https://github.com/pyca/cryptography) | 50.0.2 (2026-09-30) | Apache-2.0 OR BSD-3-Clause | ciphers (ChaCha20-Poly1305, AES-GCM), key exchange (X25519, ML-KEM-768), keys |
| cffi, pycparser, typing_extensions | 2.1.1 (2026-08-03), 3.12 (2026-10-22), 4.16.0 (2026-07-02) | MIT-0, BSD-3-Clause, PSF-2.0 | what cryptography and asyncssh need |
| liboqs (https://github.com/open-quantum-safe/liboqs) | 0.16.0 (2026-07-09), commit `5a1a854b0dc9f2141bdc771c555ee60c37950183` | MIT (its sntrup761 code: public domain / CC0-1.0, Streamlined NTRU Prime reference implementation) | built from source in a stage of its own with only the KEM sntrup761 (post-quantum key exchange sntrup761x25519-sha512 that OpenSSH 9.0-9.8 and Debian 12's sshd offer); the compiler and git are not in the image |

The upstream test servers of the proxy's tests (tests/ssh_proxy_upstream.py) use asyncssh the same way; no OpenSSH server is
involved.

## The connection proxy's HTTP/3 gateway (sandbox/quic_gateway.py, `sandbox/quic.lock`)

Fetched on the host by `sandbox-ai build` and `sandbox-ai doctor --fix` (sandbox/quic_extras.py), never part of a release
file: the wheels for CPython 3.11 on Linux (x86_64, aarch64), each checked against its SHA-256 in `sandbox/quic.lock`, unpacked
without pip into ~/.local/share/sandbox-ai/extras and mounted read-only into the agent's container. Each was uploaded at least
14 days before it was pinned (2026-12-19; tests/test_quic_lock.py holds the dates):

| Component | Version (uploaded) | Licence | Use |
|---|---|---|---|
| aioquic (https://github.com/aiortc/aioquic) | 1.9.2 (2026-11-24) | BSD-3-Clause | QUIC and HTTP/3 towards the agent's programs |
| pylsqpack (https://github.com/aiortc/pylsqpack) | 1.1.3 (2026-11-24) | BSD-3-Clause (its ls-qpack: MIT) | QPACK header compression of HTTP/3 |
| cryptography (https://github.com/pyca/cryptography) | 50.0.2 (2026-09-30) | Apache-2.0 OR BSD-3-Clause | QUIC's packet protection, the certificates' keys |
| pyOpenSSL (https://github.com/pyca/pyopenssl) | 26.5.1 (2026-12-02) | Apache-2.0 | what aioquic.tls imports |
| service-identity, attrs | 26.1.0 (2026-05-30), 26.1.0 (2026-03-19) | MIT, MIT | what aioquic.tls imports |
| certifi | 2026.11.20 (2026-11-20) | MPL-2.0 (unchanged) | what aioquic.tls imports (the gateway verifies no server itself) |
| cffi, pycparser, typing_extensions | 2.1.1 (2026-08-03), 3.12 (2026-10-22), 4.16.0 (2026-07-02) | MIT-0, BSD-3-Clause, PSF-2.0 | what cryptography and pyOpenSSL need |

## Fonts (projects/sandbox-ai-app/sandbox_ai_app/typefaces, sandbox/web/fonts)

Bundled unchanged, each from its family's official repository at a pinned commit (older than 14 days when pinned on
2026-11-22); every file's SHA-256 and git blob id are in the folder's `fonts.json`, and its licence text lies beside
it (`OFL-*.txt`). The app loads a file only when its SHA-256 matches. The desktop app ships TTF/OTF, the web
interface woff2 of the same commits.

| Family | Upstream | Commit | Licence | Files | Copyright |
|---|---|---|---|---|---|
| Atkinson Hyperlegible Next | https://github.com/googlefonts/atkinson-hyperlegible-next | `7925f50f649b3813257faf2f4c0b381011f434f1` (2025-02-21) | SIL OFL 1.1 | Regular, Bold | Copyright 2020-2024 The Atkinson Hyperlegible Next Project Authors (Braille Institute of America) |
| Atkinson Hyperlegible Mono | https://github.com/googlefonts/atkinson-hyperlegible-next-mono | `154d50362016cc3e873eb21d242cd0772384c8f9` (2024-11-20) | SIL OFL 1.1 | Regular | Copyright 2020-2024 The Atkinson Hyperlegible Mono Project Authors |
| OpenDyslexic | https://github.com/antijingoist/opendyslexic (`compiled/`) | `77bda89f3f2069c78d81d33de43b461c2de6c48e` (2025-04-10) | SIL OFL 1.1, Reserved Font Name OpenDyslexic | Regular, Bold | Copyright (c) 2019-07-29, Abbie Gonzalez |
| Lexend | https://github.com/googlefonts/lexend | `7894f02b2e7eabc48595f1d4eff3b17b48c6e651` (2023-03-02) | SIL OFL 1.1, Reserved Font Name "RevReading Lexend" | Regular, Bold | Copyright 2018 The Lexend Project Authors |

## Other

- `sandbox/marketplace`: sandbox-ai's own Claude plugin marketplace; its entries `egm` (google/elephant-goldfish-model,
  Apache-2.0) and `superpowers` (obra/superpowers, MIT) are fetched from GitHub at their pinned commits only when you
  install them with `sandbox-ai plugins claude`.
- `sandbox/public_suffix_list.dat`: the Public Suffix List (Mozilla Public License 2.0).
- The package guard's lists of known malicious packages (`sandbox-ai packages sync`, kept in
  `~/.local/share/sandbox-ai/osv-malicious`, never part of a release file): made from the `MAL-...` advisories of the
  OSV database (https://osv.dev, its dumps at `osv-vulnerabilities.storage.googleapis.com`), which come from the
  OpenSSF Malicious Packages repository (https://github.com/ossf/malicious-packages, Apache-2.0). A list holds each
  advisory's id, the package's name and its versions; the advisory itself is at `https://osv.dev/vulnerability/ID`.
  The npm and PyPI lists of the published copy also hold the names and versions of Datadog's
  malicious-software-packages-dataset (https://github.com/DataDog/malicious-software-packages-dataset, Apache-2.0,
  (c) Datadog, Inc.; its manifests are read when the copy is built, its samples never), each marked `DATADOG`.
- The DNS blocklists (`sandbox-ai dns-lists`, kept in `~/.local/share/sandbox-ai/dns-lists`, never part of a release
  file): only the catalog `sandbox/dns_lists.json` - the name, project, address, format, licence and a note of each list -
  is sandbox-ai's own. Each list is fetched by you, on your machine, from its project when you tick it and run
  `sandbox-ai dns-lists sync`; its licence is the project's: HaGeZi, OISD and AdGuard GPL-3.0; EasyList (through the Firebog)
  GPL-3.0 or CC BY-SA 3.0; Dandelion Sprout's Dandelicence; StevenBlack, hBlock, ShadowWhisperer, AnudeepND, WindowsSpyBlocker,
  Perflyst, AssoEchap and NoCoin MIT; 1Hosts MPL-2.0; Blocklist Project Unlicense; URLhaus CC0; KADhosts CC BY-SA 4.0;
  AdAway CC BY 3.0; Phishing Army CC BY-NC 4.0 (non-commercial); the others (RPiList, Frogeye, Dan Pollock, Peter Lowe,
  malware-filter) say "see the project" in the catalog. Nothing of a list is stored in the repository or in a release.
