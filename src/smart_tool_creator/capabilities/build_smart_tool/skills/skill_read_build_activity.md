`read-build-activity` reads a build, running or ended, from any process: its state and what its
agent has done. Each event's `id` is its line in the build's `events.jsonl`.

A build can have thousands of events, so read only what you need:

```bash
# first, or when you have lost track: the state and the latest events
smart-tool-creator read-build-activity 20261204-142501-3f9a1c --tail-events 3
# then, again until it ends: only what came since the last id you read
smart-tool-creator read-build-activity 20261204-142501-3f9a1c --after-event 48 --tail-events 20
# one event whole, with a tool's arguments and result
smart-tool-creator read-build-activity 20261204-142501-3f9a1c --after-event 63 --before-event 65 --no-truncate
```

When `state` is no longer `running`, the last event is `finished`, with the `BuildResult` in
`data` (its whole `report` and `next`), or `failed`, with `code`, `message`, and `remedy`. When
`state` is `crashed`, the process died before writing either: read `process_log` when there is
one, then continue the build with `build-smart-tool --resume BUILD_ID`.

From Python: `read_build_activity()` in `smart_tool_creator.lib`.

## Arguments

- `BUILD_ID`: the build, from `build-smart-tool` or `list-builds`. Required.
- `--after-event N`: only events with an `id` larger than N. Past the build's last event it
  fails with `event-not-found`; read from the start again.
- `--before-event N`: only events with an `id` smaller than N.
- `--tail-events N`: of those, only the last N; `0` for none, to read only the state.
- `--no-truncate`: each event whole, as `events.jsonl` keeps it. Without it, the agent's prompt
  and a tool's full arguments and result are left out, and other long text is cut, marked with
  the line that keeps it whole. Library: `truncate=False`.

## Result

JSON with:

- `build`: the build's `build.json`: its `request`, `directory`, `context`, `resume`,
  `agent_provider`, `model`, `session_id`, `status`, `pid`, `detached`, and times.
- `state`: `running`, `done`, `cancelled`, `timed-out`, `failed`, or `crashed`, a build whose
  process is gone before it ended.
- `process_log`: the file holding what a detached build's process printed; null for any other.
- `events`: in order, each with `id`, `time`, `kind`, `text`, and `data`. Kinds: `started`,
  `progress` (the agent's messages), `reasoning`, `tool` (`data.phase` is `call` or `result`),
  `steered`, and last `finished` or `failed`.

## Failures

The message goes to stderr and the exit code is 1: no such build, a negative selection, or an
`--after-event` past the last event.
