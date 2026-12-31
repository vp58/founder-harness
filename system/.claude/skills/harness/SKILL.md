---
name: harness
description: Continue a Founder Harness session in this company folder.
disable-model-invocation: true
---
Use the first word of the user's arguments as the session name (lowercase letters,
digits, hyphens and underscores only). Ask for a missing name or request.
From the company root run .harness/bin/harness chat --session NAME --once
with the remaining request as literal standard input using a single-quoted
here-document with a fresh delimiter absent from the text. Never interpolate
the request into shell code. Return the result. Do not perform the task again
or bypass a failure. A saved conversation is never an approval.
