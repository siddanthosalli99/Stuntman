# Notes to study

## Phase 0: the isolated emulator

**What we built.** A fake AWS (Floci) on a private Docker network. Terraform runs in a container on the same network. A test proves that Terraform, the emulator and a Lambda function can't reach AWS, the internet or the laptop.

**Main ideas**
- **Several layers, each enough to stop a mistake.** Fake keys, one endpoint setting for all AWS services, `allowed_account_ids` (Terraform stops if the account isn't the emulator's), and a network with no way out.
- **Fail closed.** With the emulator address removed, Terraform tries real AWS, can't resolve the name and stops. The mistake gives an error, not a real change.
- **A control makes a negative test mean something.** "Blocked" could also mean that the probe is broken. So the same probe also runs on a normal network, where it must get through.
- **Test the test.** We opened the emulator's network on purpose, and the test failed as it should.

**Likely questions**

1. *How do you know a rehearsal can't touch real AWS?*
   The containers have no route out. A test tries by DNS name, by IP address and from all three containers, with a control that must succeed.

2. *Why isn't it enough to set the endpoint?*
   A list of endpoints can miss a service, and that call would go to real AWS. `AWS_ENDPOINT_URL` covers all services, and the network blocks whatever still slips through.

3. *Is this safe for untrusted code?*
   No. The emulator has the Docker socket, so it could start a container on another network. The private network protects against accidents, not attackers.

4. *What broke while you built it?*
   Creating a bucket failed at first. The provider reads bucket tags from a second API, S3 Control, at `<account>.<endpoint host>`, and that name didn't exist on our network. We added it as a network alias.

5. *What did the sabotage teach you?*
   With only the emulator's network open, the Lambda could look up AWS names, because it uses the emulator's DNS server. One open container weakens the others.

**Trade-offs**
- The provider is downloaded beforehand (`make prepare`), so a rehearsal needs no internet but every provider must be known in advance.
- State lives in memory and disappears with the container. That suits a rehearsal and keeps secrets off the disk.

## Phase 1: the five-change test

**What we built.** A small orders service, five Terraform changes, and a script that builds the old version on the emulator, sends traffic, applies the change, checks requests and data, goes back and checks again. The expected results were committed before any change ran.

**Main ideas**
- **Expected results first.** If you write them afterwards, you explain what you saw. Git history proves the order.
- **A plan shows intent, not outcome.** Change 3 is one harmless-looking update in the plan. The apply succeeds, and then every request fails.
- **Replacement destroys first by default.** A new DynamoDB key means a new table, so the rows are gone. Going back restores the table, not the rows.
- **"I don't know" is a result.** The emulator accepts a bucket name that another account owns. The verdict is `Needs attention`, because we know that it can't know.

**Likely questions**

1. *How do you know that change 3 fails for the right reason?*
   The emulator's log shows that the function's own role was denied `sqs:SendMessage`. Step A also proved that a role limited to one exact queue is allowed there and refused elsewhere.

2. *Did your tool ever get something wrong?*
   Yes. In the first 15 runs, change 4 also reported lost data. After a failed apply, Terraform's outputs already show the new bucket name, although that bucket was never created, so our check looked in the wrong place. It now reads names from the resources in the state. The wrong results are still published.

3. *What was the most dangerous thing you found?*
   Floci puts EC2 and ECS containers on a second Docker network that reaches the internet, and joins it itself. Our first isolation test missed it. Now those services run in mock mode, and the test creates VPC resources and fails if an extra network appears.

4. *Why is the real state kept on disk when you run on AWS, but in memory on the emulator?*
   If the emulator's state is lost, we throw the emulator away. If the real state is lost, real resources keep running and Terraform no longer knows them.

5. *Why not run the five changes on AWS at the same time?*
   A new account allows only 10 Lambda executions at once. Throttled requests would look like broken changes.

6. *How close was the emulator to real AWS?*
   Four of five changes ended the same way on the three points we had fixed before. The fifth, a bucket name owned by someone else, failed only on AWS. The rehearsal had marked it as not covered. That is one small stack and one AWS run per change, so it is a good sign and not proof.

7. *What did real AWS show that the emulator didn't?*
   Two things. AWS base64-encodes a request body labelled as form data, so our first attempt failed. And permission changes took minutes to spread: after we restored one, 1 of 60 requests still failed about 4 minutes later.

**Trade-offs**
- Mock mode for EC2 and ECS keeps the rehearsal closed, but code on those services can't be rehearsed.
- Each rehearsal gets a new emulator. That costs time, but nothing leaks from one run into the next.

## Phase 2: the rehearsal engine

**What we built.** A command that takes any two Git versions of a Terraform folder, performs the change on the emulator under traffic, goes back, and gives one of four verdicts. The Phase 1 script knew one stack. The engine reads what to do from `stuntman.yaml` and finds the data stores by itself.

**Main ideas**
- **Fail closed.** The report file says `Could not rehearse` before anything runs. Only a finished rehearsal replaces that. A crash can't look like a success.
- **You can't catch `SIGKILL`.** The kernel ends the process at once. So a second small process, the guard, waits on a pipe. When the main process dies, the pipe closes, and the guard removes the containers.
- **A failed tool is not a failed change.** If the emulator dies, every apply fails. The engine checks that the same emulator container is still running after each command, so this gives `Could not rehearse` and not `Failed`.
- **Override files.** Terraform merges `*_override.tf` files into the code. That is how we replace the S3 backend with a local one and add `allowed_account_ids`, without touching the user's files.
- **State, addresses and `moved`.** Terraform links code to real things by address. If you rename a resource in the code, Terraform wants to destroy and create it. A `moved` block says "same thing, new address", and the data stays.
- **Noise.** A second plan without any change can still show differences. We record those first, and ignore a later difference only if it is exactly the same.

**Likely questions**

1. *How do you stop your tool from saying "Passed" when it crashed?*
   "Passed" is written last, after all checks and the clean-up. Until then the report on disk says `Could not rehearse`. A test stops it at every step, in different ways, 30 times in total, and checks this.

2. *How do you check that data survived?*
   We put known records in each store, save a hash of each one, and compare after the change and after going back. Counts alone would miss a record with changed content.

3. *What happens with a resource type you never tested?*
   The report says `Not covered`, and the verdict is at best `Needs attention`. That is annoying for users at first, but a wrong "Passed" is worse.

4. *Which bug did the first real run find?*
   The data check also read the app's own queue. Live traffic kept filling it, so the check never ended, and it took messages away from the app. Now it skips queues that a Lambda function reads, says so in the report, and has a time limit.

5. *Why do you go back to the old version, if the change worked?*
   Because a rollback is not always the reverse. If a change uses `moved`, the old code has no such block, so going back destroys the table and creates an empty one.

**Trade-offs**
- Always waiting 20 seconds after each apply makes a rehearsal slower, but short waits would miss late failures.
- Messages in a queue that the app reads can't be checked, because reading them changes what the app gets.
- The traffic uses the address from before the change, like real customers. If a change replaces the URL, the verdict is `Failed`, even if the new URL works.

## Phase 3: the GitHub Action and the report

**What we built.** Every pull request that changes Terraform gets a rehearsal on GitHub's own machine, one comment with the verdict, and a link to an HTML report with a timeline.

**Main ideas**
- **Two jobs, split by trust.** The rehearsal runs a stranger's code, so it has a read-only token and no secrets. The comment job can write, so it never runs that code. `workflow_run` starts it from the main branch, where a pull request can't change it.
- **An artifact is input from a stranger.** The comment job checks the format and size of `report.json`, escapes every value, and makes the HTML itself. It never publishes HTML that came from the pull request.
- **The number comes from GitHub.** If the report said which pull request to comment on, one pull request could write on another.
- **A page without scripts.** The report is one file and loads nothing. A Content Security Policy forbids scripts, so even an escaping mistake could not run code.
- **Download first, then close the door.** Providers come from the internet before the rehearsal. The rehearsal has no internet.

**Likely questions**

1. *Why not `pull_request_target`? It can comment directly.*
   It runs with a token that can write. If it also checks out the pull request's code, a stranger's code gets that token. Splitting the work avoids this.

2. *Can someone fake a "Passed"?*
   Yes, in the comment. A pull request can change its own workflow and upload any report. That is why the comment is advice. The gate in Phase 4 must not trust it.

3. *What do you compare in a pull request?*
   The target branch with the merged result, not with the branch itself. If main has moved on, comparing with the branch would look as if the pull request removes the new things.

4. *Why does "Needs attention" not turn the check red?*
   It means that a person should look. If unknown things always blocked, people would switch the tool off.

**Trade-offs**
- Two workflow files instead of one. That is the price of working safely for forks.
- Installing from the checkout takes longer than a ready image, but the code, the image versions and the coverage list can't drift apart.

## Phase 4: the gate to real AWS

**What we built.** After a merge, GitHub rehearses the change again, makes the real plan, and compares the two. A person approves, and exactly that plan is applied. Everything else is blocked with a reason.

**Main ideas**
- **State** is Terraform's list of what it made. If the list is empty or old, Terraform wants to create everything again. The code looks fine, so a review can't see it. Comparing the actions does.
- **A saved plan is a promise.** `terraform apply` without a plan file makes a new plan, and that can differ from what the person approved. With the file it does exactly that, or refuses if the state has changed.
- **OIDC instead of keys.** GitHub signs a token that says "this is a job of this repo, on this branch, in this environment". AWS checks the signature and gives credentials for an hour. There is no key to steal.
- **Two roles, because planning and applying need different rights.** The plan role can't change anything. The apply role only trusts the subject `environment:production`, and GitHub gives that to a job only after the approval.
- **Permissions boundary.** A role that may create roles could create an administrator. The boundary is an upper limit, and our apply role can only create roles that have it.
- **Locking and staleness are different things.** The lock stops two applies at the same time. The check for an old plan stops an apply that comes later but was planned earlier.

**Likely questions**

1. *Why rehearse again on main, if the pull request was rehearsed?*
   Someone who can open a pull request can change its workflow and upload a fake "Passed". And main may have moved on. The gate only believes the rehearsal of its own run.

2. *What does the gate compare?*
   Action, address and, for updates, the names of the changed attributes. If the rehearsal updated one function and the real plan creates fourteen things, it stops. It doesn't compare values, because account IDs and URLs always differ.

3. *How did you test an empty state without danger?*
   The workflow has a drill. It makes a real plan with a state file that doesn't exist, and the deploy job can't start in a drill. The plan role couldn't write anything anyway.

4. *What was the trap in the AWS sign-in?*
   Since July 2026 GitHub puts numeric IDs into the subject for new repos: `repo:owner@ID/repo@ID:...`. Most examples still show the old form, and that would never match.

5. *What can still go wrong?*
   The approver can write a poor reason. The first deploy here says "approved production", and the gate accepted it, because it can only check that there is one. Also, a repo administrator can change the workflow itself.

**Trade-offs**
- The rehearsal runs twice, in the pull request and on main. That costs about 3 minutes and closes the biggest hole.
- After an apply that failed halfway, a person has to repair things. An automatic way out would also be a way around the gate.
- The `live` folder is a copy of the example with protections added. Terraform can't switch `prevent_destroy` on from outside.

## Phase 5: how far can it be trusted?

**What we built.** Twenty changes, each rehearsed three times on the emulator and run once on real AWS. A script compares the two and counts the misses. Five changes stayed unseen until the engine was frozen. The numbers are in [results.md](results.md).

**Main ideas**
- **A false "Passed" is the worst mistake.** A false alarm costs a look. A false "Passed" costs an outage, and people stop checking because the tool said it was fine. So we count it on its own.
- **Write the expected results first.** If you write them afterwards, you explain what you see instead of testing it. Git shows the order: the expectations were committed before the runs.
- **Keep some changes unseen.** If you improve the rules with the same changes that you score, you only measure how well you fitted them. It is the same reason why machine learning has a test set.
- **"Never tested" is not "a small gap".** Our one false "Passed" came from mixing these up. The list knew that nobody had compared the setting, and the rule still allowed `Passed`.
- **An emulator checks the request, not your account.** Limits, names that other people own and roles that don't exist are facts of the real account. Most of the gaps are of this kind.

**Likely questions**

1. *What was your worst result?*
   Reserving 5 executions for a Lambda function. The rehearsal said `Passed`, and AWS refused it, because the account must keep 10 free. Now a setting that was never compared with real AWS can't get `Passed`.

2. *What did that fix cost?*
   More "I don't know". A longer worker timeout works fine on AWS. The old rules said `Passed`, the new ones say "not covered". I prefer that, because the old answer was right by luck.

3. *Did the unseen changes find anything?*
   Yes, a false alarm. A queue rule that refuses plain HTTP breaks the app in the emulator, because the emulator only speaks HTTP. It was one of the unseen changes, so I published the miss first and fixed it afterwards, outside the score. Now the report says that it can't tell. The price: if another part of the same change really breaks the app, it also says only `Needs attention`.

4. *Why not just read the plan?*
   A plan shows replacements, and that finds some of the problems. It can't show a removed permission that breaks the app, or a setting that AWS refuses. But a plan takes seconds, so use both.

5. *Is 20 changes enough?*
   No. It is one small stack, one AWS run per change, and I wrote both the tool and the changes. It shows where the tool fails. It doesn't prove a percentage for other people's code.

**Trade-offs**
- A stricter rule gives fewer wrong "Passed" and more "Needs attention". If there are too many, people stop reading them. The way out is to compare more settings with real AWS, not to loosen the rule.
- One AWS run per change saves time and credits, but a rare effect can be missed. Change 9 hung in one of six emulator runs, so rare effects do exist.

## Phase 6: launch

**What we built.** A README that a stranger can follow, a sample report page, a threat model and a video script. Then we did what the README says in a new repo with another app, to see if it is true.

**Main ideas**
- **A README is a claim, so test it.** "Works on my machine" hides everything that is already installed there. A new repo and a fresh GitHub runner have nothing.
- **A threat model asks three questions:** what is worth protecting, who could attack it and how, and what is still open. The last one is the useful part. A list with only solved problems is advertising.
- **Pin by commit, not by tag.** A tag can be moved to other code later, a commit can't. That is why the README shows a long commit ID.
- **Say how a sample was made.** The report page is from a recorded run and says so at the top.

**Likely questions**

1. *What is the most dangerous part of your tool?*
   The emulator needs the Docker socket, and that means control of the whole machine. On GitHub it is a throwaway runner without secrets. On a laptop it is your laptop, so the README says: only rehearse code you trust.

2. *Can someone fake a "Passed"?*
   In the comment, yes, if they fake all results so that they fit together. So the comment is advice. The deploy gate never reads it and rehearses again on main.

3. *How is this different from keepstack?*
   It also applies a pull request on top of the base version, so that idea isn't mine. Its README doesn't show traffic during the change, a check that data survived, enforced permissions, going back, a comparison with real AWS or a deploy gate. I only read its README, so I say "doesn't show" and not "can't".

4. *Who could still get around your gate?*
   Whoever controls my GitHub account. I approve my own deploys. In a team, a second person should approve and the main branch should be protected.

**Trade-offs**
- The README shows the 3 of 5 next to the 18 of 20. That looks weaker, but the first person who opens the results would find it anyway.
- The gate stays a workflow to copy, not an Action. A ready-made one would need the AWS setup of every user.
