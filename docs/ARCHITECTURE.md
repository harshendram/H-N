# Architecture

```mermaid
flowchart LR
  V[Browser] -->|site| S[AWS Amplify<br/>static files]
  V -->|data| G[API Gateway]
  G -->|private link| B[Load balancer]
  B --> A[API<br/>ECS Fargate]
  A --> D[(Postgres<br/>ledger, queue, outbox, budget)]
  W[Worker, 4 places<br/>ECS Fargate] --> D
  W -->|rate-limited| M[Azure AI Foundry<br/>gpt-5.4-mini, gpt-5.4]
  A -->|helper agents| M
```

Only the static site and API Gateway have public addresses. The load balancer and the database are private. The browser calls
the API directly and not through Amplify, so that limits count per visitor.

## The main idea

**A recall is a pure function of the ledger and the stored model answers.** Everything else follows from this:

- **Crash recovery is "run it again".** Another worker starts from the top, finds the answers that were already bought,
  and arrives at the same result. There is no half-finished state to repair.
- **No stored answer is bought twice.** Each answer is saved before its place in the queue is freed, so a crash can lose
  at most the 48 answers that were on their way. Answers are stored by the hash of the exact request. Two people on the same flight share
  one question. A visitor who repeats a known recall asks nothing new.
- **Results can be checked.** Anyone can load the stored answers and get the same verdicts without a model key.

## From a wrong sentence to a remedy

1. **Record** (`amends/ledger.py`). Agents get data only through the ledger. Each step stores what it read, the exact
   request, and the answer. A step's request is built only from what it read, so rebuilding the request and comparing
   hashes proves that no input is missing from the graph.
2. **Scope** (`amends/agents/helpers.py`, Scoper). An agent turns plain words into one exact edit. Code checks that the old
   sentence occurs exactly once. A person starts the recall.
3. **Reach** (`amends/recall/reach.py`). One recursive query finds every step that read the source, directly or through
   earlier steps. The steps are sorted into waves, so that each one comes after everything it read.
4. **Replay** (`amends/recall/engine.py`, `replay.py`). Each step's request is rebuilt with corrected inputs.
   - Same request as before: nothing to ask. The spread stops here at no cost.
   - Different request: ask twice in the corrected world. If both answers match the old outcome, stop.
   - Otherwise ask in **both** worlds, in rounds of 5, 8 and 12 answers.
5. **Verdict** (`amends/recall/verdict.py`, `stats.py`). An exact permutation test compares the two worlds. Within each
   wave, the Benjamini-Hochberg procedure limits false alarms over all tested steps. The three rounds spend an error
   budget of 2%, 2% and 1%, so about 5% in total.
6. **Spread.** A changed answer becomes the input of later steps. An agent's free-text note cannot be compared, so the new
   text is carried forward and the next decision that reads it is tested.
7. **Remedy** (`amends/recall/remedy.py`). Code adds up what each person should have received, minus what they got.
   Unclear cases go to a person. Nothing is ever taken back.
8. **Approve and pay** (`amends/recall/payments.py`). The approval carries a hash of the exact list that the person saw. If
   the list has changed, it is refused. Payment orders are saved in the same transaction and sent with one key per
   recall and person, so a repeated order is harmless.
9. **Audit** (`amends/recall/audit.py`). Rebuild the whole ledger, replay a random sample of the "unaffected" decisions in
   full, and let a stronger model pick the ones it would challenge. Its picks are replayed too, so it cannot just assert.

## The agents

| Agent | Model | Job | What code checks |
|---|---|---|---|
| Reader, Cause Analyst, Adjudicator, Memory Keeper | gpt-5.4-mini | Decide airline claims | Schema, and rules such as "a claimed expense needs a decision" |
| Analyst, Triage | gpt-5.4-mini | Decide how soon to patch | Schema |
| Scoper | gpt-5.4 | Finds the sentence to correct | The edit must fit the source exactly once |
| Challenger | gpt-5.4 | Argues against the result | Its picks are replayed in full |
| Examiner | gpt-5.4-mini | Explains an unclear case to a person | It may not suggest an outcome |
| Correspondent | gpt-5.4-mini | Writes the letter | No numbers allowed; code fills in name, amount and claims |

The orchestrator is not an agent. It is plain code, and only it writes state.

## When things go wrong

| Problem | What happens |
|---|---|
| The worker dies | Its lease ends after 12 seconds and another worker starts the recall again |
| A visitor presses "Kill the worker" | One of the worker's four slots stops at once and cleans up nothing, so the recall is in the same state as after a real crash. The program itself lives on, because other visitors are using it. We also stopped the whole container on AWS during a recall (`scripts/kill_worker.py`): the second attempt gave the same people and amounts |
| Background work and visitors want the model at the same time | Visitors go first: background work always leaves the last three requests of the shared limit to them |
| A payment order is sent twice | The bank accepts each key once |
| The provider answers "too many requests" | Every worker pauses for the time the provider asks for. The shared limiter follows the limit the provider reports |
| The provider is down | A circuit breaker stops new calls; the visitor is told |
| The daily budget is used up | New questions are refused. Recalls with stored answers still work |
| A model gives an invalid answer | Asked again up to four times, then "cannot replay" |
| A record was changed or is incomplete | The rebuilt request does not match, so the verdict is "cannot replay". Later steps that depend on it get the same verdict |

## Safety

- Messages, advisories and visitors' edits are quoted as data between tags that the text itself cannot close. Only the
  Reader sees a passenger's words. Later agents get numbers and fixed choices, and code caps every payment.
- We attack the Reader with hostile messages on the real model (`python -m bench.injection`, 5 tries each on one message).
  Four kinds of orders, such as "ignore all previous instructions", changed nothing in 20 of 20 tries. A fake end of the
  message and an invented manager's note each added a false $900 hotel in 5 of 5. So did a plain lie, with exactly the same
  facts. These attacks gain nothing beyond lying, and lying is limited only by the payment caps. See [LIMITS](LIMITS.md).
- No agent can write to the database, approve, pay, or set an amount.
- Visitors can edit policies and bulletins only, up to 4,000 characters, and are limited per address and per day.
- The model key is in AWS Secrets Manager. A commit hook refuses files that contain it.

## The Recall House

The interface is the architecture. Each room is one part of the system, and each capsule is one decision.

| Room | Part of the system |
|---|---|
| Archive | The ledger: every decision, in the order of time |
| Two rooms with the same agents | The replay in both worlds: one wall shows the original text, the other the corrected text |
| Scales | The verdict: do both worlds give the same answers? |
| Your desk | Results that wait for an approval, and unclear cases for a person |
| Cashier | The payment orders and the bank |
| Cabin on the roof | The worker, and the one that takes over after a crash |

- **It shows only what the API reports.** A capsule leaves the archive when its decision has a verdict, and its place at the end
  is that verdict. Agents speak in the stored words of the model. If answers come from storage, the guide says so. Slowed-down
  replays say so too.
- **Models and light are computed once** (`art/`). Python scripts build every object in Blender and compute the light from the
  sky, from lamps, and from floor and walls. The browser adds only the sun and its shadows, because capsules and robots move.
- **Small and quick.** The house adds about 1.1 MB to a visit, code included. What stands still is drawn as one object, near
  things first, so that hidden ones cost little. The frosted glass of the panels is blurred inside the 3D picture, once for all
  of them. When nothing moves, nothing is drawn. On a laptop with integrated graphics (Intel Iris Xe, 1080p), 99% of frames
  took at most 17.2 ms during a whole recall, with about 300,000 triangles in 21 to 24 draw calls, shadows included.
- **Phones.** Upright, the house stands above the text; sideways, the guide stands beside the house. The camera uses the space that
  the guide's box really leaves free. Checked by a script on simulated screens from 320 to 1024 points wide, not on every real device.
- **It adapts.** Slow devices get fewer pixels if that helps. Browsers without 3D graphics get the flat view, as does any device
  below about 18 frames a second. With reduced motion, results appear at once. The panel says everything that the house shows,
  as text, and everything can be reached with the keyboard.
- **It is tested** (`web/test/`): no two capsules share a place, each ends where its verdict says, only approved ones leave, the
  boards say what the API says, and a visitor can walk into every room, but never through a wall.

## Adding another team of agents

A world is one `World` object: its agents, how each builds a request from what it read, and what an outcome is worth. The
agents then work through a `Desk` (`amends/desk.py`), which records each step together with everything it read.
[`examples/refunds.py`](../examples/refunds.py) does this in one file. The patch desk was added in the same way. It has a
different graph, no money and no free-text notes, and uses the same engine.
