# Shared CourseFit demo infrastructure

U6 owns the temporary us-east-1 deployment. See the [resource design](u6-mcp-server/infrastructure-design/infrastructure-design.md) and [release order](u6-mcp-server/infrastructure-design/deployment-architecture.md).

- U1 owns schema and connection management. Supply COURSEFIT_DB_SECRET_ARN to runtime functions, COURSEFIT_MIGRATOR_SECRET_ARN to migration and COURSEFIT_MASTER_SECRET_ARN only during bootstrap.
- U2 supplies catalog rules at COURSEFIT_RULES_PATH. Scheduled and manual SP27 refresh use the same function.
- U3 through U5 run inside MCP. Only MCP receives the OpenRouter secret.
- U6 owns SAM, CloudFormation, the shared ECR digest, scoped function roles, network, alarms and teardown.
- U7 uses the private admin function and asynchronous roster invocation. Operators receive no database credentials.
- U8 requires no hosted resources. Keep account identifiers, email addresses and secret values outside source control.

## Upstream impact — temporary AWS demo only

See [decision A](plans/u6-demo-concurrency-proposal.md). U1-NFR-L2 and the database handoff section 1, NFR-C5-J1, U7-NFR-A3 and U7-NFR-R4 need a temporary qualifier on reservation guarantees. Retain one U1 connection per environment, C5 locking and all IAM restrictions. Coordinate changes with the respective owners. Shared requirements and stories need no edits.
