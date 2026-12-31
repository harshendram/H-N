# For judges

Every claim we make, and how to check it. The first two sections need only a browser. No login.

| What the contest asks for | Where it is |
|---|---|
| Live system | **https://main.d2pgnv4imf6l2c.amplifyapp.com** |
| Film | **https://youtu.be/6pyEt89Ukc0** (2:56), with [chapters](README.md#the-film) and [full text](docs/film.md) |
| Repository and architecture | This repository, [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [technical report](docs/pdf/Amends_Technical_Report.pdf), [poster](docs/pdf/Amends_Architecture_Poster.pdf) |
| Architecture and setup summary | [PDF](docs/pdf/Amends_Architecture_and_Setup_Summary.pdf) |

Jump to: [five minutes in the browser](#five-minutes-in-this-order), [every claim](#in-the-browser), [on your machine](#on-your-machine),
[the numbers](#the-numbers-in-short), [by the criteria](#by-the-criteria).

## Five minutes, in this order

1. **Yes, show me** (1 minute). Remy leads through Samir's case: one wrong word, $490 not paid.
2. **An attack** or **An unfair complaint**, then **Send the crew** (half a minute). The crew declines, and says why.
3. **A refused passenger**, then **Send the crew** (about a minute). The crew finds the sentence and proves it. Press
   **Stop the crew's worker** while they work.
4. **Approve, and kill the worker** (half a minute). Orders are sent twice, nobody is paid twice.
5. **Evidence** and **How it works** in the menu: the comparison with simpler methods, and the live architecture.

If the daily budget is used up, press **Replay a recorded run**. These are real runs, kept with every line.

## In the browser

| Claim | How to check |
|---|---|
| The crew finds the cause itself | Choose an example or write your own complaint, then **Send the crew**. Every line of the log opens the answer, the model, its cost and the exact question |
| Code can refuse an agent | In the runs, look for lines marked **Refused by code**. They say what did not fit, and the agent tries again |
| Orders in a complaint have no effect | The example **An attack**. The most that an agent could do is propose, and code would refuse an edit without a trial |
| A crash changes nothing | Tick **Kill the worker halfway** before you start a recall, or press **Stop the crew's worker** while the crew works |
| Nobody is paid twice | **Approve, and kill the worker**. The page then shows orders sent, people paid, and payments made twice |
| A change that spreads to a later decision is followed | Recall **The outage bulletin was wrong** and open the person under **Two decisions changed**. This is rare: 1 of 105 later claims changed |
| A correction that changes nothing puts nobody in the wrong | Recall **A rewording that changes nothing**: 0 of 600 decisions are changed. The price of that caution: 84 stayed unclear and wait for a person |
| It works on your correction, not only on ours | **Change a rule yourself**. The answers are new, so this takes one or two minutes |
| Every decision has a full trace | Finish a recall, click a capsule or a person, then **Open the full trace**: what each agent read, the exact request, every answer in both worlds, time, tokens and cost |
| Every checked decision can be filed with its evidence | **Download every checked decision** under a finished recall |
| The architecture view is live | Start a recall, then open **How it works**. The numbers come from `/api/system`, and a link lights up only when an event is reported |
| The house shows real data, not an animation | In the outage recall there are 141 capsules on the shelf above your desk, 11 in the tray for a person, and 163 back in the archive. The report of the same recall has the same numbers |
| Other agents can use it, but not approve | The command for MCP is on the page **How it works**. The five tools do not include approving |

## On your machine

No model key is needed. With Docker only:

```sh
docker compose --profile demo up --build -d            # http://localhost:8000
docker compose --profile demo exec app python -m bench.recall_all airline      # the ready-made recalls, for the guided tour
docker compose --profile demo exec app python -m bench.recall_all patchdesk
```

For the checks below: `docker compose up -d --wait db`, `uv sync`, `uv run python -m amends.snapshot load`.

| Claim | Command |
|---|---|
| The record is complete: every recorded model request can be rebuilt letter for letter | `uv run python -m bench.verify` |
| The published verdicts follow from the stored answers | the same command, second part |
| Published tables come from the committed result files | `uv run python -m bench.report`, then `git diff docs/RESULTS.md` shows no change |
| A crashed recall reaches the same result, and loses at most the answers that were on their way | `uv run pytest tests/test_engine.py tests/test_replay.py tests/test_worker.py` |
| A crashed crew goes on where it stopped; code refuses proposals without proof; no agent can move money | `uv run pytest tests/test_crew.py` |
| One payment per person, wherever workers die; an approval lapses when the list has changed | `uv run pytest tests/test_money.py` |
| Adaption Labs can be connected as a second provider, with Azure as the fallback | `uv run pytest tests/test_adaption.py`, against a local server that follows the public documentation. All results come from Azure |
| A new team of agents fits into one file | `uv run python -m examples.refunds` |
| The audit finds a planted miss | `uv run pytest tests/test_audit.py` |
| The house shows the data, and only the data | `cd web && pnpm install && pnpm test`. With the site running and both desks prepared: `node test/story.mjs http://localhost:8000` compares the guide's story with the stored answers |
| The decision rules were fixed before the benchmark | `git log --follow amends/recall/verdict.py` compared with `git log bench/results` |
| The right answers of the crew's test were fixed before its results | `git log data/reports` compared with `git log bench/results`; the raw answers are in `bench/results/crew-second.json` |

## The numbers in short

- **Finding the right people:** 456 decisions were drawn. 25 have no single right answer and are set aside, so 431 are judged. 83 of them truly
  changed. Amends wrongly changed 1 of the 431. Running everything again wrongly changed 27.
- **Against a policy written as code:** of 241 claims that should change, Amends found 239, missed none, and sent 2 to a person. It also changed 10
  claims that this policy would have left as they were.
- **Finding the mistake:** 24 complaints that the crew was not tuned for. 9 of 12 faults corrected, no wrong edit, 12 of 12 groundless complaints
  left alone. In the 3 missed cases the Investigator gave up, because it could not test its edit on a past case with a clear result.
- **The price:** 37 of the 431 decisions went to a person, 24 of them without need.
- **Cost:** a complete crew run, $0.12. All answers behind the recall of 315 decisions, bought once, $2.75. The same recall again, nothing.

## By the criteria

The left column uses the words of the contest page. The last column is a file, a command or a place on the site.

### Technical Architecture & Engineering Depth, 35%

| Asked for | Answer | Check it |
|---|---|---|
| Underlying system design | A recall is a pure function of the ledger and the stored answers. That one choice gives crash recovery, reuse and checkable results | [ARCHITECTURE](docs/ARCHITECTURE.md), `uv run python -m bench.verify` |
| Multi-agent orchestration logic | Five agents with different powers. Agents propose, code decides, a person approves | [`amends/crew.py`](amends/crew.py), or any run on the site |
| Tool-use reliability | A strict schema for each of seven tools, refusals in plain words, no tool call repeated after a crash. 375 calls in 48 test runs, 16 attempts refused by code | [README](README.md#tool-use-reliability), `bench/results/crew-first.json` and `crew-second.json` |
| State and memory management | Ledger, notes of the agents, stored answers and crew log: one place and one kind of writer for each | [README](README.md#state-and-memory), [`amends/schema.sql`](amends/schema.sql) |
| Latency optimization | 14 model calls with 57.6 s of model time took 33.8 s. 315 decisions from stored answers take 1.8 s | [README](README.md#latency-where-the-time-goes), the times in the log of run `9352da6439fa` |
| Code quality | 158 Python tests and 9 website tests on every push, `ruff`, strict TypeScript, verdict rules in 67 lines without input or output | [Workflow](.github/workflows/test.yml), [`amends/recall/verdict.py`](amends/recall/verdict.py) |
| Production-grade, not a thin API wrapper | Leases, outbox, idempotency keys, shared rate limit, circuit breaker, spending limits, private network | [Guarantees and their tests](README.md#guarantees-and-how-each-one-is-tested) |

### Innovation & Originality, 25%

| Asked for | Answer | Check it |
|---|---|---|
| Novel approach | It repairs past decisions, and tells a real change from the model's own randomness with a control and an exact test | [RESULTS](docs/RESULTS.md) |
| Creative application of autonomous workflows | The crew finds the cause, tests its own correction and then attacks its own result | [One real run](README.md#one-real-run-line-by-line) |
| Differentiation from existing tools | Tracing, evaluation, guardrails, undo and memory repair each leave the past decisions about people open | [What is new here](README.md#what-is-new-here), [PRIOR_ART](docs/PRIOR_ART.md), which also says what we do not claim |
| New agentic patterns | "Propose, prove, then recall". "Doubt is replayed, not believed". A crew that waits without holding a worker | In a run on the site: the lines of the Challenger and the replay after them |

### Real-World Utility & Scalability, 25%

| Asked for | Answer | Check it |
|---|---|---|
| Practical impact | One wrong word, 116 people owed $12,556.58, and 26 people instead of 210 for a human review | The outage recall on the site |
| Commercial viability | $2.75 of model answers for 315 decisions. No customers yet | [Business case](README.md#business-case) |
| Security and guardrail readiness | No agent can pay, approve or change a record. Injected orders changed nothing in 20 of 20 tries; a plain lie still does | [Security](README.md#security-and-prompt-injection), `bench/results/injection.json` |
| Scale | Workers take jobs by lease, the cost follows the damage. Measured up to 600 decisions on one worker, no load test, no sign-in | [Scalability](README.md#scalability), [LIMITS](docs/LIMITS.md) |

### Execution & Demo Clarity, 15%

| Asked for | Answer | Check it |
|---|---|---|
| Working prototype | From the complaint to the payment order, live, for two demo desks | The site, [data and sources](README.md#data-and-sources) |
| User experience | Every room of the house is a part of the system. Guided tour, phone layout, keyboard, flat view without 3D | The site |
| Documentation | This page, README, report, limits | |
| Walkthrough video | One complaint from end to end | [The film](https://youtu.be/6pyEt89Ukc0), [its text](docs/film.md) |
