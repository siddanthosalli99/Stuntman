# Similar tools

Checked on 28 December 2026 by reading their READMEs, not by running them. Search again before Phase 2 and before launch.

Stuntman is **not** the first tool to review Terraform plans, to run Terraform against an emulator in CI, or to apply a change on top of the base version.

| Tool | What it does | What its README doesn't show |
|---|---|---|
| [keepstack](https://github.com/sanlega/keepstack) (created November 2026, Apache-2.0) | Applies a pull request on top of what `main` built, on the official AWS Emulator. One comment per pull request, separates emulator gaps from real errors, second plan, optional smoke tests | See the list below |
| [dress-rehearsal](https://github.com/pasunboneleve/dress-rehearsal) (created April 2026, MIT) | Runs init, apply, output collection and destroy from scratch | Says that it has no application health or readiness checks |

What Stuntman plans to add to that: traffic during the change, a check that data survived, enforced permissions, going back to the old version, a published comparison with real AWS, and a gate on the real deploy. **None of these exist yet.**

**Searched again before Phase 2 (28 December 2026)**, on the web and on GitHub. Nothing new does the same job. LocalStack's application previews start a fresh copy per pull request, but don't apply the change on top of the old version or report interruption and lost data.
