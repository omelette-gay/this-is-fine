# this-is-fine Helm chart

Runs [this-is-fine](https://github.com/omelette-gay/this-is-fine), a webhook receiver for Alertmanager's `Watchdog`
alert that sends a notification when the heartbeat stops. The project's README explains how it works and how to set up
Alertmanager.

## Installing

```sh
helm install this-is-fine oci://ghcr.io/omelette-gay/charts/this-is-fine \
  --namespace monitoring \
  --set thisIsFine.sourceName=production \
  --set thisIsFine.discord.webhookUrl.existingSecret.name=discord-webhook \
  --set thisIsFine.discord.webhookUrl.existingSecret.key=url
```

Install it somewhere that doesn't fail along with the Alertmanager it watches, such as another cluster, or another
node using `nodeSelector` or `affinity`. To watch several Alertmanagers, install one release for each.

The image tags are rebuilt when the base image is updated, so in production, pin the image by digest with
`image.tag`, e.g. `1.2.3@sha256:...`.

If your cluster enforces NetworkPolicies, let in only Alertmanager and Prometheus, so nothing else can send heartbeats.
For example, with kube-prometheus-stack in the `monitoring` namespace:

```yaml
networkPolicy:
  enabled: true
  from:
    - namespaceSelector:
        matchLabels:
          kubernetes.io/metadata.name: monitoring
      podSelector:
        matchLabels:
          app.kubernetes.io/name: alertmanager
    - namespaceSelector:
        matchLabels:
          kubernetes.io/metadata.name: monitoring
      podSelector:
        matchLabels:
          app.kubernetes.io/name: prometheus
```

## Values

### this-is-fine

| Value | Default | Meaning |
|---|---|---|
| `thisIsFine.sourceName` | (required) | The name of the system being watched, used in notifications and metric labels |
| `thisIsFine.timeout` | `5m` | How long without a heartbeat before sending a notification |
| `thisIsFine.repeatInterval` | (don't repeat) | How often to repeat the notification while heartbeats are still missing, such as `6h` |
| `thisIsFine.alertName` | `Watchdog` | The alert that counts as a heartbeat, when it's firing |
| `thisIsFine.webhookToken` | (none) | A token Alertmanager must send as `Authorization: Bearer <token>`. Use a long random one, e.g. from `openssl rand -hex 32`. Without one, anything that can reach the Service can send heartbeats and keep the alarm quiet |
| `thisIsFine.notifier` | `discord` | Where to send notifications |
| `thisIsFine.discord.webhookUrl` | (required for `discord`) | The Discord webhook URL |
| `thisIsFine.discord.username` | `this-is-fine` | The name to post as, instead of the webhook's own name |

Secret settings (`webhookToken` and `discord.webhookUrl`) can be given either way, but not both:

- `value`: the chart puts it in a Secret of its own.
- `existingSecret.name` and `existingSecret.key`: read from a Secret you manage, e.g. with External Secrets.

### Kubernetes

| Value | Default | Meaning |
|---|---|---|
| `image.repository` | `ghcr.io/omelette-gay/this-is-fine` | The image |
| `image.tag` | the chart's `appVersion` | The image tag. Pin by digest in production: `1.2.3@sha256:...` |
| `image.pullPolicy` | `IfNotPresent` | |
| `imagePullSecrets` | `[]` | |
| `service.type`, `service.port` | `ClusterIP`, `8080` | The Service Alertmanager sends heartbeats to |
| `serviceMonitor.enabled` | `false` | Create a Prometheus Operator ServiceMonitor for the metrics |
| `serviceMonitor.interval` | Prometheus's default | How often to scrape |
| `serviceMonitor.labels` | `{}` | Labels your Prometheus selects ServiceMonitors by |
| `networkPolicy.enabled` | `false` | Create a NetworkPolicy that only lets in the pods in `networkPolicy.from`. Needs a network plugin that enforces NetworkPolicies |
| `networkPolicy.from` | `[]` | [NetworkPolicy peers](https://kubernetes.io/docs/concepts/services-networking/network-policies/) that may connect: Alertmanager, to send heartbeats, and Prometheus, to scrape the metrics, as both use the same port. Required when `networkPolicy.enabled` is set. The kubelet's probes get through regardless |
| `resources` | requests of `5m` CPU and `32Mi` memory | |
| `podAnnotations`, `podLabels` | `{}` | |
| `nodeSelector`, `tolerations`, `affinity` | none | Where it runs. Keep it away from what it watches |
| `priorityClassName` | none | |

There's always one replica, as this-is-fine keeps its state in memory, and the values are checked against
`values.schema.json`, so misspelt values are rejected.
