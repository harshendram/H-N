# What already exists

Amends combines known ideas. This page says which ones, and what we think is new.

## By kind of tool

| Kind of tool | When it works | What it leaves open |
|---|---|---|
| Observability and tracing | During and after one run | Who else was affected, and whether the result would really have been different |
| Evaluation, and replay for testing | Before the next release | The decisions that the old version has already made |
| Guardrails and runtime control | Before the action | Actions that looked right on the day and were wrong |
| Rollback and undo | After the action | The right decision, if it is a different one and not "nothing" |
| Memory repair | After a source was corrected | What people received because of the old memory |
| **Amends** | After a document was found to be wrong | Whether the correction is right. That is for people |

## By work

| Work | What it does | How Amends relates to it |
|---|---|---|
| Retro (OSDI 2010), Warp (SOSP 2011) | Undo an intrusion by re-running only the affected actions | The same idea of selective replay. Their programs give the same output for the same input; language models do not |
| Build systems such as Bazel and Shake | Rebuild only what depends on a change, and stop where an output stays the same | Amends stops the spread in the same way, but must decide statistically whether an output "changed" |
| [MemoRepair](https://arxiv.org/abs/2605.07242) | Repairs what an agent stored after a source is corrected or deleted | It repairs memory. Amends also repairs what people received. Its finding that losing 1% of links lets 17.7% through is why we prove that the graph is complete |
| [Dependency-Guided Rollback Repair](https://arxiv.org/abs/2608.10502) | Follows a faulty memory to the actions it influenced and replays only what matters | The closest method to our spreading step. It works on one agent's task, not on many people's outcomes |
| [Causal Agent Replay](https://arxiv.org/abs/2606.08275) | Changes one step of a run, replays it many times, and measures how the outcomes shift | It already handles randomness, with confidence intervals. It explains one failure; Amends screens hundreds of decisions at once and limits false alarms across all of them |
| [The Replay Gap](https://arxiv.org/abs/2608.08239) | Compares changed runs with control runs of the same model | The same kind of control. We do not claim it as ours |
| [Runtime Control for AI Agents](https://arxiv.org/abs/2610.27480) | Withdraws an approval when the facts behind it change, before the action runs, and compensates some that already ran | It mostly works before the action. Amends starts after, and finds who was affected |
| [Policy-Constrained Causal Repair](https://arxiv.org/abs/2612.00565) | Repairs an agent's recovery plan so that it cannot break a rule | About the next plan, not about past outcomes |
| [RCAgent](https://arxiv.org/abs/2310.16340) | An agent that finds the root cause of cloud failures with tools | Our Investigator works in the same way. New is only what happens with its answer: code accepts it after a trial on a real past decision |
| [Multiagent debate](https://arxiv.org/abs/2305.14325) | Several copies of a model criticise each other's answers | Our Challenger and Proofreader also criticise. A doubt does not count as proof here: it is replayed, or it must quote the text |
| Rubrik Agent Rewind | Undoes what an agent did | Undoing is not enough when the right decision is a different one |
| LangReplay | Replays recorded traces for testing | Tests a new version. Amends corrects old outcomes |

The need itself is described well in ["When is an AI incident really resolved?"](https://www.cio.com/article/4262685/when-is-an-ai-incident-really-resolved.html)
(Krti Tallam, CIO, 18 December 2026): an AI error is not over when the software is fixed, because business decisions
were already built on it.

## Our claim, and no more

We found no system that combines these four things:

1. the past decisions of many people at once,
2. replays that are controlled for the model's own randomness,
3. changes that spread to later, separate decisions (rare in our own data, see [LIMITS](LIMITS.md)),
4. one remedy per person.

We searched papers, products and 283 public repositories of this hackathon in December 2026. A search can miss things.
The hackathon gallery was not public at that time.
