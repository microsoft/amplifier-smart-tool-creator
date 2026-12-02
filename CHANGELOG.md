# Changelog

## Unreleased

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
