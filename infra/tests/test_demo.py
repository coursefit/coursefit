"""Exercise the real shell entry point with local substitutes for every external action."""

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
ACCOUNT = "123456789012"
FAKE = r"""#!/bin/bash
set -eu
echo "$AWS_REGION ${0##*/} $*" >> "$FAKE/log"
[[ $AWS_REGION == us-east-1 ]]
case "${0##*/} $1 $2" in
  'docker image inspect') echo "sha256:$HASH" ;;
  'docker run '*) cat >/dev/null ;;
  'aws sts get-caller-identity') echo "$IDENTITY" ;;
  'aws lambda get-function-concurrency')
    stack=app
    if [[ $4 == MigrateName ]]; then stack=migration; fi
    if [[ $DRIFT == yes ]]; then echo 0
    elif [[ $(cat "$FAKE/coursefit-demo-$stack" 2>/dev/null) == demo ]]; then echo None
    elif [[ $4 == McpName ]]; then echo 10
    else echo 1; fi ;;
  'aws lambda get-account-settings') echo "$SLOTS" ;;
  'aws cloudformation describe-stacks')
    name=$4
    if [[ $EMPTY == yes ]]; then echo "does not exist" >&2; exit 1; fi
    if [[ $name == *migration && ! -f "$FAKE/mode" ]]; then echo "does not exist" >&2; exit 1; fi
    if [[ $name == *app && ! -f "$FAKE/app" && $EXISTING != yes ]]; then echo "does not exist" >&2; exit 1; fi
    file=mode
    if [[ $name == *app ]]; then file=app; fi
    mode=$(cat "$FAKE/$file" 2>/dev/null || true)
    policy=$(cat "$FAKE/$name" 2>/dev/null || echo reserved)
    jq -n --arg live "$EXISTING" --arg owner "$OWNER" --arg repo "$REPO" --arg mode "$mode" --arg policy "$policy" '
    {Stacks:[{Tags:[{Key:"Project",Value:$owner}],StackStatus:"CREATE_COMPLETE",
      Parameters:[{ParameterKey:"ConcurrencyMode",ParameterValue:$policy},{ParameterKey:"Mode",ParameterValue:$mode},{ParameterKey:"Image",ParameterValue:($repo+"@sha256:"+("b"*64))}],
      Outputs:((if $live=="yes" or $mode=="live" then [{OutputKey:"Endpoint",OutputValue:"https://example.invalid"}] else [] end)+[{OutputKey:"Repository", OutputValue:$repo}]+
      (["Topic","McpName","CleanupName","AdminName","MigrateName","RosterName","AppSubnetId","InternalSubnetId","HostId","MasterSecretId",
        "AppSecretId","MigratorSecretId","McpGroupId","RosterGroupId","CleanupGroupId","MigrateGroupId","AdminGroupId"]
        |map({OutputKey:.,OutputValue:.})))}]}'
    ;;
  'aws cloudformation deploy')
    if [[ $FAIL_AT == restore && $4 == *app && $* == *ConcurrencyMode=reserved* ]]; then exit 1; fi
    for arg in "$@"; do
      if [[ $arg == ConcurrencyMode=* ]]; then echo "${arg#*=}" > "$FAKE/$4"; fi
    done
    case "$*" in
      *Mode=bootstrap*) echo bootstrap > "$FAKE/mode" ;;
      *Mode=migrate*) echo migrate > "$FAKE/mode" ;;
      *Mode=capacity*) echo capacity > "$FAKE/mode" ;;
      *Mode=staged*) echo staged > "$FAKE/app" ;;
      *Mode=live*) echo live > "$FAKE/app" ;;
    esac ;;
  'aws sns list-subscriptions-by-topic')
    if [[ $PENDING == yes ]]; then echo '{"Subscriptions":[{"Protocol":"email","SubscriptionArn":"PendingConfirmation"}]}'; exit 0; fi
    echo '{"Subscriptions":[{"Protocol":"email","SubscriptionArn":"arn:test"}]}' ;;
  'aws cloudformation describe-stack-resource') jq -n --arg repo "${REPO#*/}" '{StackResourceDetail:{PhysicalResourceId:$repo}}' ;;
  'aws cloudformation delete-stack'|'aws cloudformation wait') ;;
  'aws ecr batch-delete-image') echo '{"failures":[]}' ;;
  'aws ecr list-images')
    if [[ $* == *"--query imageIds"* ]]; then echo '[{"imageDigest":"sha256:test"}]'; exit 0; fi
    echo '{"imageIds":[{"imageTag":"'$HASH'","imageDigest":"sha256:'$HASH'"}]}' ;;
  'aws lambda get-function-configuration')
    if [[ $* == *"--query Role"* ]]; then echo role; else echo '{"Environment":{"Variables":{}}}'; fi ;;
  'aws iam simulate-principal-policy')
    jq -n --arg d "${SIM_DECISION:-implicitDeny}" '{EvaluationResults:[{EvalActionName:"secretsmanager:GetSecretValue",EvalDecision:$d,ResourceSpecificResults:[{EvalResourceName:"MasterSecretId",EvalResourceDecision:$d},{EvalResourceName:"AppSecretId",EvalResourceDecision:"implicitDeny"}]}]}' ;;
  'aws lambda invoke')
    mode=$(cat "$FAKE/mode")
    if [[ $FAIL_AT == "$mode" ]]; then echo '{"StatusCode":200,"FunctionError":"Unhandled"}'; exit 0; fi
    if [[ $4 == RosterName ]]; then echo '{"courses":12}' > "${!#}"
    elif [[ $mode == capacity ]]; then echo "$COUNTS" > "${!#}"
    elif [[ $mode == bootstrap ]]; then echo '{"ok":true}' > "${!#}"
    else echo '{"applied":[]}' > "${!#}"; fi
    echo '{"StatusCode":200}' ;;
  'aws cloudformation list-stack-resources'|docker*|trivy*) ;;
  *) echo "unexpected $*" >&2; exit 2 ;;
esac
"""


@pytest.fixture
def demo(tmp_path):
    for tool in ["aws", "docker", "trivy"]:
        f = tmp_path / tool
        f.write_text(FAKE)
        f.chmod(0o700)
    # Isolated filesystem including the handler-existence guard. No production stub.
    (tmp_path / "apps/mcp-server").mkdir(parents=True)
    (tmp_path / "apps/mcp-server/pyproject.toml").touch()
    (tmp_path / "infra/tests").mkdir(parents=True)
    (tmp_path / "infra/tests/test_image.py").touch()
    script = tmp_path / "infra/demo.sh"
    script.write_bytes((ROOT / "infra/demo.sh").read_bytes())
    env = dict(
        PATH=f"{tmp_path}:/usr/bin:/bin:/opt/homebrew/bin",
        FAKE=str(tmp_path),
        IDENTITY=ACCOUNT,
        EXISTING="no",
        EMPTY="no",
        PENDING="no",
        OWNER="coursefit-demo",
        SLOTS="150",
        DRIFT="no",
        COUNTS='{"maximum":100,"reserved":9,"observed":15}',
        FAIL_AT="",
        HASH="a" * 64,
        REPO=f"{ACCOUNT}.dkr.ecr.us-east-1.amazonaws.com/coursefit-demo-foundation-images-test",
        COURSEFIT_ACCOUNT=ACCOUNT,
        COURSEFIT_READY="yes",
        COURSEFIT_OPENROUTER_SECRET_ARN=f"arn:aws:secretsmanager:us-east-1:{ACCOUNT}:secret:example",
        COURSEFIT_PRIMARY_MODEL="primary",
    )

    def run(*commands, **options):
        proc = subprocess.run(  # noqa: S603 - isolated script and fake CLI
            ["/bin/bash", str(script), *commands],
            env=env | options,
            capture_output=True,
            text=True,
            timeout=20,
        )
        return proc, (tmp_path / "log").read_text()

    return run


@pytest.mark.parametrize("change", [{"IDENTITY": "wrong"}, {"OWNER": "unrelated"}, {"SLOTS": "50"}])
def test_preflight_never_writes(demo, change):
    proc, log = demo("deploy", **change)
    assert proc.returncode != 0
    assert "cloudformation deploy" not in log
    assert "docker " not in log


@pytest.mark.parametrize("failure", ["bootstrap", "migrate"])
def test_migration_failure_restores_privileges_without_cutover(demo, failure):
    proc, log = demo("deploy", FAIL_AT=failure)
    assert proc.returncode != 0
    assert log.index("Mode=bootstrap") < log.index("Mode=migrate")
    assert "Mode=staged" not in log and "Mode=live" not in log


def test_first_deploy_is_private_until_verified(demo):
    proc, log = demo("deploy", SLOTS="114")
    assert proc.returncode == 0, proc.stderr
    assert (
        log.index("Mode=migrate")
        < log.index("simulate-principal-policy")
        < log.index("Mode=staged")
    )
    assert "Mode=live" not in log
    assert "RosterName" in log


@pytest.mark.parametrize("existing,mode", [("no", "staged"), ("yes", "live")])
@pytest.mark.parametrize("fallback", [None, "", "provider/fallback-model"])
def test_deploy_passes_optional_fallback_model(demo, existing, mode, fallback):
    options = {"EXISTING": existing}
    if fallback is not None:
        options["COURSEFIT_FALLBACK_MODEL"] = fallback
    proc, log = demo("deploy", **options)
    assert proc.returncode == 0, proc.stderr
    app_deploy = next(
        line
        for line in log.splitlines()
        if "cloudformation deploy --stack-name coursefit-demo-app" in line
    )
    assert f"Mode={mode}" in app_deploy.split()
    assert f"FallbackModel={fallback or ''}" in app_deploy.split()


@pytest.mark.parametrize(
    "args,owner", [(["teardown"], "coursefit-demo"), (["teardown", "--delete-" + ACCOUNT], "other")]
)
def test_teardown_only_previews_or_refuses_unowned_stack(demo, args, owner):
    proc, log = demo(*args, OWNER=owner)
    assert (proc.returncode == 0) == (owner == "coursefit-demo")
    assert "delete-stack" not in log and "batch-delete" not in log


def test_rollback_uses_previous_digest_from_own_repository(demo):
    proc, log = demo("deploy", EXISTING="yes")
    assert proc.returncode == 0, proc.stderr
    proc, log = demo("rollback", EXISTING="yes")
    assert proc.returncode == 0, proc.stderr
    assert "@sha256:" + "b" * 64 in log.splitlines()[-1]


def test_unconfirmed_activation_refused(demo):
    proc, log = demo("activate")
    assert proc.returncode != 0
    assert "Mode=live" not in log


def test_only_explicit_recovery_can_repeat_failed_bootstrap(demo):
    proc, _ = demo("deploy", FAIL_AT="bootstrap")
    assert proc.returncode != 0
    proc, log = demo("deploy", COURSEFIT_RETRY_BOOTSTRAP="yes")
    assert proc.returncode == 0, proc.stderr
    assert log.count("Mode=bootstrap") == 2
    assert log.count("Mode=migrate") == 2


def test_controls_do_not_expand_foundation(demo):
    proc, log = demo("controls")
    assert proc.returncode != 0
    assert "cloudformation deploy" not in log


def test_unconfirmed_notifications_stop_before_build(demo):
    proc, log = demo("deploy", PENDING="yes")
    assert proc.returncode != 0
    assert "docker " not in log and "cloudformation deploy" not in log


def test_new_controls_stop_before_paid_network_and_db(demo):
    proc, log = demo("controls", EMPTY="yes", COURSEFIT_EMAIL="operator@example.invalid")
    assert proc.returncode == 0, proc.stderr
    assert "Provision=no" in log and "Provision=yes" not in log
    assert "lambda invoke" not in log


def test_confirmed_deletion_order_against_fake_inventory(demo):
    proc, _ = demo("deploy")
    assert proc.returncode == 0
    proc, log = demo("teardown", "--delete-" + ACCOUNT)
    assert proc.returncode == 0, proc.stderr
    actions = [
        line for line in log.splitlines() if "delete-stack" in line or "batch-delete-image" in line
    ]
    assert len(actions) == 4
    assert actions[0].endswith("coursefit-demo-app")
    assert actions[1].endswith("coursefit-demo-migration")
    assert "batch-delete-image" in actions[2]
    assert actions[3].endswith("coursefit-demo-foundation")


DEMO = {"SLOTS": "50", "COURSEFIT_CONCURRENCY": "demo", "COURSEFIT_SEED_VERIFIED": "yes"}


def test_demo_all_five_then_pause_and_restore(demo):
    proc, log = demo("deploy", **DEMO)
    assert proc.returncode == 0, proc.stderr
    assert all(
        "ConcurrencyMode=demo" in line for line in log.splitlines() if "template.yaml" in line
    )
    proc, log = demo("activate", **DEMO)
    assert proc.returncode == 0, proc.stderr
    assert log.index("Mode=capacity") < log.index("Mode=live")
    proc, _ = demo("verify", **DEMO)
    assert proc.returncode == 0 and proc.stdout.count("(None)") == 5
    proc, _ = demo("reserve", SLOTS="150")
    assert proc.returncode != 0
    proc, _ = demo("pause", SLOTS="1000")
    assert proc.returncode == 0, proc.stderr
    proc, _ = demo("reserve", SLOTS="113")
    assert proc.returncode != 0
    proc, _ = demo("reserve", SLOTS="114")
    assert proc.returncode == 0, proc.stderr
    proc, _ = demo("activate", COURSEFIT_SEED_VERIFIED="yes")
    assert proc.returncode == 0, proc.stderr
    proc, _ = demo("verify")
    assert proc.returncode == 0 and "(10)" in proc.stdout and proc.stdout.count("(1)") == 4


@pytest.mark.parametrize(
    "details",
    [
        {"COUNTS": '{"maximum":100,"reserved":9,"observed":37}'},
        {"COUNTS": "{}"},
        {"FAIL_AT": "capacity"},
        {"DRIFT": "yes"},
    ],
)
def test_unproven_capacity_or_drift_cannot_activate(demo, details):
    assert demo("deploy", **DEMO)[0].returncode == 0
    proc, log = demo("activate", **DEMO, **details)
    assert proc.returncode != 0
    assert "Mode=live" not in log
    if "Mode=capacity" in log:
        assert log.rindex("Mode=migrate") > log.index("Mode=capacity")


def test_never_downgrade_existing_reservations(demo):
    assert demo("deploy")[0].returncode == 0
    proc, log = demo("activate", **DEMO)
    assert proc.returncode != 0 and "Mode mismatch" in proc.stderr
    assert "ConcurrencyMode=demo" not in log


@pytest.mark.parametrize("slots", ["0", "13", "114", "1000"])
def test_demo_only_when_needed_with_minimum_workload_capacity(demo, slots):
    proc, log = demo("deploy", SLOTS=slots, COURSEFIT_CONCURRENCY="demo")
    assert proc.returncode != 0 and "cloudformation deploy" not in log


def test_partial_conversion_stays_private_and_counts_actual_slots(demo):
    assert demo("deploy", **DEMO)[0].returncode == 0
    proc, log = demo("reserve", SLOTS="114", FAIL_AT="restore")
    assert proc.returncode != 0 and "Mode=live" not in log
    assert demo("activate", **DEMO)[0].returncode != 0
    assert demo("reserve", SLOTS="112")[0].returncode != 0
    proc, log = demo("reserve", SLOTS="113")
    assert proc.returncode == 0 and "Mode=live" not in log


def test_migration_role_isolation_rejects_allowed_secret(demo):
    proc, log = demo("deploy", SLOTS="114", SIM_DECISION="allowed")
    assert proc.returncode != 0 and "Could not verify migration role isolation" in proc.stderr
    assert "Mode=staged" not in log and "Mode=live" not in log
