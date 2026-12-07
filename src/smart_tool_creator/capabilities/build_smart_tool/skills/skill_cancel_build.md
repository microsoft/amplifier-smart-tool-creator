`cancel-build` stops a build that is running, from any process. The cancel is left in the
build's folder, and the process running the build stops its agent within about a second. Its
last event, `finished` with status `cancelled`, shows when it has stopped. Its session can
still be continued with `build-smart-tool --resume BUILD_ID`.

```bash
smart-tool-creator cancel-build 20261204-142501-3f9a1c
```

From Python: `cancel_build(build_id)` in `smart_tool_creator.lib`.

## Arguments

- `BUILD_ID`: the build, from `build-smart-tool` or `list-builds`. Required.

## Result

Prints nothing and exits 0 once the cancel is left for the build.

## Failures

The message goes to stderr and the exit code is 1: no such build (`build-not-found`), a build
that has ended (`build-not-running`), or one whose process is gone (`build-crashed`), which has
stopped already and is continued with `build-smart-tool --resume BUILD_ID`.
