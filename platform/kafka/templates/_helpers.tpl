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

{{/*
The other clouds of the mesh, as a dict from alias to its entry: every entry
in mesh.clouds but this cluster's own. Returned as YAML, for fromYaml.
*/}}
{{- define "kafka.peers" -}}
{{- $cluster := include "kafka.cluster" . -}}
{{- $peers := dict -}}
{{- range $alias, $peer := .Values.mesh.clouds -}}
{{- if not (has $alias (list "aws" "gcp" "azure")) -}}
{{- fail (printf "mesh.clouds has %q; the aliases are aws, gcp and azure" $alias) -}}
{{- end -}}
{{- if ne $alias $cluster -}}
{{- if eq $.Values.mesh.listener.type "loadbalancer" -}}
{{- $_ := required (printf "mesh.clouds.%s.egressIP: render-values.sh writes it" $alias) $peer.egressIP -}}
{{- end -}}
{{- $_ := set $peers $alias $peer -}}
{{- end -}}
{{- end -}}
{{- toYaml $peers -}}
{{- end -}}

{{/*
Where a secret is in this cloud's store, as scripts/set-secret.sh writes it
(ADR 0012): an ExternalSecret's remoteRef. Takes a list: the naming (aws,
gcp, azure or kubernetes), the scope and the NAME.
*/}}
{{- define "kafka.storeRef" -}}
{{- $naming := index . 0 -}}
{{- $scope := index . 1 -}}
{{- $name := index . 2 -}}
{{- if eq $naming "aws" -}}
key: /gonogo/{{ $scope }}/{{ $name }}
{{- else if eq $naming "gcp" -}}
key: gonogo-{{ $scope }}-{{ $name }}
{{- else if eq $naming "azure" -}}
key: {{ printf "%s-%s" $scope $name | lower | replace "_" "-" }}
{{- else if eq $naming "kubernetes" -}}
key: {{ $scope }}
property: {{ $name }}
{{- else -}}
{{- fail (printf "mesh.storeNaming is aws, gcp, azure or kubernetes, not %q" $naming) -}}
{{- end -}}
{{- end -}}
