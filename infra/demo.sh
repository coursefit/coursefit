#!/usr/bin/env bash
# Run from any directory. Local commands need no AWS credentials.
set -euo pipefail
cd "$(dirname "$0")/.."
export AWS_REGION=us-east-1 AWS_DEFAULT_REGION=us-east-1 AWS_PAGER=""
export SAM_CLI_TELEMETRY=0 AWS_EC2_METADATA_DISABLED=true
foundation=coursefit-demo-foundation
migration=coursefit-demo-migration
app=coursefit-demo-app
out=infra/.artifacts
die() { echo "$*" >&2; exit 1; }

check() {
  for tool in aws sam cfn-lint uv docker jq trivy; do
    command -v "$tool" >/dev/null || die "Missing $tool"
  done
  cfn-lint -r us-east-1 -t infra/*.yaml
  sam validate --lint -t infra/template.yaml
  uv run --locked pytest -q infra/tests
}

identity() {
  [[ ${COURSEFIT_ACCOUNT:-} =~ ^[0-9]{12}$ ]] || die "Set COURSEFIT_ACCOUNT explicitly"
  [[ $(aws sts get-caller-identity --query Account --output text) == "$COURSEFIT_ACCOUNT" ]] ||
    die "Unexpected AWS account"
}

case ${1:-} in
  check) check ;;
  *) die "Usage: $0 check" ;;
esac
