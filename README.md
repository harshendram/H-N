# Amends

**Product recall for AI decisions.** When a fact turns out to be wrong, Amends finds every past AI decision that would have
been different, and makes it right.

**[Open the live site](https://main.d2pgnv4imf6l2c.amplifyapp.com)** (no login) ·
[Results](docs/RESULTS.md) · [For judges](JUDGES.md) · [Architecture](docs/ARCHITECTURE.md) ·
[What already exists](docs/PRIOR_ART.md) · [Limits](docs/LIMITS.md)

![The Recall House during a recall: capsules carry decisions through glass tubes between six rooms](docs/house.jpg)

## The problem

An airline's AI agents decide hundreds of claims with the help of a bulletin. A week later, the bulletin turns out to be
wrong. Correcting it helps the next passenger. But who was already refused, and what are they owed?

Three things make this hard:

1. **Asking again is not enough.** A language model can answer the same question differently. A simple re-run flags people
   whose case never changed.
2. **People need a remedy, not a report.** One correct amount each, approved by a person and paid once.
3. **Decisions build on each other.** The airline gives one goodwill credit a year. If the first claim is decided
   differently, the next one may change too, although it never read the wrong bulletin. This turned out to be rare: in
   our outage recall, 1 of 105 later claims changed, and nobody was confirmed worse off because of it.

## What Amends does

| Step | How |
|---|---|
| **Reach** | Follows recorded links from the wrong document to every decision that it could have touched |
| **Replay both worlds** | Asks the same model again with the corrected document *and* with the original one, and compares the two sets of answers |
| **Spread, then stop** | Passes changed answers on to later decisions. Stops where nothing changed |
| **Make amends** | Code computes one net amount per person. A person approves the exact list. Payments survive crashes without paying twice |
| **Check itself** | Rebuilds its own records letter for letter, replays a random sample, and lets a stronger model argue against the result |

## Try it in two minutes

The site is a house that is cut open. Every room is a part of the running system, and glass tubes carry decisions between
the rooms, one capsule each.

1. Press **Yes, show me**. Remy, the guide, takes you through one case: Samir Quintero was refused $490, because a bulletin was
   wrong. You correct the sentence, and the same agents answer again.
2. Let all 600 decisions be checked, and stop the worker halfway. Another one takes over and arrives at the same result.
3. Stamp the approval, and stop the worker again while it pays. Orders are sent twice, and nobody is paid twice.
4. Choose **Change a rule yourself**. Now the model is really asked, about a rule that you changed.

**Live architecture** shows the same house as a drawing of the system, with live numbers. **Walk inside** lets you look around.
Click a capsule or a person for the full **trace** of a decision: what each agent read, the exact request, and every answer.
**Flat view** shows the same data without 3D. The site chooses it by itself in browsers without 3D graphics.

The second desk, **Patch desk**, uses the same engine on real corrections of severity scores from the US National Vulnerability
Database.

## Does it work?

Five corrections, 456 decisions. For each one we know the truth: ten fresh model answers in each world. 83 decisions truly
changed. Every method was given the same decisions ([all tables](docs/RESULTS.md)).

| Method | Found | Missed | Sent to a person | Wrongly changed | Sent to a person without need |
|---|---|---|---|---|---|
| **Amends** | 68 | 2 | 13 | **1** | 24 |
| Run everything again once | 81 | 2 | 0 | 27 | 0 |
| Majority of five new runs | 82 | 1 | 0 | 21 | 0 |
| Ask a model what would change | 75 | 8 | 0 | 54 | 0 |
| Everyone who read the document | 81 | 2 | 0 | 249 | 0 |

- **What you gain:** almost no false alarms. After a rewording that changes nothing, a single re-run still changes 9 of 78
  decisions. Amends changes none.
- **What it costs:** a person has to look at 37 of the 456 decisions, and 24 of those looks were not needed.
- **Where it is weak:** the faulty prompt release. Four decisions truly changed. Amends confirmed none of them by itself and
  sent all four to a person.

## Use it for your own agents

A team of agents has to do one thing: get its data through a `Desk`, which records what each decision was based on.

```python
desk = Desk(pool, WORLD, model)
await desk.publish(policy, order)  # documents that agents may read
await desk.open("order-17", "ana", "Ana Silva")  # a case about a person
await desk.step("clerk", "order-17", [Read("policy", "source", "policy", 1), Read("order", "source", "order-17", 1)])
```

From then on, any of these documents can be recalled. [`examples/refunds.py`](examples/refunds.py) is a complete refund desk in
one file, with its recall. It runs in seconds without a model key: `uv run python -m examples.refunds`.

## Run it yourself

You need Docker. No model key is needed, because all answers behind the ready-made recalls are stored in the repository.

```sh
git clone https://github.com/harshendram/H-N && cd H-N
docker compose --profile demo up --build     # http://localhost:8000
```

To ask new questions, copy `.env.example` to `.env` and add an Azure AI Foundry key. Spending limits are enforced in code.

For development: `docker compose up -d db`, `uv sync`, `uv run pytest -n 4`. To deploy on AWS: `make deploy`, then
`bash scripts/remote.sh python -m amends.snapshot load`.

## Where things are

| Folder | Content |
|---|---|
| `amends/recall/` | The engine: reach, replay, statistics, verdict, remedy, payments, audit |
| `amends/runtime/` | Model calls, shared rate limit, budget |
| `worlds/` | The two demo desks. The engine does not know about either |
| `examples/` | A new desk in one file |
| `bench/` | The benchmark, and the answers of every method |
| `web/`, `infra/` | Interface (React, three.js) and AWS setup (CDK) |
| `art/` | The Recall House: every model and its light, made by Python scripts for Blender |

## What is real and what is not

- **Real:** flights, delays and causes (US Department of Transportation, July 2024); vulnerabilities, scores and their
  corrections (NVD, December 2026); every model answer.
- **Invented:** both companies, all people, their claims and messages, and the policies.
- **Simulated:** payments, letters and tickets. Nothing leaves the system.

## Credits

Data: [US Bureau of Transportation Statistics](https://www.transtats.bts.gov/) and the
[National Vulnerability Database](https://nvd.nist.gov/). This product uses the NVD API but is not endorsed or certified by
the NVD. Models: `gpt-5.4-mini` and `gpt-5.4` on Azure AI Foundry. Libraries: FastAPI, asyncpg, httpx, Pydantic, Uvicorn,
React, Vite, three.js and AWS CDK. All 3D models and surfaces are our own, made with Blender. Font: Archivo (SIL Open Font
License). Built with the help of AI coding tools.

MIT License.
