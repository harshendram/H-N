# Limits

- **It needs its own record.** Amends can only recall decisions whose inputs were recorded through its ledger. Old logs
  are not enough, unless they contain every input.
- **It needs the original model.** If the model version is gone, the verdict is "cannot replay" and a person decides.
- **The false alarm limit is about the whole list.** At most about 5% of the decisions called "changed" should be there by
  chance. It does not say which ones.
- **The first look can miss small effects.** A decision stops being checked when its first two new answers match the old
  outcome. If a correction changes the outcome only some of the time, that can hide it. The random audit measures how
  often this happens.
- **Corrected notes are written once.** When an agent's free-text note has to be rewritten, one new version is used. Another
  version could lead a later decision elsewhere.
- **The descriptions in the patch desk are today's.** The scores, vectors and dates are historic. The public record does
  not make old descriptions easy to restore.
- **Changes that spread were rare in our airline data.** We expected wrong decisions to harm later claims by the same
  people. In the outage recall, 1 of 105 later claims changed, 8 were unclear, and nobody was confirmed worse off. The
  reason is the airline's own policy: the goodwill credit, the only link between claims, does not depend on the cause of a
  delay. We did not change the policy to get a better number. Companies whose decisions depend more on each other may differ.
  Even the one changed claim is weak evidence: replays of the *original* text also gave the first claim a credit in 4 of 5
  answers, so the credit that was not given at the time looks like chance and not like an effect of the bulletin.
- **The Investigator misses faults that it cannot try out.** Its edit has to be tested on a past case with a clear result. In our
  second set of complaints it declined 3 of 12 real faults for this reason. A person can still correct the document directly.
- **The Investigator takes the reporter's word for a rule.** After the first set of complaints we told it to accept a plain statement such
  as "the limit is 25 dollars now" as a reason. So a reporter who states a false rule can start a false recall. It moves no money: a person
  sees the quote and approves or does not. A real product should only accept complaints from people who are signed in.
- **The reliability test is small.** 24 complaints that the agent was not tuned for, written by us, each tried once. The
  true rate can differ a lot.
- **A new correction is first tried on up to 15 people.** Every new answer costs money, so a visitor's own correction is not run over
  everybody. The five ready-made corrections cover everybody.
- **The Challenger and the Proofreader are the same kind of model as the agents they check.** They can share blind spots. Adaption Labs can be
  connected to change that. How much it helps is not measured yet.
- **We do not know yet whether training data from recalls helps.** The export works. No model has been trained with it.
- **We have not compared the crew with a single agent.** The split has reasons (see the [README](../README.md#why-several-agents-and-not-one)), but no
  measurement behind it. What we did measure is that asking one model "what would change" wrongly changes 54 of 431 decisions.
- **People still get work.** Amends does not guess when the answers do not settle. After a rewording that changed nothing, it
  called none of 600 decisions changed, but it still sent 84 of them to a person as unclear.
- **Repeat passengers are over-represented in the demo claims.** We did this so that effects on later claims can be studied. Real
  shares will differ. Flights, delays and causes are public data; remarks and flight numbers were written for the demo.
- **The demo airline believes what a passenger writes.** Someone who invents a receipt gets it recorded as a claim. In our
  check of hostile messages, an invented manager's note and a plain lie each added a $900 hotel every time. Code caps
  every payment, but a real desk must also look at the receipt. Amends corrects wrong documents, not false claims.
- **Payments, letters and tickets stay inside the demo system.** Adapters for real payment and ticket systems are a next step.
- **Visitors are not signed in.** Everyone can approve payments in their own copy of a recall. A real product needs roles
  and two-person approval.
- **Amends does not decide who is right.** It applies the corrected document. Whether the correction is right is for people.
- **Load is not tested.** We ran up to 600 decisions in one recall, on one API container and one worker container.
- **The house is measured on one laptop.** We checked it in Chromium, Firefox and WebKit on Windows. Phone screens were only
  simulated. A device that cannot draw it gets the flat view with the same data.
