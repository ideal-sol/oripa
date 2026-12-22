## Task

- Task ID:
- Issue (`none` allowed):
- Risk:
- Lane:
- Application Runtime Activation:
- UI Verification:
- Codex role:
- Base SHA:
- Head branch:
- Base branch:
- Worktree mode (`current` / `dedicated`):
- Task Policy (scope control / temporary wrapper policy and disposition):
- Source Lock (`none` allowed):
- Migration Allocation Lock (`not applicable` allowed):

## Summary

<!-- Explain why this Change is needed and what it delivers. Link the Issue if used. -->

## Specification sources

<!-- List finalized documents, ADRs and explicit human decisions. -->

## Scope

<!-- Normally omit Allowed paths. If selected, insert a level-three heading
named "Allowed paths" here and list the paths authorized in advance as bullets.
Never derive permission from the diff. -->

### Changed files

<!-- List every path in the actual Git diff, one bullet per path. -->
-

### Explicitly not changed

-

## Technical impact

- Application:
- API / OpenAPI:
- Database / migration:
- Authentication / authorization:
- Point / payment / draw:
- Infrastructure / deployment:
- Package / compatibility:

## Migration state

- Migration created:
- Migration applied locally:
- Migration applied to staging:
- Migration applied to production:

## Verification performed

-

## Verification not performed

-

## GitHub checks

- Expected head SHA:
- Available checks:
- Required checks: policy-gate, quality-gate, security-gate, integration-gate, ci-gate
- Pending / failed / skipped checks:

## Self-review evidence

- Evidence schema:
- Reviewed head SHA:
- Scope result:
- Secret / PII result:
- SEV-0 findings:
- SEV-1 findings:
- Evidence URL / comment:

## Security and privacy

- [ ] No secrets, credentials, tokens or private keys are included.
- [ ] No production data or personal information is included.
- [ ] Authorization and site-isolation boundaries were reviewed where relevant.
- [ ] Generated files and dependencies were reviewed where relevant.

## Deployment and rollback

- Commit / push / merge state:
- Squash SHA / actor / head and merge trees / content diff:
- Control and branch cleanup / main synchronization:
- Deployment required:
- Rollback procedure:
- Production approval required:

## Trial metrics

<!-- State the interval and active work alongside elapsed time. Count parallel
time once, report actual waits and mark unknowns unmeasured. -->
- Task elapsed time:
- CI wait time:
- Checks rerun count: <!-- Same head only. Separate automatic CI on new heads. -->
- Build count:
- Runtime Activation count:
- Human wait time:

## Known risks and limitations

-

## Reserved human decisions

- Authorized stopping point and Human review status:
- Merge GO or advance delegation (scope, conditions, expiry), or none:
- Separate deployment authority, or none:

## Checklist

- [ ] One Change, one Branch and one PR were used.
- [ ] Conditional controls were reassessed and their use and disposition recorded.
- [ ] Lane and Application Runtime Activation match the PR and any selected policy or Issue.
- [ ] Lane was not downgraded by Codex.
- [ ] Declared changed files match the actual Git diff.
- [ ] Exact allowed paths pass when that optional scope control was selected.
- [ ] Unexpected changes were not ignored.
- [ ] Executed and unexecuted tests are clearly separated.
- [ ] Commit, push, merge, staging and production states are clearly separated.
- [ ] The current head SHA matches the reviewed head SHA.
- [ ] Fresh machine-readable self-review evidence exists for the current head.
- [ ] All five Required Checks passed without bypass.
- [ ] No SEV-0 or SEV-1 finding remains.
- [ ] Reviewed Tree evidence passes before Activation when a final-head Build is used.
- [ ] Explicit Human merge authority is valid and pre-merge checks pass. Leave unchecked at Draft handoff.
- [ ] Commercial Production GO, legal, accounting and provider decisions remain outside this PR.
