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
