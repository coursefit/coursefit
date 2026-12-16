# Shared CourseFit demo infrastructure

U6 owns the temporary us-east-1 deployment. See the [resource design](u6-mcp-server/infrastructure-design/infrastructure-design.md) and [release order](u6-mcp-server/infrastructure-design/deployment-architecture.md).

- U1 owns schema and connection management. Supply COURSEFIT_DB_SECRET_ARN to runtime functions, COURSEFIT_MIGRATOR_SECRET_ARN to migration and COURSEFIT_MASTER_SECRET_ARN only during bootstrap.
- U2 supplies catalog rules at COURSEFIT_RULES_PATH. Scheduled and manual SP27 refresh use the same function.
- U3 through U5 run inside MCP. Only MCP receives the OpenRouter secret.
- U6 owns SAM, CloudFormation, the shared ECR digest, scoped function roles, network, alarms and teardown.
- U7 uses the private admin function and asynchronous roster invocation. Operators receive no database credentials.
- U8 requires no hosted resources. Keep account identifiers, email addresses and secret values outside source control.
