# Threat model

What could someone do with Stuntman, what stops it, and what is still open. Written on 29 December 2026. This is our own review, nobody else has checked it.

**What is worth protecting:** the AWS account, the live data, GitHub's right to write, and people's trust in the comment.

## 1. A malicious pull request

Terraform code can run commands, and so can the app inside it. Anyone can open a pull request in a public repo.

| Attack | What stops it | Proof |
|---|---|---|
| Steal secrets or AWS access | The rehearsal job has no secrets, no AWS sign-in and a token that can only read. It never uses `pull_request_target` | [A real fork](evidence/phase-3/github/fork.md) |
| Reach real AWS or the internet from the Terraform container, the emulator or a Lambda function | A private Docker network, fake credentials, and a check before the first apply that stops the rehearsal | [Isolation test](evidence/phase-3/github/isolation.txt), run on every push |
| Break out of the containers | **Nothing we promise.** The emulator needs the Docker socket, which controls the whole machine. On GitHub that is a throwaway runner without secrets | Not tested |

**Still open:** on your own laptop or a self-hosted runner, a break-out reaches everything on that machine. Only rehearse code you trust there. On GitHub, an attacker can still waste CI minutes.

## 2. A poisoned report

The pull request controls its own workflow, so it can upload any `report.json`, for example a fake "Passed" or text with links and HTML.

| Attack | What stops it | Proof |
|---|---|---|
| Put a script, link, image or @mention in the comment or the page | A separate job checks the format and the size, escapes every value, and makes both again. The page allows no scripts | [Hostile report](evidence/phase-3/github/hostile-report.md) |
| Comment on another pull request | The number comes from GitHub, never from the report | The code in [`comment/action.yml`](../comment/action.yml) |
| Say "Passed" although the results say otherwise | The verdict is worked out again, and a report that contradicts itself is refused | Unit tests |
| Deploy with a fake "Passed" | The gate ignores this report. It rehearses again on main | [`deploy.yml`](../.github/workflows/deploy.yml) |

**Still open:** a fake whose results all fit together looks real in the comment. So the comment is advice, not a lock. Look at changes in `.github/` yourself.

## 3. A stolen role

GitHub Actions signs in to AWS with short-lived roles (OIDC). There is no key to steal, but someone could try to get the role itself.

| Attack | What stops it | Proof |
|---|---|---|
| Take a role from another repo or from a pull request | The roles trust only this repo: the plan role only its main branch, the apply role only the approved `production` environment | [`infra/aws/main.tf`](../infra/aws/main.tf) |
| Change something with the plan role | It can only read | [Simulator](evidence/phase-4/setup/roles.txt) |
| Delete the data, make an administrator or reach another project with the apply role | It may not delete the table or the bucket, can only make roles below a fixed limit, and is limited to this project's names | [Simulator](evidence/phase-4/setup/roles.txt) |
| Swap the plan after the approval | Its checksum goes through GitHub, not through the bucket. Terraform refuses a plan if the state changed | [Old plan refused](evidence/phase-4/gate/7-old-plan.txt). The swapped plan was not tested |

**Still open**
- The plan role can read the state, and a state can hold secrets.
- The apply role can break the app or overwrite its code. It has to, to do its job.
- **Whoever controls the owner's GitHub account controls everything here.** A ruleset blocks force pushes to the main branch and its deletion, but the owner can remove that rule, can push without a review, and approves their own deploys.

## 4. Things we use

GitHub Actions are pinned by commit, images by digest and Python packages by a lock file, so an update can't slip in. We did not review their code. The Terraform providers of a rehearsed repo are whatever its code asks for.
