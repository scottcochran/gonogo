{{/*
_helpers.tpl: names and labels shared by the templates.
*/}}

{{/* The cloud, which names the Kafka resource. Required. */}}
{{- define "kafka.cluster" -}}
{{- $cluster := required "cluster is aws, gcp or azure: set it in values-<cloud>.yaml" .Values.cluster -}}
{{- if not (has $cluster (list "aws" "gcp" "azure")) -}}
{{- fail (printf "cluster is aws, gcp or azure, not %q" $cluster) -}}
{{- end -}}
{{- $cluster -}}
{{- end -}}

{{/* The project's labels, on every resource. */}}
{{- define "kafka.labels" -}}
{{- toYaml .Values.labels -}}
{{- end -}}

{{/* A topic's retention, "7d" or "12h", in milliseconds. */}}
{{- define "kafka.retentionMs" -}}
{{- if hasSuffix "d" . -}}
{{- mul (trimSuffix "d" . | atoi) 86400000 -}}
{{- else if hasSuffix "h" . -}}
{{- mul (trimSuffix "h" . | atoi) 3600000 -}}
{{- else -}}
{{- fail (printf "retention %q is not a whole number of hours or days" .) -}}
{{- end -}}
{{- end -}}
