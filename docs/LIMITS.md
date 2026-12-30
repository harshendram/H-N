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
- **People still get work.** Amends does not guess when the answers do not settle. After a rewording that changed nothing, it
  called none of 600 decisions changed, but it still sent 84 of them to a person as unclear.
- **The claims are invented, and repeat passengers are over-represented.** We did this so that effects on later claims can be studied. Real
  shares will differ. Flights, delays and causes are real; remarks and flight numbers are invented.
- **The demo airline believes what a passenger writes.** Someone who invents a receipt gets it recorded as a claim. In our
  check of hostile messages, an invented manager's note and a plain lie each added a $900 hotel every time. Code caps
  every payment, but a real desk must also look at the receipt. Amends corrects wrong documents, not false claims.
- **Payments, letters and tickets are simulated.** Nothing leaves the system.
- **Visitors are not signed in.** Everyone can approve payments in their own copy of a recall. A real product needs roles
  and two-person approval.
- **Amends does not decide who is right.** It applies the corrected document. Whether the correction is right is for people.
- **The house is measured on one laptop.** We checked it in Chromium, Firefox and WebKit on Windows. Phone screens were only
  simulated. A device that cannot draw it gets the flat view with the same data.
