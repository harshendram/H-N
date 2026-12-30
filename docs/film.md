# The film, in words

The full spoken text of the film, for everybody who prefers to read or cannot watch it. The [README](../README.md#the-film) links to the film
itself. Voice: ElevenLabs.

All numbers in it come from [RESULTS.md](RESULTS.md) and from the recorded run `9352da6439fa`, which the
[README](../README.md#one-real-run-line-by-line) shows line by line. The airline, its passengers and the bank are invented. The flights and the
security scores are public data. Adaption Labs is built in and switched off: no result comes from it.

## 1. One refused claim

Samir's flight was cancelled. He sent in receipts for five hundred and sixty-one dollars. Four AI agents handled his claim, and refused it. They did their job. But one sentence that they had read was wrong.

## 2. The question, and the name

So who else was refused because of that sentence? And how do you make it right? This is Amends. Product recall, for AI decisions.

## 3. The Investigator finds the cause

It starts with a complaint, in plain words. Five agents take it from here. The Investigator opens Samir's file, reads the rules, and finds a contradiction. A bulletin called the airline's own IT outage uncontrollable. The policy says the opposite.

## 4. The gate in code

It changes one word, and replays Samir's case. Zero dollars become four hundred and ninety. But its word alone is never enough. Code demands an exact edit, a real quote, and a passed test.

## 5. Two worlds and a test

Now the recall engine finds every decision that this sentence touched, and asks the same agents the same questions, in two worlds. On the left, with the original text. On the right, with the corrected one. Models are random, so one new answer proves nothing. Amends keeps asking, until statistics can tell a real change from luck.

## 6. A worker dies

Same answer: back to the archive. Different answer: onto your desk. And if the worker dies halfway? Another one takes over from the stored answers, and reaches the same result.

## 7. The crew doubts its own result

Then the crew turns against its own result. The Challenger picks decisions that it does not believe, and each one is replayed in full. The Examiner explains the cases that stay unclear. And the Proofreader sends the letter back, because one claim in it went beyond the facts.

## 8. A person approves, and everybody is paid once

A hundred and sixteen people are owed twelve thousand, five hundred and fifty-six dollars. No agent can pay them, because that tool does not exist. A person approves the exact list. And even if we crash the payments at the worst moment, nobody is paid twice.

## 9. How it is built

All of this runs on AWS, today. Postgres is the single source of truth: the ledger, the queue, the stored answers, the rate limits, and the payment orders. GPT-5.4 on Azure does the thinking. Adaption Labs is built in as a second model family, to check the checkers. One key switches it on. And through MCP, other agents can report mistakes too. They still cannot approve.

## 10. Does it find the right people?

Does it find the right people? We measured the truth for four hundred and thirty-one decisions. Simply running everything again changed twenty-seven that were fine. Amends changed one. It missed two, and we publish that too. The flights, and the security scores in our second world, are real public data.

## 11. The end

AI will make millions of decisions about people. Some of them will rest on a fact that was wrong. Amends finds them. And makes them right.
