`list-intelligence-models` lists the models the model-backed capabilities run on, for the
installed agent providers. It needs no sign-in, so use it to pick a model before you call a
model-backed capability.

```bash
smart-tool-creator list-intelligence-models
```

From Python: `list_intelligence_models()` in `smart_tool_creator.lib`.

## Result

JSON with:

- `models`: one entry per model, with `agent_provider`, `id` (pass it as `--model`), `label`,
  `reasoning_efforts` (pass one as `--reasoning-effort`), and `vision` (whether it can be
  shown images). Empty when no agent provider is installed.
- `default`: the `agent_provider`, `model`, and `reasoning_effort` that `add-smart-capability`
  runs with when given none. The reviews (`check-spec-adherence`, `check-best-practices`,
  `review-smart-tool`) have default models of their own, named in their `--help`.
