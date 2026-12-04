`manifest` prints the tool's manifest as JSON. It takes no arguments and needs no credentials,
so use it to verify an install: JSON on stdout and exit 0 mean the tool is installed and runs.

```bash
smart-tool-creator manifest
```

From Python: `load_manifest()` in `smart_tool_creator.lib`.

## Result

JSON with `smart_tool_format`, `name`, `version`, `description`, `use_cases`, `platforms`,
`requires`, and `body`, the Markdown the tool's skill renders.
