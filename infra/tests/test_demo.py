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
  'aws lambda get-account-settings') echo "$SLOTS" ;;
  'aws cloudformation describe-stacks')
    name=$4
    if [[ $EMPTY == yes ]]; then echo "does not exist" >&2; exit 1; fi
    if [[ $name == *migration && ! -f "$FAKE/mode" ]]; then echo "does not exist" >&2; exit 1; fi
    if [[ $name == *app && ! -f "$FAKE/app" && $EXISTING != yes ]]; then echo "does not exist" >&2; exit 1; fi
    jq -n --arg live "$EXISTING" --arg owner "$OWNER" --arg repo "$REPO" --arg mode "$(cat "$FAKE/mode" 2>/dev/null || true)" '
    {Stacks:[{Tags:[{Key:"Project",Value:$owner}],StackStatus:"CREATE_COMPLETE",
      Parameters:[{ParameterKey:"Mode",ParameterValue:$mode},{ParameterKey:"Image",ParameterValue:($repo+"@sha256:"+("b"*64))}],
      Outputs:((if $live=="yes" then [{OutputKey:"Endpoint",OutputValue:"https://example.invalid"}] else [] end)+[{OutputKey:"Repository", OutputValue:$repo}]+
      (["Topic","MigrateName","RosterName","AppSubnetId","InternalSubnetId","HostId","MasterSecretId",
        "AppSecretId","MigratorSecretId","McpGroupId","RosterGroupId","CleanupGroupId","MigrateGroupId","AdminGroupId"]
        |map({OutputKey:.,OutputValue:.})))}]}'
    ;;
  'aws cloudformation deploy')
    case "$*" in
      *Mode=bootstrap*) echo bootstrap > "$FAKE/mode" ;;
      *Mode=migrate*) echo migrate > "$FAKE/mode" ;;
      *Mode=staged*) touch "$FAKE/app" ;;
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
    echo '{"EvaluationResults":[{"EvalDecision":"implicitDeny"},{"EvalDecision":"implicitDeny"}]}' ;;
  'aws lambda invoke')
    mode=$(cat "$FAKE/mode")
    if [[ $FAIL_AT == "$mode" ]]; then echo '{"StatusCode":200,"FunctionError":"Unhandled"}'; exit 0; fi
    if [[ $4 == RosterName ]]; then echo '{"courses":12}' > "${!#}"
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
        FAIL_AT="",
        HASH="a" * 64,
        REPO=f"{ACCOUNT}.dkr.ecr.us-east-1.amazonaws.com/coursefit-demo-foundation-images-test",
        COURSEFIT_ACCOUNT=ACCOUNT,
        COURSEFIT_READY="yes",
        COURSEFIT_OPENROUTER_SECRET_ARN=f"arn:aws:secretsmanager:us-east-1:{ACCOUNT}:secret:example",
        COURSEFIT_PRIMARY_MODEL="primary",
        COURSEFIT_FALLBACK_MODEL="fallback",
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
