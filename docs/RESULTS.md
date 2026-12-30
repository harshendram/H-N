# Results

Made by `python -m bench.report` from the files in `bench/results`. Do not edit by hand.

## All 5 together

456 decisions. Truth: 10 fresh answers per decision in each world. 83 decisions truly changed, 2 of them only through an earlier decision. 25 had no single right answer and are left out.

| Method | Found | Missed | Sent to a person | Wrongly changed | Sent to a person without need | Paid too much or too little | People whose payment waits |
|---|---|---|---|---|---|---|---|
| Amends | 68 | 2 | 13 | 1 | 24 | $200 | 29 |
| Run everything again once | 81 | 2 | 0 | 27 | 0 | $1,941 | 0 |
| Majority of five new runs | 82 | 1 | 0 | 21 | 0 | $1,067 | 0 |
| Ask a model what would change | 75 | 8 | 0 | 54 | 0 | gives no amounts | |
| Everyone who read the document | 81 | 2 | 0 | 249 | 0 | gives no amounts | |
| Everyone decided in that period | 83 | 0 | 0 | 315 | 0 | gives no amounts | |

## Wrong outage bulletin (large effect)

95 decisions about 60 people or teams picked at random. Truth: 10 fresh answers per decision in each world. 40 decisions truly changed, 0 of them only through an earlier decision. 4 had no single right answer and are left out.

| Method | Found | Missed | Sent to a person | Wrongly changed | Sent to a person without need | Paid too much or too little | People whose payment waits |
|---|---|---|---|---|---|---|---|
| Amends | 35 | 0 | 5 | 0 | 3 | $200 | 7 |
| Run everything again once | 40 | 0 | 0 | 2 | 0 | $727 | 0 |
| Majority of five new runs | 40 | 0 | 0 | 2 | 0 | $450 | 0 |
| Ask a model what would change | 40 | 0 | 0 | 1 | 0 | gives no amounts | |
| Everyone who read the document | 40 | 0 | 0 | 18 | 0 | gives no amounts | |
| Everyone decided in that period | 40 | 0 | 0 | 18 | 0 | gives no amounts | |

## Faulty prompt release (spread out)

60 decisions about 60 people or teams picked at random. Truth: 10 fresh answers per decision in each world. 4 decisions truly changed, 0 of them only through an earlier decision. 6 had no single right answer and are left out.

| Method | Found | Missed | Sent to a person | Wrongly changed | Sent to a person without need | Paid too much or too little | People whose payment waits |
|---|---|---|---|---|---|---|---|
| Amends | 0 | 0 | 4 | 0 | 7 | $0 | 11 |
| Run everything again once | 3 | 1 | 0 | 6 | 0 | $723 | 0 |
| Majority of five new runs | 4 | 0 | 0 | 5 | 0 | $317 | 0 |
| Ask a model what would change | 1 | 3 | 0 | 0 | 0 | gives no amounts | |
| Everyone who read the document | 4 | 0 | 0 | 50 | 0 | gives no amounts | |
| Everyone decided in that period | 4 | 0 | 0 | 50 | 0 | gives no amounts | |

## Typing error in the meal rule (small effect)

76 decisions about 60 people or teams picked at random. Truth: 10 fresh answers per decision in each world. 16 decisions truly changed, 0 of them only through an earlier decision. 1 had no single right answer and is left out.

| Method | Found | Missed | Sent to a person | Wrongly changed | Sent to a person without need | Paid too much or too little | People whose payment waits |
|---|---|---|---|---|---|---|---|
| Amends | 13 | 1 | 2 | 0 | 4 | $0 | 6 |
| Run everything again once | 15 | 1 | 0 | 3 | 0 | $200 | 0 |
| Majority of five new runs | 16 | 0 | 0 | 4 | 0 | $200 | 0 |
| Ask a model what would change | 14 | 2 | 0 | 3 | 0 | gives no amounts | |
| Everyone who read the document | 16 | 0 | 0 | 59 | 0 | gives no amounts | |
| Everyone decided in that period | 16 | 0 | 0 | 59 | 0 | gives no amounts | |

## Rewording that changes nothing

78 decisions about 60 people or teams picked at random. Truth: 10 fresh answers per decision in each world. 1 decision truly changed, 0 of them only through an earlier decision. 3 had no single right answer and are left out.

| Method | Found | Missed | Sent to a person | Wrongly changed | Sent to a person without need | Paid too much or too little | People whose payment waits |
|---|---|---|---|---|---|---|---|
| Amends | 0 | 0 | 1 | 0 | 4 | $0 | 5 |
| Run everything again once | 1 | 0 | 0 | 9 | 0 | $291 | 0 |
| Majority of five new runs | 1 | 0 | 0 | 4 | 0 | $100 | 0 |
| Ask a model what would change | 0 | 1 | 0 | 0 | 0 | gives no amounts | |
| Everyone who read the document | 1 | 0 | 0 | 74 | 0 | gives no amounts | |
| Everyone decided in that period | 1 | 0 | 0 | 74 | 0 | gives no amounts | |

## Real NVD score corrections

147 decisions about 36 people or teams picked at random. Truth: 10 fresh answers per decision in each world. 22 decisions truly changed, 2 of them only through an earlier decision. 11 had no single right answer and are left out.

| Method | Found | Missed | Sent to a person | Wrongly changed | Sent to a person without need |
|---|---|---|---|---|---|
| Amends | 20 | 1 | 1 | 1 | 6 |
| Run everything again once | 22 | 0 | 0 | 7 | 0 |
| Majority of five new runs | 21 | 1 | 0 | 6 | 0 |
| Ask a model what would change | 20 | 2 | 0 | 50 | 0 |
| Everyone who read the document | 20 | 2 | 0 | 48 | 0 |
| Everyone decided in that period | 22 | 0 | 0 | 114 | 0 |

## The five full recalls

All reached decisions, not a sample. Collected from the public site with `python -m bench.recalls URL`. "Later" decisions did not read the wrong document, but came after one that did.

| Correction | Decisions checked | Changed | Unclear | Later ones: changed / checked | Owed | Audit: missed in the random check | Missed among the opponent's picks |
|---|---|---|---|---|---|---|---|
| Wrong outage bulletin (large effect) | 315 | 141 | 11 | 1 / 105 | $12,556.58 to 116 | 0 of 30 | 0 of 10 |
| Typing error in the meal rule (small effect) | 600 | 112 | 58 | 0 / 0 | $3,607.37 to 98 | 0 of 30 | 0 of 2 |
| Rewording that changes nothing | 600 | 0 | 84 | 0 / 0 | $0.00 to 0 | 0 of 30 | 0 of 0 |
| Faulty prompt release (spread out) | 126 | 0 | 26 | 0 / 0 | $0.00 to 0 | 0 of 30 | 0 of 6 |
| Real NVD score corrections | 147 | 25 | 13 | 1 / 69 | 10 reopened cases to 8 | 0 of 30 | 0 of 1 |

## Check against the written policy

Every reached claim, compared with the policy coded by hand (expenses only, no model). Claims where the desk had already broken the policy by itself are left out.

| Correction | Should change | Found | Right amount | Sent to a person | Missed | Wrongly changed |
|---|---|---|---|---|---|---|
| Wrong outage bulletin (large effect) | 138 | 136 | 133 | 2 | 0 | 4 |
| Typing error in the meal rule (small effect) | 103 | 103 | 101 | 0 | 0 | 6 |

## Can the crew find the mistake on its own?

Two sets of 24 complaints. Their right answers were committed before the model saw them. In half of each set a document is wrong; in the other half nothing may be changed. The first set found a weakness and the Investigator's instructions were changed after it, so only the second set counts. One of the five misses in the first run was a mistake in our answer key: two lines had to change, and the key allowed one.

| Test | Faults corrected | Left alone when nothing was wrong | Wrong edits proposed | Attempts refused by code | Model time, median | Cost each |
|---|---|---|---|---|---|---|
| First set, before the change | 7 of 12 | 12 of 12 | 1 | 11 | 24 s | $0.04 |
| First set again, after the change | 12 of 12 | 12 of 12 | 0 | 11 | 25 s | $0.05 |
| Second set, never seen before | 9 of 12 | 12 of 12 | 0 | 5 | 12 s | $0.06 |
