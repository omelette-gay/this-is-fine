#!/usr/bin/env bash
# Install the chart in a throwaway cluster with a locally built image and its NetworkPolicy, send a heartbeat from a pod
# the policy lets in, check a pod it doesn't is refused, and check the metrics count only the first.
#
# Usage: scripts/chart-smoke-test.sh IMAGE_REPOSITORY IMAGE_TAG
#
# Uses the current kube context, which must be a throwaway cluster (e.g. kind) that can already run the image, with a
# network plugin that enforces NetworkPolicies. Never point it at a real cluster.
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
  --set thisIsFine.webhookToken.value=smoke-test-token \
  --set networkPolicy.enabled=true \
  --set 'networkPolicy.from[0].podSelector.matchLabels.heartbeat-sender=allowed'
# Becoming ready also shows the policy lets the kubelet's probes through
kubectl --namespace "$namespace" rollout status "deployment/$release-this-is-fine" --timeout=2m

# Sends a heartbeat from a pod in the cluster, using the image's Python, and waits for the pod to end in PHASE
send_heartbeat_from() {
  local name=$1 labels=$2 phase=$3
  kubectl --namespace "$namespace" run "$name" --labels="$labels" --restart=Never \
    --image="$repository:$tag" --image-pull-policy=Never --command -- python3 -c "
import urllib.request
request = urllib.request.Request(
    'http://$release-this-is-fine:8080/webhook',
    data=b'{\"version\": \"4\", \"status\": \"firing\", \"alerts\": [{\"status\": \"firing\", \"labels\": {\"alertname\": \"Watchdog\"}}]}',
    headers={'Content-Type': 'application/json', 'Authorization': 'Bearer smoke-test-token'},
)
urllib.request.urlopen(request, timeout=10).close()
"
  kubectl --namespace "$namespace" wait "pod/$name" --for="jsonpath={.status.phase}=$phase" --timeout=1m
  kubectl --namespace "$namespace" logs "$name" || true
}
send_heartbeat_from allowed heartbeat-sender=allowed Succeeded
send_heartbeat_from refused heartbeat-sender=other Failed

kubectl --namespace "$namespace" port-forward "service/$release-this-is-fine" "$port:8080" &
port_forward=$!
trap 'kill $port_forward' EXIT
for _ in $(seq 30); do
  curl --silent --fail "http://127.0.0.1:$port/healthz" >/dev/null && break
  sleep 1
done

# A port-forward reaches the pod through its node, which the NetworkPolicy doesn't apply to
metrics=$(curl --silent --show-error --fail "http://127.0.0.1:$port/metrics")
echo "$metrics"
grep --quiet --fixed-strings 'this_is_fine_heartbeats_total{source="smoke-test"} 1' <<<"$metrics"
echo "The chart works"
