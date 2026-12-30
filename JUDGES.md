# For judges

Every claim we make, and how to check it. The first table needs only a browser.

## In the browser

Site: https://main.d2pgnv4imf6l2c.amplifyapp.com

The same version also runs directly on our API: https://tj9tcc0043.execute-api.us-east-1.amazonaws.com

| Claim | How to check |
|---|---|
| A change that spreads to a later decision is followed | Recall **The outage bulletin was wrong** and open the person under **Two decisions changed**. This is rare: 1 of 105 later claims changed |
| It works on your correction, not only on ours | **Change a rule yourself**. The answers are new, so this takes one or two minutes |
| A crash changes nothing | Tick **Kill the worker halfway** before you start |
| Every checked decision can be filed with its evidence | **Download every checked decision** under a finished recall |
| Nobody is paid twice | Approve with the button that kills the worker. The page then shows orders sent, people paid, and payments made twice |
| Every decision has a full trace | Finish a recall, click a capsule or a person, then **Open the full trace**: what each agent read, the exact request, every answer in both worlds, time, tokens and cost |
| The architecture view is live | Start a recall, then open **Live architecture**. The numbers come from `/api/system`, and a link lights up only when `/api/recalls/{id}` reports an event |
| The house shows real data, not an animation | Its counts are those of `/api/recalls/airline-outage-a320`: 141 capsules on the shelf above your desk, 11 in the tray for a person, 163 back in the archive |
| The agents say only what the model wrote | Click an agent, then compare its words with the same step in the trace |
| A correction that changes nothing puts nobody in the wrong | Recall **A rewording that changes nothing**: 0 of 600 decisions are changed. The price of that caution: 84 stayed unclear and wait for a person |

## On your machine

Start with `docker compose up -d --wait db`, `uv sync` and `uv run python -m amends.snapshot load`. No model key is needed.

| Claim | Command |
|---|---|
| The record is complete: every recorded model request can be rebuilt letter for letter | `uv run python -m bench.verify` |
| The published verdicts follow from the stored answers | the same command, second part |
| Published tables come from the committed result files | `make bench`, then `git diff docs/RESULTS.md` shows no change |
| A crashed recall reaches the same result, and loses at most the answers that were on their way | `uv run pytest tests/test_engine.py tests/test_replay.py tests/test_worker.py` |
| One payment per person, wherever workers die | `uv run pytest tests/test_money.py` |
| An approval lapses when the list has changed | the same file |
| A new team of agents fits into one file | `uv run python -m examples.refunds` |
| The audit finds a planted miss | `uv run pytest tests/test_audit.py` |
| The house shows the data, and only the data | `cd web && pnpm install && pnpm test`. With the site running: `node test/story.mjs http://localhost:8000` compares the guide's story with the stored answers |
| The decision rules were fixed before the benchmark | `git log --follow amends/recall/verdict.py` compared with `git log bench/results` |

## By the criteria

- **Architecture and technical depth.** A recall is a pure function of the ledger and the stored answers. That one choice
  gives crash recovery, reuse and checkable results. See [ARCHITECTURE](docs/ARCHITECTURE.md).
- **Originality.** [PRIOR_ART](docs/PRIOR_ART.md) lists the closest work and says exactly what we do not claim.
- **Utility.** [RESULTS](docs/RESULTS.md) compares Amends with simpler ways to do the job, including where those are enough.
- **What it cannot do.** [LIMITS](docs/LIMITS.md).
