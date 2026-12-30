# Security

## Report a problem

Please report a vulnerability in private: open the **Security** tab of this repository and choose **Report a vulnerability**. Do not
open a public issue for it. Say what you did, what happened, and what you expected. A short script or a request that shows the problem helps most.

This is a hackathon project by two people. We cannot promise a time for the answer. Only the newest state of the `main` branch is maintained.

## What we would like to hear about

- A way to be paid twice, to approve a list that you did not see, or to change a recorded decision
- Text in a complaint, a document or a passenger's message that makes an agent do something its tools should not allow
- A proposal of the Investigator that passes the gate in code without a real quote or without a trial
- A way around the budget or the limits per visitor
- Any place where a key becomes readable

## Known, and described openly

- **Nobody signs in.** Every visitor can approve payments in a recall, and can read another visitor's recall if they know its address. There
  are no real accounts behind the demo. A real product needs sign-in, roles and approval by two people.
- **The demo airline believes what a passenger writes.** An invented manager's note or a plain lie adds a claim. Payment caps limit it. We
  measured this, see [the README](README.md#security-and-prompt-injection) and [LIMITS](docs/LIMITS.md).
- **Stopping the worker is a feature** of the demo. It stops one slot, not the program.

## Please do not

- Test the live site with load, or try to use up its budget. Run your own copy: it needs no key.
- Attack the services that we build on, such as AWS, Azure or GitHub. Report problems there to their owners.

## How the project protects itself

| Risk | Protection |
|---|---|
| Orders hidden in outside text | Quoted as data between tags that the text cannot close. At the claims desk, only the first agent sees a passenger's words |
| An agent that is talked into something | Nobody in the crew has a tool that pays, approves, sets an amount or writes a record |
| Payment twice | Order and approval in one transaction, one key per recall and person |
| Runaway cost | Total and daily budget in US dollars, checked before every model call; limits per visitor |
| Leaked keys | Keys only in a git-ignored `.env` file and in AWS Secrets Manager |
| Open ports | Database and load balancer without a public address; containers with a read-only file system |
| Injected scripts on the site | A strict content security policy |
