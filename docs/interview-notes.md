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
