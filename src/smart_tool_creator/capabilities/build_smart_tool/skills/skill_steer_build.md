`steer-build` sends a message to the agent of a build that is running, from any process. The
message is left in the build's folder, and the process running the build delivers it within
about a second; a `steered` event in `read-build-activity` shows when it landed.

```bash
smart-tool-creator steer-build 20261204-142501-3f9a1c "Leave out the MCP App"
```

From Python: `steer_build(build_id, message)` in `smart_tool_creator.lib`.

## Arguments

- `BUILD_ID`: the build, from `build-smart-tool` or `list-builds`. Required.
- `MESSAGE`: what to tell the agent. Required.

## Result

Prints nothing and exits 0 once the message is left for the build.

## Failures

The message goes to stderr and the exit code is 1: no such build (`build-not-found`), a build
that has ended (`build-not-running`), or one whose process is gone (`build-crashed`). Give an
ended or crashed build the message as the request of a new build that continues its session:
`smart-tool-creator build-smart-tool "<message>" --resume BUILD_ID`.
