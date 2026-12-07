`list-builds` lists every build on this machine, running or ended, newest first. Use it to find
an earlier build without its id, then read it with `read-build` or continue it with
`build-smart-tool --resume BUILD_ID`.

```bash
smart-tool-creator list-builds
smart-tool-creator list-builds --directory ~/src/incident-postmortem
```

From Python: `list_builds(directory=None)` in `smart_tool_creator.lib`.

## Arguments

- `--directory PATH`: only the builds that worked in the tool in this directory. Default: every
  build.

## Result

JSON with `builds`, newest first, each with:

- `build_id`, `request`, `directory`, `started_at`, `ended_at`, `agent_provider`, and `model`.
- `state`: `running`, `done`, `cancelled`, `timed-out`, `failed`, or `crashed`. It says how the
  build ran, not how good the tool is.
- `resume`: the build whose session this one continues, when it does.
- `detached`: whether it runs in a process of its own.
- `resumable`: whether a new build can continue its session on this machine.
- `has_report`: whether the agent wrote its report.

`unreadable` lists each build folder, or the builds directory itself, that cannot be read, with
its `directory`, `reason`, and `remedy`. With no builds yet, both lists are empty.
