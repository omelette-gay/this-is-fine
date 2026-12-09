#!/usr/bin/env bash
# Install the chart in a throwaway cluster with a locally built image, send a heartbeat, and check the metrics count it.
#
# Usage: scripts/chart-smoke-test.sh IMAGE_REPOSITORY IMAGE_TAG
#
# Uses the current kube context, which must be a throwaway cluster (e.g. kind) that can already run the image. Never
# point it at a real cluster.
set -euo pipefail

repository=$1
tag=$2
release=smoke
namespace=this-is-fine-smoke-test
port=18080

on_failure() {
  kubectl --namespace "$namespace" describe pods || true
  kubectl --namespace "$namespace" logs "deployment/$release-this-is-fine" || true
}
trap on_failure ERR

kubectl create namespace "$namespace"
# Exercises reading a setting from an existing Secret. The URL is never reached: no heartbeats go missing during the
# test.
kubectl --namespace "$namespace" create secret generic discord --from-literal=url=https://discord.invalid/webhook

helm install "$release" charts/this-is-fine --namespace "$namespace" \
  --set thisIsFine.sourceName=smoke-test \
  --set image.repository="$repository" \
  --set image.tag="$tag" \
  --set image.pullPolicy=Never \
  --set thisIsFine.discord.webhookUrl.existingSecret.name=discord \
  --set thisIsFine.discord.webhookUrl.existingSecret.key=url \
  --set thisIsFine.webhookToken.value=smoke-test-token
kubectl --namespace "$namespace" rollout status "deployment/$release-this-is-fine" --timeout=2m

kubectl --namespace "$namespace" port-forward "service/$release-this-is-fine" "$port:8080" &
port_forward=$!
trap 'kill $port_forward' EXIT
for _ in $(seq 30); do
  curl --silent --fail "http://127.0.0.1:$port/healthz" >/dev/null && break
  sleep 1
done

curl --silent --show-error --fail --request POST "http://127.0.0.1:$port/webhook" \
  --header 'Content-Type: application/json' --header 'Authorization: Bearer smoke-test-token' \
  --data '{"version": "4", "status": "firing", "alerts": [{"status": "firing", "labels": {"alertname": "Watchdog"}}]}'
metrics=$(curl --silent --show-error --fail "http://127.0.0.1:$port/metrics")
echo "$metrics"
grep --quiet --fixed-strings 'this_is_fine_heartbeats_total{source="smoke-test"} 1' <<<"$metrics"
echo "The chart works"
