#!/usr/bin/env bash
#
# get-chart-tools.sh: put the pinned Helm and kubeconform in .tools/bin, and
# the pinned upstream charts in .tools/charts. With --kind, kind too, which
# runs the local cluster the charts are tried on first (scripts/local-cluster.sh).
#
# The charts are checked by the Helm that applies them, against the schemas of
# the Kubernetes version the clusters run and of the operators' own resources
# (ADR 0013). Homebrew cannot pin a version, so this script downloads the
# release files named in platform/versions.yaml and refuses any whose SHA-256
# differs from the one recorded there. check.sh calls it, and so will the
# deploy script, so the Helm that checks a chart is the one that installs it.
#
# The archives are kept in .tools/downloads and checked on every run; a binary
# is taken out of its archive again whenever the archive is fetched, so moving
# a pin replaces it on the next run.
#
# Usage:
#   scripts/get-chart-tools.sh [--kind]
#
# Requires: curl, tar, and sha256sum or shasum. Written for bash 3.2.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSIONS="$ROOT/platform/versions.yaml"
BIN="$ROOT/.tools/bin"
CHARTS="$ROOT/.tools/charts"
DOWNLOADS="$ROOT/.tools/downloads"

# The value of one "key: value" line in versions.yaml.
pin() {
  awk -v key="$1:" '$1 == key { print $2; exit }' "$VERSIONS"
}

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{ print $1 }'
  else
    shasum -a 256 "$1" | awk '{ print $1 }'
  fi
}

case "$(uname -s)/$(uname -m)" in
  Darwin/arm64) platform=darwin-arm64 ;;
  Darwin/x86_64) platform=darwin-amd64 ;;
  Linux/x86_64) platform=linux-amd64 ;;
  Linux/aarch64 | Linux/arm64) platform=linux-arm64 ;;
  *)
    echo "no pinned Helm and kubeconform build for $(uname -s)/$(uname -m)" >&2
    exit 1
    ;;
esac

tmp=""
cleanup() {
  if [ -n "$tmp" ]; then
    rm -rf "$tmp"
  fi
}
trap cleanup EXIT

# fetch <file> <url>: leave <file> in .tools/downloads with the pinned
# SHA-256, downloading it when it is missing or differs. Prints "new" when it
# was downloaded.
fetch() {
  local file="$1" url="$2" want got
  want="$(pin "$file")"
  if [ -z "$want" ]; then
    echo "platform/versions.yaml has no checksum for $file" >&2
    exit 1
  fi
  if [ -f "$DOWNLOADS/$file" ] && [ "$(sha256 "$DOWNLOADS/$file")" = "$want" ]; then
    return 0
  fi
  mkdir -p "$DOWNLOADS"
  tmp="$(mktemp "$DOWNLOADS/.$file.XXXXXX")"
  curl -fsSL --retry 3 -o "$tmp" "$url"
  got="$(sha256 "$tmp")"
  if [ "$got" != "$want" ]; then
    # fetch runs in a command substitution, where the EXIT trap does not.
    rm -f "$tmp"
    echo "$file: SHA-256 is $got, platform/versions.yaml says $want" >&2
    exit 1
  fi
  mv "$tmp" "$DOWNLOADS/$file"
  tmp=""
  echo new
}

# binary <name> <archive> <url> <path in the archive>
binary() {
  local name="$1" archive="$2" url="$3" inside="$4" fresh
  fresh="$(fetch "$archive" "$url")"
  if [ -n "$fresh" ] || [ ! -x "$BIN/$name" ]; then
    mkdir -p "$BIN"
    tmp="$(mktemp -d "$BIN/.$name.XXXXXX")"
    tar -xzf "$DOWNLOADS/$archive" -C "$tmp" "$inside"
    chmod +x "$tmp/$inside"
    mv "$tmp/$inside" "$BIN/$name"
    rm -rf "$tmp"
    tmp=""
    echo "installed $name from $archive"
  fi
}

# plain <name> <file> <url>: a release that is the binary itself.
plain() {
  local name="$1" file="$2" url="$3" fresh
  fresh="$(fetch "$file" "$url")"
  if [ -n "$fresh" ] || [ ! -x "$BIN/$name" ]; then
    mkdir -p "$BIN"
    cp "$DOWNLOADS/$file" "$BIN/$name"
    chmod +x "$BIN/$name"
    echo "installed $name from $file"
  fi
}

# chart <archive> <url>: the archive itself is what Helm installs.
chart() {
  local archive="$1" url="$2" fresh
  fresh="$(fetch "$archive" "$url")"
  if [ -n "$fresh" ] || [ ! -f "$CHARTS/$archive" ]; then
    mkdir -p "$CHARTS"
    cp "$DOWNLOADS/$archive" "$CHARTS/$archive"
    echo "fetched $archive"
  fi
}

helm_version="$(pin helm)"
kubeconform_version="$(pin kubeconform)"
strimzi_version="$(pin strimzi)"
if [ -z "$helm_version" ] || [ -z "$kubeconform_version" ] || [ -z "$strimzi_version" ]; then
  echo "platform/versions.yaml must pin helm and kubeconform under tools, and strimzi under charts" >&2
  exit 1
fi

binary helm "helm-v$helm_version-$platform.tar.gz" \
  "https://get.helm.sh/helm-v$helm_version-$platform.tar.gz" "$platform/helm"
binary kubeconform "kubeconform-$platform.tar.gz" \
  "https://github.com/yannh/kubeconform/releases/download/v$kubeconform_version/kubeconform-$platform.tar.gz" kubeconform
chart "strimzi-kafka-operator-helm-3-chart-$strimzi_version.tgz" \
  "https://github.com/strimzi/strimzi-kafka-operator/releases/download/$strimzi_version/strimzi-kafka-operator-helm-3-chart-$strimzi_version.tgz"
eso_version="$(pin external-secrets)"
chart "external-secrets-$eso_version.tgz" \
  "https://github.com/external-secrets/external-secrets/releases/download/helm-chart-$eso_version/external-secrets-$eso_version.tgz"
lbc_version="$(pin aws-load-balancer-controller)"
chart "aws-load-balancer-controller-$lbc_version.tgz" \
  "https://aws.github.io/eks-charts/aws-load-balancer-controller-$lbc_version.tgz"

if [ "${1:-}" = "--kind" ]; then
  kind_version="$(pin kind)"
  plain kind "kind-$platform" \
    "https://github.com/kubernetes-sigs/kind/releases/download/v$kind_version/kind-$platform"
elif [ -n "${1:-}" ]; then
  echo "usage: scripts/get-chart-tools.sh [--kind]" >&2
  exit 1
fi
