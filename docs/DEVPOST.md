# Text for the Devpost form

Each part below belongs into the field with the same name. Every number comes from [RESULTS.md](RESULTS.md) or from the stored run
`9352da6439fa`.

## Project name

Amends: product recall for AI decisions

## Elevator pitch

When a document that AI agents trusted turns out to be wrong, Amends finds every decision it spoiled, proves the difference, and prepares what each person is owed. You approve.

## Links

- Try it: https://main.d2pgnv4imf6l2c.amplifyapp.com (no login)
- Code: https://github.com/harshendram/H-N
- For judges: https://github.com/harshendram/H-N/blob/main/JUDGES.md
- Architecture & Setup Summary: https://github.com/harshendram/H-N/blob/main/docs/pdf/Amends_Architecture_and_Setup_Summary.pdf
- Film: the link from the README (put it into the field for the video). Its full text: https://github.com/harshendram/H-N/blob/main/docs/film.md
- Technical report: https://github.com/harshendram/H-N/blob/main/docs/pdf/Amends_Technical_Report.pdf

## Inspiration

Car makers can recall a faulty part. Whoever runs AI agents cannot recall a faulty fact.

Agents decide by reading documents: policies, bulletins, scores, prompts. When one of them is wrong, teams fix the document, and the next
customer gets the right answer. The customers who were already refused stay refused. Nobody knows who they are, because nobody recorded what
each decision was based on. And asking the agents again does not settle it, because a language model can answer the same question differently
each time. Some results would change by pure chance.

We wanted the missing step: a product recall for decisions.

## What it does

You say in plain words what went wrong, for example: "Samir Quintero had receipts for a hotel and meals after a cancelled flight during the IT
outage, and we refused everything."

1. **A crew of agents finds the cause.** The Investigator searches, reads, opens the case, and tests its correction on one real decision. Code
   accepts the correction only if it fits exactly once, if its reason is a word-for-word quote, and if the trial was really made.
2. **The recall engine finds everyone.** It follows recorded links from the wrong document to every decision that could depend on it, and asks
   the original agents again, with the original and with the corrected text. An exact test decides whether the difference is real or luck.
3. **Other agents doubt and explain.** The Challenger picks results it does not believe, and they are replayed in full. The Examiner explains
   unclear cases. The Correspondent writes the letter, and the Proofreader sends it back until it says only what the facts support.
4. **You decide.** Code computes one net amount per person. Nothing moves before you approve exactly the list you saw. Every payment is made once, even
   if the worker dies halfway.

In the recorded run, this took 34 seconds and $0.12 in new model calls: 315 decisions checked, 141 would have been different, 116 people should get
$12,556.58. The answers for the full recall had been bought before; all 2,497 of them together cost $2.75.

The website shows all of this as a house that is cut open. Each room is a part of the running system, and each capsule is one real decision. You
can write your own complaint, try an attack, and stop the worker at any moment.

## How we built it

- **Agents:** plain Python with asyncio and no agent framework, so that every rule about who works when is in one file. Tool calling with up to three
  tools at once, strict JSON schemas for every answer, `gpt-5.4-mini` for decisions and `gpt-5.4` for finding, doubting and proofreading, on
  Azure AI Foundry.
- **One idea carries the architecture:** a recall is a pure function of the ledger and the stored model answers. So crash recovery is "run it
  again", no stored answer is bought twice, and anybody can check our results without a model key.
- **State:** PostgreSQL holds the ledger, the answers, the queue, the crew's log, the payment outbox, the rate limit and the budget. Workers hold jobs by
  lease. The crew's log is trace, memory and checkpoint in one.
- **Memory:** every kind has one place and one kind of writer. The ledger is never changed by a recall. The notes that agents wrote for later agents are
  repaired by it.
- **Latency:** up to three tools at once, three branches side by side, and no answer bought twice. In the recorded run, 57.6 seconds of model time took 33.8
  seconds. The rest is the provider's rate limit, so we ask less: 111 of 315 decisions were settled after two answers.
- **Statistics:** an exact permutation test in up to three looks, with control of the false discovery rate over the whole list.
- **For other agents:** an MCP server with five tools. None of them can approve.
- **Cloud:** AWS with CDK. Amplify, API Gateway, ECS Fargate, RDS, Secrets Manager, CloudWatch. Database and load balancer have no public address.
- **Website:** React, TypeScript and three.js. The house was built and lit with our own Python scripts in Blender.
- **Tests:** 158 for Python and 9 for the website. They crash workers at different moments and let payments fail at random.

**Adaption Labs.** We built two connections to the partner's platform: a second model family for the two agents that check the others, and the export of
finished recalls as training data for Adaptive Data. We had no key, so both were tested only against a local stand-in and are switched off. No
result of ours uses them.

**Built with the help of AI coding tools.**

## What is real, and what is simulated

Real: 254 flights from the US Department of Transportation, 78 corrected scores from the US National Vulnerability Database, every model answer, and every
number in our results. Invented: both companies, the people, their claims and the policies. Simulated: the bank, the letters and the tickets.
No money and no message leaves the system.

## Challenges we ran into

- **Telling a real change from luck.** Running everything again once found 81 of 83 truly changed decisions, but also changed 27 others by
  mistake. Amends changed 1 by mistake. The price: it sent 37 decisions to a person, 24 of them without need.
- **Stopping an agent that is sure of itself.** An agent can propose a good-looking edit with an invented reason. So the reason must be a real
  quote, and the edit must have been tested. In the last test, 5 attempts did not pass the checks in code.
- **Dying at the worst moment.** The bank has paid, and the worker dies before it notes that down. The next worker sends the order again,
  with the same key, and the bank takes each key once.
- **Testing honestly.** The first 24 complaints showed that the Investigator was too strict, so we changed its instructions. After that, those
  complaints proved nothing any more. We wrote 24 new ones, with the right answers fixed before the model saw them.

## What is new

- **Propose, prove, then recall.** An agent's idea about the cause counts only after an exact edit, a real quote and a trial on a past decision.
- **Doubt is replayed, not believed.** The Challenger does not win by arguing. Its objection starts a controlled replay, and the replay decides.
- **A crew that waits without holding a worker.** It hands over to a long calculation and is woken up by its end.

Tracing shows what a run did, evaluation tests the next version, guardrails act before an action, and undo takes an action back. We found no tool that tells
which past decisions about people a wrong text changed, and what each person is owed. A search can miss things.

## Accomplishments that we're proud of

- On the 24 new complaints, the crew corrected 9 of 12 faults, proposed no wrong edit, and left all 12 groundless complaints alone. In the 3 missed
  cases it found the document and then gave up, because it could not test its edit on a past case with a clear result.
- Only 1 of the 431 decisions in our benchmark was wrongly changed. (456 were drawn. 25 have no single right answer and are set aside.)
- All 2,800 recorded model requests can be rebuilt letter for letter.
- We stopped the real container on AWS in the middle of a recall. The second attempt found the same people and the same amounts.

## What we learned

- **Give agents the search, and code the proof.** Agents are good at finding, doubting and explaining. What counts as proof, and what somebody is
  owed, should not depend on how convincing a text sounds.
- **Ask twice, in two worlds.** Without a control, a changed answer means very little.
- **Our own guess was wrong.** We expected that wrong decisions often harm the same person's next claim. In our airline data that happened in 1 of 105 later
  claims. We say so instead of changing the policy until the number looks better.

## What's next for Amends

- Sign-in, roles, and approval by two people
- Import of decisions from existing traces
- A second model family for the agents that check the others, and a measurement of whether it helps
- Training agents with recall data, and measuring whether they repeat fewer mistakes
- Watching documents, and suggesting a recall when a new version contradicts the old one

## Built with

`python` `fastapi` `asyncio` `postgresql` `azure-ai-foundry` `openai` `mcp` `react` `typescript` `three.js` `vite` `blender` `docker` `amazon-web-services`
`aws-cdk` `aws-amplify` `amazon-ecs` `aws-fargate` `amazon-rds` `github-actions`

## Team

- **Naomi** ([@paccmann218](https://github.com/paccmann218)): the first idea and research, an early prototype, testing and feedback
- **Harshendra M** ([@harshendram](https://github.com/harshendram)): the agents, the recall engine, the website and the deployment

## Credits

Film voice: ElevenLabs. This product uses the NVD API but is not endorsed or certified by the NVD.
