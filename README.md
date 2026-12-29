# Amends

**Product recall for AI decisions.** When a fact turns out to be wrong, Amends finds every past AI decision that would have
been different, and makes it right.

**[Open the live site](https://tj9tcc0043.execute-api.us-east-1.amazonaws.com)** (no login) ·
[Results](docs/RESULTS.md) · [For judges](JUDGES.md) · [Architecture](docs/ARCHITECTURE.md) ·
[What already exists](docs/PRIOR_ART.md) · [Limits](docs/LIMITS.md)

![A finished recall in the baggage hall: 315 decisions checked, 116 people owed $12,556.58](docs/hall.jpg)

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

The site is a baggage hall. Each suitcase is one real decision, standing in the lane of the day on which it was made.

1. Choose **The outage bulletin was wrong**. Suitcases that relied on the bulletin roll through two scanners, one for each
   version of the text, and are sorted: recalled, a person decides, or back to their lane.
2. Click a suitcase to see the person, both sets of answers, and why the decision counts as changed or not.
3. Approve a group. Choose the button that also kills the worker, and watch that nobody is paid twice. Paid suitcases leave
   through the gate.
4. Choose **Change a rule yourself**, edit a sentence, and see who would have been affected.

**Plain view** shows the same data as flat dots. The site chooses it by itself in browsers without 3D graphics.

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
| `art/` | The baggage hall: every model and its light, made by Python scripts for Blender |

## What is real and what is not

- **Real:** flights, delays and causes (US Department of Transportation, July 2024); vulnerabilities, scores and their
  corrections (NVD, December 2026); every model answer.
- **Invented:** both companies, all people, their claims and messages, and the policies.
- **Simulated:** payments, letters and tickets. Nothing leaves the system.

## Credits

Data: [US Bureau of Transportation Statistics](https://www.transtats.bts.gov/) and the
[National Vulnerability Database](https://nvd.nist.gov/). This product uses the NVD API but is not endorsed or certified by
the NVD. Models: `gpt-5.4-mini` and `gpt-5.4` on Azure AI Foundry. Libraries: FastAPI, asyncpg, httpx, Pydantic, Uvicorn,
React, Vite, three.js and AWS CDK. All 3D models are our own, made with Blender. Font: Archivo (SIL Open Font License). Built with the help of AI coding tools.

MIT License.
