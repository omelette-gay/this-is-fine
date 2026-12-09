#!/usr/bin/env bash
# Check the chart accepts valid values and rejects invalid ones with a useful message. Needs only helm, no cluster.
#
# Usage: scripts/chart-validation-test.sh
set -euo pipefail

chart=charts/this-is-fine
failures=0
base=(--set thisIsFine.sourceName=test)
url_value=(--set thisIsFine.discord.webhookUrl.value=https://discord.example/webhook)
url_secret=(--set thisIsFine.discord.webhookUrl.existingSecret.name=discord
  --set thisIsFine.discord.webhookUrl.existingSecret.key=url)

# renders DESCRIPTION EXPECTED_OUTPUT HELM_ARGS...: rendering succeeds, and the output contains EXPECTED_OUTPUT
renders() {
  local description=$1 expected=$2
  shift 2
  local output
  if ! output=$(helm template test "$chart" "$@" 2>&1); then
    echo "FAIL: $description: didn't render: $output"
    failures=$((failures + 1))
  elif ! grep --quiet --fixed-strings -- "$expected" <<<"$output"; then
    echo "FAIL: $description: the output doesn't contain: $expected"
    failures=$((failures + 1))
  else
    echo "ok: $description"
  fi
}

# fails DESCRIPTION EXPECTED_ERROR HELM_ARGS...: rendering fails with EXPECTED_ERROR in the message
fails() {
  local description=$1 expected=$2
  shift 2
  local output
  if output=$(helm template test "$chart" "$@" 2>&1); then
    echo "FAIL: $description: rendered, but should have failed"
    failures=$((failures + 1))
  elif ! grep --quiet --fixed-strings -- "$expected" <<<"$output"; then
    echo "FAIL: $description: failed, but without: $expected. The error was: $output"
    failures=$((failures + 1))
  else
    echo "ok: $description"
  fi
}

renders "a webhook URL as a value goes in the chart's Secret" "DISCORD_WEBHOOK_URL: \"$(printf %s https://discord.example/webhook | base64)\"" \
  "${base[@]}" "${url_value[@]}"
renders "a webhook URL from an existing Secret is read from it" "name: discord" "${base[@]}" "${url_secret[@]}"
renders "a token as a value goes in the chart's Secret" "WEBHOOK_TOKEN:" \
  "${base[@]}" "${url_secret[@]}" --set thisIsFine.webhookToken.value=fake-token
renders "the Discord username is passed on" "DISCORD_USERNAME" \
  "${base[@]}" "${url_value[@]}" --set thisIsFine.discord.username=Watchdog

fails "the source name is required" "sourceName" "${url_value[@]}"
fails "the webhook URL is required for Discord" "thisIsFine.discord.webhookUrl: set value" "${base[@]}"
fails "not both a value and an existing Secret" "not both" "${base[@]}" "${url_value[@]}" "${url_secret[@]}"
fails "an existing Secret needs a key" "set key as well as name" \
  "${base[@]}" --set thisIsFine.discord.webhookUrl.existingSecret.name=discord
fails "unknown notifiers are rejected" "notifier" "${base[@]}" "${url_value[@]}" --set thisIsFine.notifier=pigeon
fails "misspelt values are rejected" "timout" "${base[@]}" "${url_value[@]}" --set thisIsFine.timout=5m

if [ "$failures" -gt 0 ]; then
  echo "$failures failed"
  exit 1
fi
