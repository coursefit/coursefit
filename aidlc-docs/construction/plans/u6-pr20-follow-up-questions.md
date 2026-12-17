# U6 PR #20 upstream documentation approval

These proposals can be applied during integration after PR #21 is approved. Give a letter and reason on each `[Answer]:` line.

## Question 1

How should [FR-8.1 and FR-8.2](../../inception/requirements/requirements.md#18-model-access) and [US-7.5](../../inception/user-stories/stories.md#us-75-configure-primary-and-fallback-models) describe the U6 model settings?

A) Update FR-8.1 to name `COURSEFIT_PRIMARY_MODEL` for U6. Update FR-8.2 and US-7.5 to make the fallback conditional on a configured `COURSEFIT_FALLBACK_MODEL` after the primary retry fails. Add a US-7.5 case where no fallback is configured and the exhausted primary call returns a generic model-unavailable error. Preserve the existing saved-selection exception.

B) Keep the upstream requirement and story wording for now and record the U6 deployment behavior in the infrastructure and handler docs.

C) Other (describe the wording and reason after the answer tag).

[Answer]: A: Name the deployed primary setting, require a configured fallback after the primary retry fails, and preserve the saved-selection exception. Apply during integration.

## Desktop acceptance references

The owner approved updating D1, NFR-5.2, R2, US-6.1 and the U6 acceptance docs during integration. One full pass on the deployed endpoint is sufficient on ChatGPT Desktop (Codex), Claude Desktop or Antigravity Desktop. Record the selected client, version and results for native authentication, all 12 tools, invalid-key rejection, session isolation, planning through a shortlist and plan resume. Claude Code is optional for development. Local smoke results count as development evidence.
