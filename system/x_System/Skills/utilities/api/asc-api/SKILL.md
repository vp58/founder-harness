---
name: asc-api
description: Read App Store Connect (Apple) for the configured iPhone app: apps, App Store review state, builds, TestFlight beta review. Read-only, Keychain key bundle, no prompts.
---

# App Store Connect API (read-only)

Use when asked whether Apple approved an app or build, what TestFlight shows, or the state of an App Store review.

- Key: Keychain slot `app-store-connect-api-key` (JSON bundle: issuer_id, key_id, private_key), Apple team under the owner's account. Read only through `get-secret.sh`.
- Setup, once, by the owner: put issuer_id, key_id and private_key (the text of the .p8 file, with \n for each new line) on one line as JSON and save it in Terminal with `python3 x_System/Scripts/keychain_login_write.py --prompt app-store-connect-api-key`. It asks for the value and shows nothing.
- Check: `python3 x_System/Skills/utilities/api/asc-api/scripts/asc.py whoami`
- Status: `python3 x_System/Skills/utilities/api/asc-api/scripts/asc.py status` (apps, App Store version states, last 5 builds with processing, internal and external TestFlight state, beta review state).
- Raw read: `asc.py get /v1/<endpoint>`.
- Never submit or change anything through asc.py. Uploads go through the app-specific build path below.
- TestFlight build and upload: `x_System/Skills/utilities/api/asc-api/scripts/<app-testflight-build-script> <build-number>` (next number above the last build). It archives unsigned and lets Apple cloud signing sign at export when development signing is unavailable. Then `asc.py status` shows the build once Apple finishes processing (a few minutes).
- TestFlight tester group: configure an internal group for authorized testers. With automatic distribution enabled, eligible builds become available after processing is VALID. Group and tester creation use POST /v1/betaGroups and /v1/betaTesters with authorized credentials. Apple emails the tester an invite.
- Stay signed in across updates: every build must keep the same bundle ID and the same Apple team, so iOS keeps the app's keychain device key and existing users can retain their authentication state across updates. `<app-testflight-build-script>` refuses a wrong bundle. See the app repository's update compatibility instructions.
- Confirm the issuer ID in the Keychain bundle matches the one in the Apple developer account.

## New iPhone: installing the app

- For TestFlight-only distribution, use the configured distribution signing method. No device registration, UDID or provisioning profile is involved, so a new phone never needs registering.
- Check from our side first: `asc.py get "/v1/builds?filter[app]=<APP_ID>&sort=-uploadedDate&limit=1&fields[builds]=version,minOsVersion,expired,processingState"` (latest build VALID, not expired, supported minOsVersion) and `asc.py get "/v1/betaTesters?filter[apps]=<APP_ID>"` (tester present). Apple does not expose per-device install failures, so a phone-side error needs the error text or a screenshot.
- Most common phone-side cause: the TestFlight app on the new phone is signed in under a different Apple ID than the invited tester (TestFlight uses the Media and Purchases account). Fix: Settings, tap the name, Media and Purchases, sign in as the invited Apple ID, then reopen the invite email and tap View in TestFlight.
- After install on a new phone: establish any required authorized network connection, then follow the app's device-pairing flow (the old phone's keychain device key does not move to a new phone), then allow notifications when asked.
