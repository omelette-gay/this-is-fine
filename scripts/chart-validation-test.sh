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

# renders_without DESCRIPTION UNEXPECTED_OUTPUT HELM_ARGS...: rendering succeeds, without UNEXPECTED_OUTPUT
renders_without() {
  local description=$1 unexpected=$2
  shift 2
  local output
  if ! output=$(helm template test "$chart" "$@" 2>&1); then
    echo "FAIL: $description: didn't render: $output"
    failures=$((failures + 1))
  elif grep --quiet --fixed-strings -- "$unexpected" <<<"$output"; then
    echo "FAIL: $description: the output contains: $unexpected"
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
renders "the alert name is passed on" "DeadMansSwitch" \
  "${base[@]}" "${url_value[@]}" --set thisIsFine.alertName=DeadMansSwitch
renders "durations can combine units" "1h30m" "${base[@]}" "${url_value[@]}" --set thisIsFine.timeout=1h30m
renders "a ServiceMonitor when asked for" "kind: ServiceMonitor" \
  "${base[@]}" "${url_value[@]}" --set serviceMonitor.enabled=true
renders_without "no Secret of its own when every setting comes from an existing Secret" "kind: Secret" \
  "${base[@]}" "${url_secret[@]}"
renders_without "a whitespace-only token counts as unset" "WEBHOOK_TOKEN" \
  "${base[@]}" "${url_value[@]}" --set "thisIsFine.webhookToken.value=  "

fails "the source name is required" "sourceName" "${url_value[@]}"
fails "the webhook URL is required for Discord" "thisIsFine.discord.webhookUrl: set value" "${base[@]}"
fails "not both a value and an existing Secret" "not both" "${base[@]}" "${url_value[@]}" "${url_secret[@]}"
fails "an existing Secret needs a key" "set key as well as name" \
  "${base[@]}" --set thisIsFine.discord.webhookUrl.existingSecret.name=discord
fails "an existing Secret needs a name" "set name as well as key" \
  "${base[@]}" "${url_value[@]}" --set thisIsFine.webhookToken.existingSecret.key=token
fails "a whitespace-only webhook URL counts as unset" "thisIsFine.discord.webhookUrl: set value" \
  "${base[@]}" --set "thisIsFine.discord.webhookUrl.value=  "
fails "the timeout must be a duration" "timeout" "${base[@]}" "${url_value[@]}" --set "thisIsFine.timeout=5 minutes"
fails "the repeat interval must be a duration" "repeatInterval" \
  "${base[@]}" "${url_value[@]}" --set thisIsFine.repeatInterval=often
fails "pod labels can't replace the chart's own" "podLabels: app.kubernetes.io/name is set by the chart" \
  "${base[@]}" "${url_value[@]}" --set 'podLabels.app\.kubernetes\.io/name=other'
fails "pod annotations can't replace the chart's own" "podAnnotations: checksum/secret is set by the chart" \
  "${base[@]}" "${url_value[@]}" --set 'podAnnotations.checksum/secret=other'
renders_without "no NetworkPolicy unless asked for" "kind: NetworkPolicy" "${base[@]}" "${url_value[@]}"
renders "a NetworkPolicy letting in the pods it's given" "heartbeat-sender: allowed" \
  "${base[@]}" "${url_value[@]}" --set networkPolicy.enabled=true \
  --set 'networkPolicy.from[0].podSelector.matchLabels.heartbeat-sender=allowed'
fails "a NetworkPolicy needs pods to let in" "networkPolicy.from" \
  "${base[@]}" "${url_value[@]}" --set networkPolicy.enabled=true
fails "unknown notifiers are rejected" "notifier" "${base[@]}" "${url_value[@]}" --set thisIsFine.notifier=pigeon
fails "misspelt values are rejected" "timout" "${base[@]}" "${url_value[@]}" --set thisIsFine.timout=5m

if [ "$failures" -gt 0 ]; then
  echo "$failures failed"
  exit 1
fi
