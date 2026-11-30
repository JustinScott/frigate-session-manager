---
name: github-ci-verification
description: Verify GitHub Actions runs for exact pushed commits or pull requests, diagnose failures, and avoid false access-denied conclusions from empty tool results.
---

# GitHub CI verification

Use this skill whenever checking CI, reporting test status after a push, or investigating a GitHub Actions failure.

## Procedure

1. Identify the repository, full commit SHA, triggering event (push, pull_request, workflow_dispatch), and expected workflow.
2. Prefer a general GitHub Actions workflow-run listing, including push events. With the connected GitHub `fetch` operation, request:
   `https://api.github.com/repos/OWNER/REPO/actions/runs?head_sha=FULL_SHA&per_page=20`
   Substitute actual owner, repo and SHA. Inspect each run's `head_sha`, `event`, `status`, `conclusion`, `id`, and `html_url`. Do not confuse a run for a different commit or event with the target.
3. If empty, check `/actions/runs?per_page=20`, relevant workflow files and branch, and consider run creation delay. The specialized `fetch_commit_workflow_runs` wrapper currently filters to pull-request-triggered runs, so it must **not** be the only lookup for push CI. Empty combined commit statuses also do not establish that Actions did not run.
4. If a run failed, inspect `/actions/runs/RUN_ID/jobs`, job steps, and available logs/check-run annotations. If there are zero jobs, investigate workflow parsing, configuration, triggers, and startup rather than claiming Python tests failed. Inspect workflow YAML for malformed indentation or literal escape sequences such as `\\n`.
5. Distinguish `queued`, `in_progress`, `completed/success`, `completed/failure`, `cancelled`, and genuinely unavailable or unauthorized responses. Never claim green CI before a matching run completes successfully.
6. If a lookup fails or returns no data, try other supported read methods before declaring access unavailable. A real permission error must be reported as such, with the operation that failed.
7. After a fix is committed and pushed, verify the remote commit and check the new matching CI run. Report the actual status; if still running, say so. Do not change production configuration as part of CI troubleshooting without authorization.

## Reporting

Include the commit SHA, run URL, event, exact status/conclusion, root cause supported by evidence, fix applied, and any unresolved verification. Do not conflate locally executed tests with remote CI.
