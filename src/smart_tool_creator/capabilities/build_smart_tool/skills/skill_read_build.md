`read-build` reads one build as it stands, running or ended: its record, its report, and how to
continue it.

```bash
smart-tool-creator read-build 20261204-142501-3f9a1c
```

From Python: `read_build(build_id)` in `smart_tool_creator.lib`.

## Arguments

- `BUILD_ID`: the build, from `build-smart-tool` or `list-builds`. Required.

## Result

JSON with:

- `build`: the build's `build.json`, as `read-build-activity` gives it.
- `state`: how the build ran, as `list-builds` gives it.
- `build_directory`: where the build keeps its files.
- `report`: the agent's final message, ending with what the session decided that the tool's
  files do not hold; null until it writes one.
- `process_log`: the file holding what a detached build's process printed; null for any other.
- `resumable`: whether a new build can continue its session on this machine.
- `next`: the command that continues it, with the change in its quotes.
- `resumes`: the build whose session this one continues; `resumed_by`: the builds that continue
  this one's, oldest first.

## Failures

The message goes to stderr and the exit code is 1 when there is no such build.
