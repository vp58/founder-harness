# Outbound Consistency Check

Use this block in every outbound draft review.

```
Outbound Consistency Check
Contact: [name] <[email]>
Topic: [thread/topic]
Channel: [email|slack|linkedin]
New intent: [schedule_accept|schedule_decline|interest_continue|decline_no_fit|defer_later|info_only|internal_only]
Prior intent in last 14d: [intent + date + link]
Contradiction scan: PASS|FAIL
Override present: YES|NO
```

If `Contradiction scan: FAIL`, show the owner the contradiction with both links before you save the draft. In the core you only save drafts, and the owner sends them. With a pack that can send, a yes to the message is not enough here: ask for a yes to the contradiction too.

[[Work]]
