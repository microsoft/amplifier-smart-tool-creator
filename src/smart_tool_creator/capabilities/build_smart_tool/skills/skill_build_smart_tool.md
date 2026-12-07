`build-smart-tool` hands a whole smart tool to one agent: it builds a new tool in an empty
directory, builds one in place in a directory of other files such as a repository of skills or
notes, or extends the tool in a directory holding a `smart-tool.json`. The agent has the
creator's skills for researching a domain, designing a tool, and building its capabilities,
and its `init`, `check-conformance`, and `review-smart-tool` commands, and decides which to use.
It never stops to ask: it takes the answers its design assumed and lists them in its report. It
writes only in the directory, apart from temporary files such as clones of tools it reads, and
commits nothing but what `init` commits. A build takes much longer than a review, so detach it
rather than wait. A caller with a coding agent can build the tool itself instead, following
the same skills.

```bash
smart-tool-creator build-smart-tool \
  "Draft blameless postmortems from an incident's chat transcript and alert timeline" \
  --directory ~/src/incident-postmortem \
  --context "Findings from past postmortem sessions: ~/notes/postmortem-findings.md" \
  --context "The team's postmortem template: https://example.com/wiki/postmortem-template"
```

Events go to stderr as they come, one line each; the output message goes to stdout at the end.
Ctrl-C cancels the build, and its session can still be continued.

With `--detach`, the build runs in a process of its own that outlives the caller, and the
command exits 0 once its agent runs, printing the build's id and how to follow it. From any
process, `read-build-activity BUILD_ID` shows what the agent has done, `steer-build BUILD_ID
MESSAGE` tells it something, `cancel-build BUILD_ID` stops it, and `read-build BUILD_ID` gives
its report once it has ended. `list-builds` finds a build again without its id.

From Python: `build_smart_tool()` in `smart_tool_creator.lib`, async. It returns a run once the
agent is starting: `events()`, `steer(message)`, `cancel()`, and `result()`. Start the build and
await its result in one coroutine, since a build that is not detached runs in the event loop
that started it and ends with that loop:

```python
import asyncio

from smart_tool_creator.lib import build_smart_tool


async def main() -> None:
    run = await build_smart_tool("Draft blameless postmortems from an incident's chat transcript")
    async for event in run.events():
        print(event.kind, event.text)
    print((await run.result()).output_message)


asyncio.run(main())
```

## What to put in --context

Open text that holds or names anything the agent should draw on: notes, findings, a design,
files, directories, repositories, URLs, the skills or harness that hold the expertise today,
and where past sessions are and how to read them. The agent is not your host's agent: it
reaches only what the context names or holds. When only your host's own tools can reach its
past sessions, search them first and pass what you found. A request with a full design in its
context lets the agent go straight to `init`.

## Arguments

- `REQUEST`: what the tool is for, or what to change in it. Required.
- `--directory PATH`: empty or absent for a new tool, which is made there; holding other
  files, for a new tool built among them, which `init` leaves as they are; or holding a
  `smart-tool.json` at its root, for a tool to extend. Not a file. Default: the current
  directory, or the earlier build's with `--resume`.
- `--context TEXT`: repeatable; see above. Library: `context`, a list.
- `--resume BUILD_ID`: an earlier build's `build_id`; a new build continues its session, in its
  directory, with the request and any new context.
- `--detach`: run the build in a process of its own and return once its agent runs. Library:
  `detach=True`, which returns a `DetachedBuildRun` whose `output_message` says how to follow
  it, and takes no `intelligence`.
- `--timeout SECONDS`: how long the build may take; the agent is told to wrap up at 85% of it.
  Default: no limit. Library: `timeout_seconds`.
- `--agent-provider NAME`: one of `{{ agent_providers | join: "`, `" }}`. Default: the first
  installed, in that order, or the earlier build's with `--resume`.
- `--model ID`: a model id of that agent provider (`<provider>/<model>` for `amplifier-agent`);
  `list-intelligence-models` lists them. Default: `{{ default_intelligence_models.copilot }}`
  on `copilot`, `{{ default_intelligence_models["amplifier-agent"] }}` on `amplifier-agent`,
  `{{ default_intelligence_models.codex }}` on `codex`, `{{ default_intelligence_models.claude }}`
  on `claude`.
- `--reasoning-effort LEVEL`: `low`, `medium`, `high`, `xhigh`, or `max`. Default:
  `{{ default_intelligence_reasoning_effort }}`, or none for a model that takes none.
- `intelligence`: library only; an `Intelligence` to run through instead of `agent_provider`,
  for tests.

## Result

- `status`: `done`, `cancelled`, `timed-out`, or `failed`. The CLI exits 1 unless `done`.
- `report`: the agent's final message: what it built, the files, the command to try it, the
  checks and reviews it ran and what they found, its assumptions, and last, what was decided
  in the session that the tool's files do not hold. Without one, why there is none.
- `build_id`, `directory`, `session_id`.
- `resumable`: whether the session can be continued on this machine.
- `next`: the command that continues the session, with the change in its quotes:
  `smart-tool-creator build-smart-tool "<what to change>" --resume <build_id>`.
- `output_message`: all of this for the calling agent; the CLI prints it.

Each build keeps `build.json`, `events.jsonl`, `session/`, and `report.md`, and a detached
build also `process.log`, in its own folder
under `builds/` in the per-user state directory: `~/.local/state/smart-tool-creator/` on Linux,
`~/Library/Application Support/smart-tool-creator/` on macOS, and
`%LOCALAPPDATA%\smart-tool-creator\` on Windows.

## Continue the session or start a new build

Continue the session with `next` when the change refers to its conversation: an assumption to
correct, a question it listed, or something to put back how it was. Also when the build was
cancelled, timed out, failed, or crashed, to finish what it did not. The session runs on the
agent provider that made it.

Start a new build, with `--directory` and without `--resume`, when the change does not depend
on that conversation, another agent provider is wanted, the session is not on this machine
(`resumable` is false), or the session has become long. A new build reads the tool itself, so
it loses only the conversation. Pass in `--context` what the tool's files do not hold: the list
that ends the earlier report.

## Failures

The message goes to stderr and the exit code is 1. Found before the agent starts, with no
build made: an empty request, `uv` not on `PATH`, a directory that is a file or cannot be
made, or an agent provider that is
not installed or signed in (see Prerequisites in `smart-tool-creator --help`). With
`--resume`, also: no such build, a build still running (steer it, cancel it, or wait), one that
kept no session, another agent provider than the one that made the session, or a session that
cannot be continued on this machine; each message names the way out. When the agent cannot
start, or stops on an unexpected error (`build-error`), the build ends `failed` with the
message. When the agent ends with no `smart-tool.json` at the root of the directory, the build
ends `failed`, its report saying so ahead of the agent's. A detached build reports any of these
the same way. A bad invocation exits 2.
