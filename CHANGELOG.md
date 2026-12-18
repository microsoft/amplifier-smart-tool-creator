# Changelog

## Unreleased

## 0.7.5 (2026-12-18)

### Security

- The MCP App template that `init` scaffolds locks `cross-spawn` 7.1.2 and `minimatch` 11.0.12, which fix command and argument injection in `cross-spawn` and a cache bypass in `minimatch`.

### Changed

- The MCP App template moves to `@modelcontextprotocol/client` and `@modelcontextprotocol/core` 2.5, `@modelcontextprotocol/ext-apps` 2.1, Vite 8.4, and ESLint 10.16. `tsc` runs TypeScript 7.0, and ESLint uses the TypeScript 6 API that `typescript-eslint` supports.
- Updated the agent SDKs: `claude-agent-sdk` 0.2.192, `microsoft-copilot-sdk` 2.0.12, and `openai-codex` 0.179.0.

## 0.7.4 (2026-12-14)

### Added

- The `copilot` and `codex` agent providers take `gpt-6.3-astra`, and `amplifier-agent` takes `openai/gpt-6.3-astra`.

### Changed

- Updated the Codex SDK to 0.177.4. The `codex` extra, here and in tools that `init` scaffolds, requires `openai-codex` 0.177.3 or newer, the first release that knows `gpt-6.3-astra`.
- Updated `amplifier-agent` to 0.31.3.

## 0.7.3 (2026-12-08)

### Changed

- Requires `python-liquid` 3.x instead of 2.x.

## 0.7.2 (2026-12-08)

### Changed

- Updated `amplifier-agent` to 0.31.2.

## 0.7.1 (2026-12-07)

### Changed

- Updated `amplifier-agent` to 0.31.1, so `read_file` on the `amplifier-agent` provider shows images to the model.

## 0.7.0 (2026-12-07)

### Breaking

- Removed `add-smart-capability`, `lib.add_smart_capability`, and `AddedCapability`. To add a capability to an existing smart tool, run `build-smart-tool` on the tool directory, or follow the `building-capabilities` skill printed by `building-capabilities-skill`.
- The `copilot` extra installs `microsoft-copilot-sdk` 2.x. It replaces `github-copilot-sdk` 1.x, which is deprecated. The two SDKs cannot be in one environment: both install with no error, and one of them stops working.
  - Most installs need no action. `uv tool install` replaces the old SDK. Amplifier Agent with OpenAI or Anthropic models uses neither SDK.
  - A project that needs the old SDK, such as one that installs `amplifier-agent[github-copilot]`, has three options:
    - Use amplifier-smart-tool-creator as a tool (`uv tool install`), which keeps it in an environment of its own.
    - Install amplifier-smart-tool-creator without the `copilot` extra, and name the agent provider on each model-backed call, for example `--agent-provider amplifier-agent`.
    - Stay on amplifier-smart-tool-creator 0.6.1.

### Added

- Added `build-smart-tool` to build a new smart tool or extend an existing one with a single agent:
  - Builds in an empty directory, in place inside a directory that already has files, or in an existing smart tool repository, using Smart Tool Creator's skills and `init`, `check-conformance`, and `review-smart-tool`.
  - `--detach` runs the build in a background process that keeps running after the caller exits.
  - `--resume` continues a previous build's session in a new build; the result's `next` field gives the resume command.
- Added `steer-build`, `cancel-build`, `read-build-activity`, `list-builds`, and `read-build` to steer, cancel, follow, list, and inspect builds from any process. Build state (record, events, session, and report) is stored under `builds/` in the per-user state directory.
- Added `researching-a-domain-skill`, `designing-a-smart-tool-skill`, and `building-capabilities-skill` to print the Agent Skills for domain research, smart tool design, and building deterministic or model-backed capabilities so they can be used separately.
- Added `--timeout` to `review-smart-tool`, `check-spec-adherence`, and `check-best-practices`, and `timeout_seconds` to their library functions: how long each reviewer may take.

### Changed

- `init` now scaffolds into non-empty directories, removing the `directory-not-empty` error:
  - Existing files are left untouched and listed in the new `not_written` result field. The scaffold commit includes only the files `init` created.
- A reviewer now has no time limit by default.
- The `copilot` extra of a tool that `init` scaffolds installs `microsoft-copilot-sdk` 2.x, and its `copilot` agent provider uses the 2.x API.
- If Copilot SDK does not start, the error also points to other possible issues. The same holds in a tool that `init` scaffolds.
- Updated `amplifier-agent` to 0.31.0 and improved the `amplifier-agent` provider.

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
