{{- define "this-is-fine.fullname" -}}
{{- if contains .Chart.Name .Release.Name -}}
{{- .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-%s" .Release.Name .Chart.Name | trunc 63 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}

{{- define "this-is-fine.selectorLabels" -}}
app.kubernetes.io/name: {{ .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{- define "this-is-fine.labels" -}}
{{ include "this-is-fine.selectorLabels" . }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" }}
{{- end -}}

{{/*
Fails if extra pod metadata would replace the chart's own. Checked here rather than in values.schema.json, because Helm 4
reports propertyNames errors against the wrong value. Takes {values: the extra metadata, path: where it is in the
values, own: the chart's own metadata, as YAML}.
*/}}
{{- define "this-is-fine.checkReserved" -}}
{{- $own := fromYaml .own -}}
{{- range $key, $_ := .values -}}
{{- if hasKey $own $key -}}
{{- fail (printf "%s: %s is set by the chart, so can't be replaced" $.path $key) -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{/*
Settings that can be given as a value, which goes in the chart's own Secret, or read from an existing Secret. Each is
{env: the environment variable, path: where it is in the values, setting: its value, required: whether it must be set}.
*/}}
{{- define "this-is-fine.secretSettings" -}}
{{- $settings := list (dict "env" "WEBHOOK_TOKEN" "path" "thisIsFine.webhookToken" "setting" .Values.thisIsFine.webhookToken "required" false) -}}
{{- if eq .Values.thisIsFine.notifier "discord" -}}
{{- $settings = append $settings (dict "env" "DISCORD_WEBHOOK_URL" "path" "thisIsFine.discord.webhookUrl" "setting" .Values.thisIsFine.discord.webhookUrl "required" true) -}}
{{- end -}}
{{- toJson $settings -}}
{{- end -}}

{{/* The settings given as values, which go in the chart's own Secret, by environment variable */}}
{{- define "this-is-fine.secretValues" -}}
{{- $values := dict -}}
{{- range include "this-is-fine.secretSettings" . | fromJsonArray -}}
{{- $existing := .setting.existingSecret | default dict -}}
{{- $value := trim (.setting.value | default "") -}}
{{- if and $value (or $existing.name $existing.key) -}}
{{- fail (printf "%s: set value or existingSecret, not both" .path) -}}
{{- end -}}
{{- if and $existing.key (not $existing.name) -}}
{{- fail (printf "%s.existingSecret: set name as well as key" .path) -}}
{{- end -}}
{{- if $value -}}
{{- $_ := set $values .env $value -}}
{{- else if $existing.name -}}
{{- if not $existing.key -}}
{{- fail (printf "%s.existingSecret: set key as well as name" .path) -}}
{{- end -}}
{{- else if .required -}}
{{- fail (printf "%s: set value, or existingSecret's name and key" .path) -}}
{{- end -}}
{{- end -}}
{{- toJson $values -}}
{{- end -}}
