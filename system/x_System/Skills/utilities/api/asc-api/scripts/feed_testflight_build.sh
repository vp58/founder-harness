#!/bin/bash
# Build the configured iPhone app and upload it to TestFlight.
# Run on the build Mac. No prompts: Apple cloud signing through the
# App Store Connect API key (Keychain bundle app-store-connect-api-key + the .p8 file).
# Steps: copy apps/mobile to apps/feed-prod-build (outside the pnpm workspace, git-excluded),
# point Metro at the repo root, expo prebuild (APP_ENV=production), pod install,
# archive UNSIGNED (no registered devices, so development signing fails),
# then export with method app-store-connect + destination upload (cloud signs and uploads).
set -euo pipefail
REPO=${FEED_REPO:-$HOME/Websites/feed-app}
P8=${ASC_P8:-$HOME/Downloads/AuthKey_YOURKEYID.p8}
KEY_ID=${ASC_KEY_ID:-YOURKEYID}
TEAM=${ASC_TEAM_ID:?set your Apple team id}
BUILD_NUM=${1:?usage: feed_testflight_build.sh <build-number>}
B=$REPO/apps/feed-prod-build
# The copy is replaced on every build. A folder of that name without this script's mark inside is yours, so it stops there.
MADE=.made-by-feed-testflight-build
if [ -L "$B" ] || { [ -e "$B" ] && [ ! -f "$B/$MADE" ]; }; then
  echo "$B exists and has no mark of this script, so nothing was changed. Move or rename it, then run this again." >&2; exit 1
fi
grep -qx 'apps/feed-prod-build/' "$REPO/.git/info/exclude" || echo 'apps/feed-prod-build/' >> "$REPO/.git/info/exclude"
mkdir -p "$B"
: > "$B/$MADE"
rsync -a --delete --exclude "$MADE" --exclude ios --exclude 'dist*' --exclude ota-dist --exclude android "$REPO/apps/mobile/" "$B/"
cat >> "$B/metro.config.js" <<'M'
config.watchFolders = [require("path").resolve(__dirname, "../..")];
config.resolver.nodeModulesPaths = [require("path").resolve(__dirname, "node_modules"), require("path").resolve(__dirname, "../../node_modules")];
module.exports = config;
M
export APP_ENV=production
# The phone app talks to your Feed bridge at an https address the phone can reach.
# Without this the app calls 127.0.0.1 on the phone itself and every tab shows "Something is off"
# (seen on the first build). Written to .env too, so the bundler step inside xcodebuild sees it.
export EXPO_PUBLIC_FEED_BRIDGE_URL=${FEED_BRIDGE_URL:-}
case "$EXPO_PUBLIC_FEED_BRIDGE_URL" in https://?*) ;; *) echo "refusing: set FEED_BRIDGE_URL to an https address the phone can reach" >&2; exit 1;; esac
echo "EXPO_PUBLIC_FEED_BRIDGE_URL=$EXPO_PUBLIC_FEED_BRIDGE_URL" > "$B/.env"
cd "$B" && npx expo prebuild --platform ios --clean --no-install
cd "$B/ios" && pod install
# Expo writes a fixed CFBundleVersion of 1; Apple refuses a repeat build number.
/usr/libexec/PlistBuddy -c "Set :CFBundleVersion $BUILD_NUM" "$B/ios/Feed/Info.plist"
ISS=$(__HARNESS_HOME__/x_System/Scripts/get-secret.sh app-store-connect-api-key | /usr/bin/python3 -c 'import sys,json;print(json.load(sys.stdin)["issuer_id"])')
AUTH=(-allowProvisioningUpdates -authenticationKeyPath "$P8" -authenticationKeyID "$KEY_ID" -authenticationKeyIssuerID "$ISS")
xcodebuild -workspace Feed.xcworkspace -scheme Feed -configuration Release -destination 'generic/platform=iOS' \
  -archivePath build/Feed.xcarchive DEVELOPMENT_TEAM=$TEAM CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO \
  CURRENT_PROJECT_VERSION="$BUILD_NUM" archive
# Persistent sign in: the keychain survives updates only while the bundle id and team stay put.
APPDIR=build/Feed.xcarchive/Products/Applications/Feed.app
[ "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$APPDIR/Info.plist")" = com.example.feed ] \
  || { echo "refusing: bundle id changed, the update would sign the user out" >&2; exit 1; }
[ "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleVersion' "$APPDIR/Info.plist")" = "$BUILD_NUM" ] \
  || { echo "refusing: build number is not $BUILD_NUM" >&2; exit 1; }
# Face ID Send keeps its key behind Face ID; iOS refuses that without the usage text.
/usr/libexec/PlistBuddy -c 'Print :NSFaceIDUsageDescription' "$APPDIR/Info.plist" >/dev/null 2>&1 \
  || { echo "refusing: no Face ID usage text, Send from the app would fail" >&2; exit 1; }
strings "$APPDIR/main.jsbundle" > build/bundle-strings.txt
grep -Fq -- "$EXPO_PUBLIC_FEED_BRIDGE_URL" build/bundle-strings.txt \
  || { echo "refusing: the bundle does not carry the bridge address" >&2; exit 1; }
cat > build/export.plist <<P
<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd"><plist version="1.0"><dict>
<key>method</key><string>app-store-connect</string><key>destination</key><string>upload</string>
<key>teamID</key><string>$TEAM</string><key>signingStyle</key><string>automatic</string>
<key>manageAppVersionAndBuildNumber</key><false/></dict></plist>
P
xcodebuild -exportArchive -archivePath build/Feed.xcarchive -exportOptionsPlist build/export.plist -exportPath build/export "${AUTH[@]}"
echo UPLOAD_DONE
