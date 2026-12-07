supply-chain (sandbox-ai's own): how to audit a project's software supply chain from inside the sandbox - lockfiles and pinning, provenance, GitHub Actions, install scripts, typosquats, maintainer changes, vendored code, reproducible builds - for every agent.

Built-in kit `supply-chain` of sandbox-ai, off unless a start names it: `sandbox-ai claude --kit supply-chain` (or any other agent), `"options": ["--kit", "supply-chain"]` in a project's .sandbox-ai.json, or the app's Kits & plugins page (Use in the current project). Skills: supply-chain.

It is the method; the host command `sandbox-ai supply-chain check DIR` (README: Supply chain check) is the tool the human runs, which the agent cannot. The package guard of the sandbox refuses known malicious versions and asks before young ones, whatever this kit says. It complements the security-audit kit's SUPPLY-CHAIN-AND-RELEASE.md (attack classes for a full audit) and does not replace it.

Written by sandbox-ai, not taken from a third party: nothing is vendored, no licence file from elsewhere. Review: docs/skills-review.md.
