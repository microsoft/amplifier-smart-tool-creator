# Changelog

## Unreleased

## 0.6.1 (2026-12-04)

- The `capability-help` spec adherence check asks whether a caller with only a capability's help can call it correctly and read its result, following the spec's revised wording. A missing worked invocation or a small gap no longer fails a review on its own.
- `add-smart-capability` and the `init` templates write shorter capability skills: a worked invocation only where the arguments alone would leave a caller guessing.
- Every capability's `--help` is shorter.

## 0.6.0 (2026-12-03)

- `review-smart-tool --previous-review` re-reviews to confirm the fixes to an earlier review: it runs only what that review left open, and fails only on a problem still there or one the changes since brought in. A problem that was already there and that it did not report is listed under "Also seen" and never fails it.
- Every `review-smart-tool` run saves its review as JSON under the per-user state directory. The result's `saved_to` names the file, `commit` the tool's git commit, and `creator_version` the version that made it, and a review with deviations ends with the command that confirms their fixes.
- Spec adherence findings carry `earlier_status` and `also_seen` in a re-review.
- The spec adherence review holds `deviates` to a bar: a problem must leave a typical caller stuck, misled, or with a wrong result, so rare situations and wording a caller reads past no longer fail a review.
- Releases are tagged `v<version>` and published as GitHub Releases. Install commands pin the release tag, so `uv tool upgrade` does not move an install; the Agent Skill and the README say how to find and install a newer release.
- `--help` no longer carries the tool's own install commands, which are in the README and the Agent Skill.
- The `amplifier-agent` agent provider takes `openai/gpt-6.2-astra`, as `copilot` and `codex` already take `gpt-6.2-astra`.

## 0.5.0 (2026-12-02)

- Breaking: `check-spec-adherence` no longer runs the conformance kit, and its report has no `conformance` field. `check-conformance` runs the kit, and `review-smart-tool` runs both.
- Breaking: the spec adherence checklist is new and updated.
- New `check-best-practices` capability reviews a smart tool against best practices beyond the spec and suggests what its author may change.
- New `review-smart-tool` capability runs the conformance kit as a gate, then the spec adherence and best practices reviews together.
- `--max-parallel-reviews` limits how many reviewer runs go at once, 4 by default.

## 0.4.0 (2026-12-02)

- Breaking: the model-backed library functions are async, and the `Intelligence` interface starts a run that the caller follows through its events, steers, cancels, and awaits for its result.
- Breaking: `SmartToolCreatorError` now takes `code`, `message`, and `remedy`, so a caller can branch on a stable code and show how to fix the failure.
- `init --mcp-app` scaffolds a tool with an MCP App: a view built with pnpm, served by the tool's own MCP server.
- A run without a workspace works in a new temporary folder, removed when the run ends.
- MCP servers can be given to the agent on every agent provider.
- Copilot Fusion is supported on the `copilot` agent provider as `balance`, `hydrafusion`, and `hydrafusion-max`.
- The default model was updated to `gpt-6.2-sol` on `copilot` and `codex` and `openai/gpt-6.2-sol` on `amplifier-agent`, and the default reasoning effort is `high`.
- New `list-intelligence-models` capability lists the models each installed agent provider runs on, with their reasoning efforts.
- All templates were generally updated to match newer smart tool best practices.
