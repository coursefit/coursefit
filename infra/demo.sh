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
action=${1:-}
policy=${COURSEFIT_CONCURRENCY:-reserved}
die() { echo "$*" >&2; exit 1; }

check() {
  for tool in aws sam cfn-lint uv docker jq trivy; do
    command -v "$tool" >/dev/null || die "Missing $tool"
  done
  cfn-lint -r us-east-1 -t infra/*.yaml
  sam validate --lint -t infra/template.yaml
  trivy config --skip-files infra/Dockerfile.dockerignore --skip-dirs infra/.artifacts --severity HIGH,CRITICAL --exit-code 1 infra
  uv run --locked pytest -q infra/tests
}

identity() {
  [[ ${COURSEFIT_ACCOUNT:-} =~ ^[0-9]{12}$ ]] || die "Set COURSEFIT_ACCOUNT explicitly"
  [[ $(aws sts get-caller-identity --query Account --output text) == "$COURSEFIT_ACCOUNT" ]] ||
    die "Unexpected AWS account"
}

build() {
  case "$1" in
    independent) ;;
    release) [[ -f apps/mcp-server/pyproject.toml ]] || die "Missing U6 MCP app" ;;
    *) die "Select independent or release" ;;
  esac
  mkdir -p "$out"
  local tag="coursefit-u6:$1"
  docker buildx build --load --platform linux/amd64 --provenance=false \
    -f infra/Dockerfile --target "$1" -t "$tag" .
  docker run --rm --network none --platform linux/amd64 -i --entrypoint python \
    "$tag" - "$1" < infra/tests/test_image.py
  trivy image --format cyclonedx --output "$out/$1.cdx.json" "$tag"
  trivy image --scanners vuln --severity HIGH,CRITICAL --exit-code 1 "$tag"
}

# Reject collisions and unexpected stack states before any write.
describe() {
  local result
  if ! result=$(aws cloudformation describe-stacks --stack-name "$1" --output json 2>&1); then
    if [[ $result == *"does not exist"* ]]; then echo '{}'; return; fi
    die "Cannot inspect $1"
  fi
  jq -e '.Stacks[0] | select(any(.Tags[]?; .Key=="Project" and .Value=="coursefit-demo"))
    | select(.StackStatus | IN("CREATE_COMPLETE","UPDATE_COMPLETE","UPDATE_ROLLBACK_COMPLETE"))' \
    <<<"$result" || die "Unowned or unstable stack: $1"
}

# Check the real reservations, including when restoring a partly converted deployment.
stack_mode() {
  jq -er '[.Parameters[] | select(.ParameterKey=="ConcurrencyMode").ParameterValue][0] // "reserved"' <<<"$1"
}

check_slots() {
  local state=$1 key name actual expected
  shift
  [[ $state != '{}' ]] || return 0
  local mode
  mode=$(stack_mode "$state")
  if [[ $mode != "$policy" ]]; then
    [[ $action == reserve && $mode == demo ]] || die "Mode mismatch. Pause and reserve before changing policy."
  fi
  for key in "$@"; do
    name=$(output "$state" "${key}Name")
    actual=$(aws lambda get-function-concurrency --function-name "$name" --query ReservedConcurrentExecutions --output text)
    expected=1
    if [[ $key == Mcp ]]; then expected=10; fi
    if [[ $mode == demo ]]; then
      [[ $actual == None ]] || die "Unexpected reservation for $key"
    else
      [[ $actual == "$expected" ]] || die "Wrong reservation for $key"
      required=$((required-expected))
    fi
    echo "$key $name ($actual)"
  done
}

inspect_slots() {
  required=114
  jobs=$(describe "$migration")
  service=$(describe "$app")
  check_slots "$jobs" Migrate
  check_slots "$service" Mcp Roster Admin Cleanup
}

preflight() {
  identity
  base=$(describe "$foundation")
  inspect_slots
  available=$(aws lambda get-account-settings --query AccountLimit.UnreservedConcurrentExecutions --output text)
  [[ $available =~ ^[0-9]+$ ]] || die "Unknown Lambda capacity"
  case "$policy" in
    reserved) (( available >= required )) || die "Quota pending: need $required unreserved executions, found $available" ;;
    demo)
      (( available >= 14 && available < 114 )) || die "Demo mode requires 14–113 slots. Pause and recheck capacity."
      if [[ $action != verify && $service != '{}' ]] && output "$service" Endpoint >/dev/null; then
        die "Pause the live demo first"
      fi
      ;;
    *) die "Invalid COURSEFIT_CONCURRENCY" ;;
  esac
}

output() {
  jq -er --arg key "$2" '.Outputs[] | select(.OutputKey==$key) | .OutputValue' <<<"$1"
}

apply() {
  local stack=$1 file=$2
  shift 2
  aws cloudformation deploy --stack-name "$stack" --template-file "infra/$file.yaml" \
    --capabilities CAPABILITY_IAM --tags Project=coursefit-demo \
    --no-fail-on-empty-changeset --parameter-overrides "$@"
}

controls() {
  identity
  local stack
  stack=$(describe "$foundation")
  [[ $stack == '{}' ]] || die "Foundation exists. Use verify or deploy."
  apply "$foundation" foundation "OperatorEmail=${COURSEFIT_EMAIL:?Set operator email}" Provision=no
  echo "Confirm SNS subscription and budget recipients before deploy."
}

invoke() {
  local response
  response=$(aws lambda invoke --function-name "$1" --cli-binary-format raw-in-base64-out \
    --payload "$2" --cli-read-timeout 660 --output json "$temp/result") || return 1
  jq -e '.StatusCode==200 and (has("FunctionError")|not)' <<<"$response" >/dev/null || return 1
  jq -e "$3" "$temp/result" >/dev/null
}

publish() {
  local repo=$1 digest
  local tag
  tag=$(docker image inspect coursefit-u6:release --format '{{.Id}}')
  tag=${tag#sha256:}
  [[ $tag =~ ^[a-f0-9]{64}$ ]] || die "Invalid image ID"
  # Query before pushing to avoid overwriting immutable tags.
  digest=$(aws ecr list-images --repository-name "${repo#*/}" --output json |
    jq -r --arg tag "$tag" '.imageIds[] | select(.imageTag==$tag) | .imageDigest')
  if [[ -z $digest ]]; then
    aws ecr get-login-password | docker login --username AWS --password-stdin "${repo%%/*}"
    docker tag "sha256:$tag" "$repo:$tag"
    docker push "$repo:$tag"
    digest=$(aws ecr describe-images --repository-name "${repo#*/}" --image-ids "imageTag=$tag" \
      --query 'imageDetails[0].imageDigest' --output text)
  fi
  [[ $digest =~ ^sha256:[a-f0-9]{64}$ ]] || die "Invalid ECR digest"
  image="$repo@$digest"
  docker pull --platform linux/amd64 "$image"
  [[ $(docker image inspect "$image" --format '{{.Id}}') == "sha256:$tag" ]] ||
    die "Published image does not match tested image"
}

parameters() {
  local key value
  # An empty override clears any fallback left by an earlier deployment.
  params=("ConcurrencyMode=$policy" "Image=$image" "OpenRouterSecret=${COURSEFIT_OPENROUTER_SECRET_ARN:?}" \
    "PrimaryModel=${COURSEFIT_PRIMARY_MODEL:?}" "FallbackModel=${COURSEFIT_FALLBACK_MODEL:-}")
  for key in InternalSubnet AppSubnet AppSecret MigratorSecret MasterSecret Host McpGroup RosterGroup CleanupGroup MigrateGroup AdminGroup; do
    value=$(output "$base" "${key}Id")
    params+=("$key=$value")
  done
  value=$(output "$base" Topic)
  params+=("Topic=$value")
}

restore_migration() {
  apply "$migration" template Mode=migrate "${params[@]}" || die "URGENT: remove bootstrap privileges"
}

migrate() {
  local name role master app_secret
  if [[ ${COURSEFIT_RETRY_BOOTSTRAP:-no} == yes && $service != '{}' ]]; then
    die "Refusing bootstrap recovery with an existing app"
  fi
  if [[ $jobs == '{}' || ${COURSEFIT_RETRY_BOOTSTRAP:-no} == yes ]] || [[ $(jq -r '.Parameters[]|select(.ParameterKey=="Mode").ParameterValue' <<<"$jobs") == bootstrap ]]; then
    # Even an interrupted first installation must return to the migrator role.
    trap 'restore_migration; cleanup' EXIT
    apply "$migration" template Mode=bootstrap "${params[@]}"
    jobs=$(describe "$migration")
    name=$(output "$jobs" MigrateName)
    invoke "$name" '{}' '.ok==true' || die "Bootstrap failed"
  fi
  trap cleanup EXIT
  restore_migration
  jobs=$(describe "$migration")
  name=$(output "$jobs" MigrateName)
  aws lambda get-function-configuration --function-name "$name" --output json |
    jq -e '.Environment.Variables | has("COURSEFIT_MASTER_SECRET_ARN") or has("COURSEFIT_DB_SECRET_ARN") | not' >/dev/null ||
    die "Unexpected migration privileges"
  role=$(aws lambda get-function-configuration --function-name "$name" --query Role --output text)
  master=$(output "$base" MasterSecretId)
  app_secret=$(output "$base" AppSecretId)
  aws iam simulate-principal-policy --policy-source-arn "$role" \
    --action-names secretsmanager:GetSecretValue --resource-arns "$master" "$app_secret" --output json |
    jq -e --arg m "$master" --arg a "$app_secret" '
      (.EvaluationResults | length) >= 1 and
      all(.EvaluationResults[]; .EvalDecision | IN("implicitDeny","explicitDeny")) and
      (
        ([.EvaluationResults[].ResourceSpecificResults[]? |
          select(.EvalResourceDecision | IN("implicitDeny","explicitDeny")) |
          .EvalResourceName] | unique | sort) == ([$m, $a] | sort)
        or
        ((.EvaluationResults | length) == 2 and
          all(.EvaluationResults[]; (.ResourceSpecificResults // []) | length == 0))
      )
    ' >/dev/null ||
    die "Could not verify migration role isolation"
  invoke "$name" '{}' '(.applied|type)=="array"' || die "Migration failed. Application unchanged."
}

deploy() {
  preflight
  local topic repo
  topic=$(output "$base" Topic) || die "Run controls first"
  aws sns list-subscriptions-by-topic --topic-arn "$topic" --output json |
    jq -e 'any(.Subscriptions[]; .Protocol=="email" and (.SubscriptionArn|startswith("arn:")))' >/dev/null ||
    die "Confirm email subscription first"
  [[ ${COURSEFIT_READY:-} == yes ]] || die "Confirm credits, release checks and evaluation date first"
  : "${COURSEFIT_OPENROUTER_SECRET_ARN:?}" "${COURSEFIT_PRIMARY_MODEL:?}"
  [[ $COURSEFIT_OPENROUTER_SECRET_ARN == "arn:aws:secretsmanager:us-east-1:$COURSEFIT_ACCOUNT:secret:"?* ]] ||
    die "Expected a Secrets Manager ARN in the deployment account and region"
  build release
  repo=$(output "$base" Repository)
  publish "$repo"
  apply "$foundation" foundation Provision=yes
  base=$(describe "$foundation")
  parameters
  migrate
  if [[ $service == '{}' ]] || ! output "$service" Endpoint >/dev/null; then
    apply "$app" template Mode=staged "${params[@]}"
    service=$(describe "$app")
    local roster
    roster=$(output "$service" RosterName)
    invoke "$roster" '{"term":"SP27"}' 'type=="object" and length>0 and all(.[];type=="number")' ||
      die "Roster seed failed. URL still disabled."
    echo "Confirm the SP27 swap and admin checks. Run activate when ready."
  else
    local prior
    prior=$(jq -er '.Parameters[] | select(.ParameterKey=="Image").ParameterValue' <<<"$service")
    if [[ $image != "$prior" ]]; then printf '%s\n' "$prior" > "$out/previous-image"; fi
    apply "$app" template Mode=live "${params[@]}"
  fi
}

capacity_check() {
  local name current
  name=$(output "$jobs" MigrateName)
  # A failed probe must never reach public activation. Always restore the normal command.
  trap 'apply "$migration" template Mode=migrate ConcurrencyMode=demo; cleanup' EXIT
  apply "$migration" template Mode=capacity ConcurrencyMode=demo
  invoke "$name" '{}' '([.maximum,.reserved,.observed] | all(type=="number" and .>=0)) and .observed>=1' ||
    die "Database capacity unavailable"
  trap cleanup EXIT
  apply "$migration" template Mode=migrate ConcurrencyMode=demo
  jq -c '{maximum,reserved,observed,free:(.maximum-.reserved-.observed)}' "$temp/result"
  jq -e --argjson needed "$((available+5))" '.maximum-.reserved-.observed >= $needed' "$temp/result" >/dev/null ||
    die "Insufficient database headroom"
  current=$available
  preflight
  [[ $current == "$available" ]] || die "Quota changed during capacity check"
}

activate() {
  preflight
  [[ ${COURSEFIT_SEED_VERIFIED:-} == yes ]] || die "Verify the SP27 snapshot and private checks first"
  [[ $(jq -r '.Parameters[]|select(.ParameterKey=="Mode").ParameterValue' <<<"$service") == staged ]] ||
    die "Expected a staged application"
  [[ $(jq -r '.Parameters[]|select(.ParameterKey=="Mode").ParameterValue' <<<"$jobs") == migrate ]] ||
    die "Expected normal migration role"
  if [[ $policy == demo ]]; then
    capacity_check
    [[ $(jq -r '.Parameters[]|select(.ParameterKey=="Mode").ParameterValue' <<<"$jobs") == migrate ]] ||
      die "Migration command was not restored"
  fi
  apply "$app" template Mode=live "ConcurrencyMode=$policy"
}

pause() {
  identity
  service=$(describe "$app")
  [[ $service != '{}' ]] || die "Missing application"
  local active_policy
  active_policy=$(stack_mode "$service")
  apply "$app" template Mode=staged "ConcurrencyMode=$active_policy"
}

reserve() {
  [[ $policy == reserved ]] || die "Unset COURSEFIT_CONCURRENCY to restore reservations"
  preflight
  [[ $(jq -r '.Parameters[]|select(.ParameterKey=="Mode").ParameterValue' <<<"$service") == staged ]] ||
    die "Pause the app before restoring reservations"
  [[ $(jq -r '.Parameters[]|select(.ParameterKey=="Mode").ParameterValue' <<<"$jobs") == migrate ]] ||
    die "Expected normal migration role before conversion"
  apply "$migration" template Mode=migrate ConcurrencyMode=reserved
  apply "$app" template Mode=staged ConcurrencyMode=reserved
  action=verify
  inspect_slots
  echo "Reservations restored. Verify the staged app before activation."
}

rollback() {
  preflight
  local previous repo
  previous=$(cat "$out/previous-image")
  repo=$(output "$base" Repository)
  [[ $previous == "$repo@"* && ${previous#*@} =~ ^sha256:[0-9a-f]{64}$ ]] || die "Unexpected rollback image"
  output "$service" Endpoint >/dev/null || die "Rollback requires an existing live release"
  apply "$app" template Mode=live "Image=$previous"
}

verify() {
  preflight
  [[ $jobs != '{}' && $service != '{}' ]] || die "Missing deployment"
  output "$service" Endpoint
}

teardown() {
  identity
  local stack state repo
  base=$(describe "$foundation")
  repo=$(output "$base" Repository) || die "No demo foundation"
  [[ $repo == "$COURSEFIT_ACCOUNT.dkr.ecr.us-east-1.amazonaws.com/coursefit-demo-foundation-"* ]] ||
    die "Unexpected repository"
  for stack in "$app" "$migration" "$foundation"; do
    state=$(describe "$stack")
    if [[ $state != '{}' ]]; then
      aws cloudformation list-stack-resources --stack-name "$stack" --query 'StackResourceSummaries[].[LogicalResourceId,ResourceType]' --output table
    fi
  done
  [[ ${1:-} == "--delete-$COURSEFIT_ACCOUNT" ]] || { echo "Preview only. No resources removed."; return; }
  for stack in "$app" "$migration" "$foundation"; do
    state=$(describe "$stack")
    if [[ $state == '{}' ]]; then continue; fi
    if [[ $stack == "$foundation" ]]; then
      aws cloudformation describe-stack-resource --stack-name "$stack" --logical-resource-id Images \
        --output json | jq -e --arg repo "${repo#*/}" '.StackResourceDetail.PhysicalResourceId==$repo' >/dev/null
      aws ecr list-images --repository-name "${repo#*/}" --query imageIds --output json |
        jq -c 'range(0; length; 100) as $i | .[$i:$i+100]' |
        while read -r batch; do
          aws ecr batch-delete-image --repository-name "${repo#*/}" --image-ids "$batch" --output json |
            jq -e '.failures|length==0' >/dev/null
        done
    fi
    aws cloudformation delete-stack --stack-name "$stack"
    aws cloudformation wait stack-delete-complete --stack-name "$stack"
  done
}

cleanup() { rm -f "$temp/result"; rmdir "$temp"; }

case ${1:-} in
  check) check ;;
  build) build "${2:-release}" ;;
  controls) controls ;;
  deploy) temp=$(mktemp -d); trap cleanup EXIT; deploy ;;
  activate) temp=$(mktemp -d); trap cleanup EXIT; activate ;;
  pause) pause ;;
  reserve) reserve ;;
  rollback) rollback ;;
  verify) verify ;;
  teardown) teardown "${2:-}" ;;
  *) die "Usage: $0 check|build [independent|release]|controls|deploy|activate|pause|reserve|rollback|verify|teardown" ;;
esac
