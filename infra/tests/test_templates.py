"""Check deployment invariants with inert CloudFormation intrinsic functions."""

from pathlib import Path

import yaml


class Template(yaml.SafeLoader):
    pass


def intrinsic(loader, tag, node):
    if isinstance(node, yaml.SequenceNode):
        return {tag: loader.construct_sequence(node)}
    return {tag: loader.construct_scalar(node)}


Template.add_multi_constructor("!", intrinsic)


def load_template(name):
    path = Path(__file__).parents[1] / f"{name}.yaml"
    return yaml.load(path.read_text(), Loader=Template)  # noqa: S506


base = load_template("foundation")["Resources"]
template = load_template("template")
app = template["Resources"]


def test_budget_precedes_hourly_resources():
    props = base["Budget"]["Properties"]
    budget = props["Budget"]
    assert budget["BudgetLimit"] == {"Amount": 25, "Unit": "USD"}
    assert budget["TimeUnit"] == "MONTHLY"
    assert "CostFilters" not in budget
    assert not budget["CostTypes"]["IncludeCredit"]
    assert not budget["CostTypes"]["IncludeRefund"]
    assert [n["Notification"]["Threshold"] for n in props["NotificationsWithSubscribers"]] == [
        50,
        80,
        100,
    ]
    for name in ("Database", "Nat", "SecretEndpoint", "Address"):
        assert base[name]["Condition"] == "Live"
    assert base["Alerts"]["Properties"]["KmsMasterKeyId"] == {"Ref": "AlertKey"}


def test_network_and_database():
    assert sum(r["Type"] == "AWS::EC2::NatGateway" for r in base.values()) == 1
    assert base["SecretEndpoint"]["Properties"]["PrivateDnsEnabled"]
    assert {
        r["Properties"]["RouteTableId"]["Ref"]
        for r in base.values()
        if r["Type"] == "AWS::EC2::Route"
    } == {"PublicRoutes", "AppRoutes"}
    db = base["Database"]["Properties"]
    assert db["StorageEncrypted"] and not db["PubliclyAccessible"] and not db["MultiAZ"]
    assert db["EngineVersion"] == "17" and db["BackupRetentionPeriod"] == 7
    assert db["ManageMasterUserPassword"] and "MasterUserPassword" not in db
    assert base["DbParameters"]["Properties"]["Parameters"]["rds.force_ssl"] == "1"
    groups = {"McpGroup", "RosterGroup", "AdminGroup", "MigrateGroup", "CleanupGroup"}
    rules = base["DbGroup"]["Properties"]["SecurityGroupIngress"]
    assert {r["SourceSecurityGroupId"]["GetAtt"].split(".")[0] for r in rules} == groups
    assert all(r["FromPort"] == r["ToPort"] == 5432 for r in rules)
    for name in groups:
        public = [
            r
            for r in base[name]["Properties"]["SecurityGroupEgress"]
            if r.get("CidrIp") == "0.0.0.0/0"
        ]
        assert len(public) == int(name in {"McpGroup", "RosterGroup"})
        assert all(r["IpProtocol"] == "tcp" and r["FromPort"] == r["ToPort"] == 443 for r in public)


def test_shared_image_private_roles_and_reservations():
    functions = {
        n: r["Properties"] for n, r in app.items() if r["Type"] == "AWS::Serverless::Function"
    }
    assert {
        n: (p["ReservedConcurrentExecutions"]["If"][1], p["Timeout"]) for n, p in functions.items()
    } == {
        "Mcp": (10, 75),
        "Roster": (1, 600),
        "Cleanup": (1, 60),
        "Migrate": (1, 300),
        "Admin": (1, 60),
    }
    for name, props in functions.items():
        condition, _, omitted = props["ReservedConcurrentExecutions"]["If"]
        assert condition == "Reserve" and omitted == {"Ref": "AWS::NoValue"}
        assert props["ImageUri"] == {"Ref": "Image"}
        assert app[name + "Logs"]["Properties"]["RetentionInDays"] == 90
        assert ("MasterSecret" in str(props)) == (name == "Migrate")
        assert ("OpenRouterSecret" in str(props)) == (name == "Mcp")
        assert props["VpcConfig"]["SecurityGroupIds"] == [{"Ref": name + "Group"}]
    assert app["PublicUrl"]["Condition"] == "Live"
    assert app["PublicUrl"]["Properties"]["TargetFunctionArn"] == {"GetAtt": "Mcp.Arn"}
    assert app["UrlInvokeOnly"]["Properties"]["InvokedViaFunctionUrl"]
    assert app["Migrate"]["Properties"]["ImageConfig"]["Command"]["If"][0] == "Bootstrap"
    assert "aws:MultiFactorAuthPresent" in str(app["Operator"])


def test_optional_mcp_fallback_model():
    parameters = template["Parameters"]
    assert parameters["FallbackModel"]["Default"] == ""
    assert "Default" not in parameters["PrimaryModel"]
    assert template["Conditions"]["HasFallbackModel"] == {
        "Not": [{"Equals": [{"Ref": "FallbackModel"}, ""]}]
    }
    env = app["Mcp"]["Properties"]["Environment"]["Variables"]
    assert env["COURSEFIT_FALLBACK_MODEL"] == {
        "If": ["HasFallbackModel", {"Ref": "FallbackModel"}, {"Ref": "AWS::NoValue"}]
    }
    assert env["COURSEFIT_PRIMARY_MODEL"] == {"Ref": "PrimaryModel"}
    assert env["COURSEFIT_OPENROUTER_SECRET_ARN"] == {"Ref": "OpenRouterSecret"}
    assert env["COURSEFIT_RULES_PATH"] == "/var/task/rules/2026-27.yaml"


def test_release_commands_and_bootstrap_only_credentials():
    commands = {
        "Mcp": "coursefit_server.lambda_handler.handler",
        "Roster": "coursefit_server.jobs.roster_refresh_handler",
        "Cleanup": "coursefit_server.jobs.plan_cleanup_handler",
        "Admin": "coursefit_admin.lambda_handler.handler",
    }
    for resource, handler in commands.items():
        assert app[resource]["Properties"]["ImageConfig"]["Command"] == [handler]
    migrate = app["Migrate"]["Properties"]
    assert migrate["ImageConfig"]["Command"]["If"] == [
        "Bootstrap",
        ["coursefit_bootstrap.handler"],
        {
            "If": [
                "Capacity",
                ["coursefit_bootstrap.capacity"],
                ["coursefit_server.jobs.migrate_handler"],
            ]
        },
    ]
    env = migrate["Environment"]["Variables"]
    assert env["COURSEFIT_MIGRATOR_SECRET_ARN"] == {"Ref": "MigratorSecret"}
    for key, parameter in (
        ("COURSEFIT_DB_SECRET_ARN", "AppSecret"),
        ("COURSEFIT_MASTER_SECRET_ARN", "MasterSecret"),
        ("COURSEFIT_DB_HOST", "Host"),
    ):
        assert env[key] == {"If": ["Bootstrap", {"Ref": parameter}, {"Ref": "AWS::NoValue"}]}


def test_scheduled_job_retry_policy_and_alarm_dimensions():
    assert app["Roster"]["Properties"]["EventInvokeConfig"]["MaximumEventAgeInSeconds"] == 900
    for name, hour in [("Roster", 6), ("Cleanup", 7)]:
        props = app[name]["Properties"]
        assert props["EventInvokeConfig"]["MaximumRetryAttempts"] == 0
        event = props["Events"]["Daily"]["Properties"]
        assert event["RetryPolicy"]["MaximumRetryAttempts"] == 0
        assert event["ScheduleExpression"] == f"cron(0 {hour} * * ? *)"
        assert event["State"]["If"] == ["Live", "ENABLED", "DISABLED"]
        assert app[name + "MissingAlarm"]["Properties"]["TreatMissingData"] == "breaching"
    assert app["AuthAlarm"]["Properties"]["Threshold"] == 20
    assert "authz_denied" in app["DeniedAlarm"]["Properties"]["Metrics"][0]["Expression"]
    assert app["NoSwapAlarm"]["Properties"]["EvaluationPeriods"] == 2
    assert app["StaleAlarm"]["Properties"]["Threshold"] == 36


def test_reserved_default_independent_of_release_phase():
    choice = template["Parameters"]["ConcurrencyMode"]
    assert choice["Default"] == "reserved" and choice["AllowedValues"] == ["reserved", "demo"]
    assert template["Conditions"]["Reserve"] == {"Equals": [{"Ref": "ConcurrencyMode"}, "reserved"]}
    assert template["Conditions"]["Capacity"] == {"Equals": [{"Ref": "Mode"}, "capacity"]}
    assert {"Condition": "Capacity"} in template["Conditions"]["Migration"]["Or"]
    assert app["Migrate"]["Properties"]["ImageConfig"]["Command"]["If"][2]["If"] == [
        "Capacity",
        ["coursefit_bootstrap.capacity"],
        ["coursefit_server.jobs.migrate_handler"],
    ]
