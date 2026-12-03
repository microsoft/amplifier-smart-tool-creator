# CLI Reference

The CLI is a thin wrapper over the [library](01-library.md): one command per capability, taking the same arguments under the same names, and doing nothing the library does not. 
What each argument means and what a capability returns or raises is documented there. This page covers only what the CLI adds: the invocation shape, and what reaches stdout, stderr, and the exit code.

Results go to stdout and diagnostics to stderr. A failure the library can name prints its message and remedy to stderr and exits 1; a bad invocation exits 2.
Ctrl-C cancels a model-backed command's agents.

## Help

```
smart-tool-creator -h                 terse summary for a person: the commands, a line each
smart-tool-creator --help             the tool's skill, written for an agent driving it
smart-tool-creator <command> -h       terse summary of one command: its arguments and defaults
smart-tool-creator <command> --help   that command's skill, written for an agent about to call it
smart-tool-creator -V, --version      the installed version
```

`--help` on the tool prints what `lib.skill()` returns and on a command what `lib.skill("<command>")` returns; the CLI adds nothing of its own.

## smart-tool-creator manifest

```bash
smart-tool-creator manifest
```

`lib.load_manifest()`, printed as JSON.

## smart-tool-creator list-intelligence-models

```bash
smart-tool-creator list-intelligence-models
```

`lib.list_intelligence_models()`, printed as JSON.

## smart-tool-creator init

```bash
smart-tool-creator init NAME --description TEXT [--directory PATH] [--language uv-python] [--agent-provider copilot|amplifier-agent|codex|claude]... [--no-agent-providers] [--skill] [--repository URL] [--mcp-app]
```

`lib.init(name, description, ...)` with `NAME` positional and every other argument an option of the same name, except `agent_providers`: each `--agent-provider` adds one, every one when none is given, and `--no-agent-providers` passes an empty list. 
Giving both exits 2.
Prints the result's `output_message`: where the tool landed, what was written and committed, the repositories cloned into `reference/`, and the next steps.

## smart-tool-creator check-conformance

```bash
smart-tool-creator check-conformance [--directory PATH] [--timeout 20]
```

`lib.check_conformance(directory, timeout)`. 
Prints the result's `output_message`: one line per rule with the kit's status and detail, the verdict with its counts, and the spec sentence behind each failing rule. 
Exits 1 when the verdict is `FAIL`.

## smart-tool-creator check-spec-adherence

```bash
smart-tool-creator check-spec-adherence [--directory PATH] [--check ID]... [--agent-provider copilot|amplifier-agent|codex|claude] [--model MODEL] [--reasoning-effort high] [--max-parallel-reviews 4]
```

`lib.check_spec_adherence(directory, checks, ...)` with `--check` repeated once per id. 
Prints the result's `output_message`: one line per finding, each deviation with its spec sentences, evidence, and suggestion, the counts, and the next step. 
Exits 1 when any finding deviates. A `--max-parallel-reviews` below 1 exits 2.

## smart-tool-creator check-best-practices

```bash
smart-tool-creator check-best-practices [--directory PATH] [--check ID]... [--agent-provider copilot|amplifier-agent|codex|claude] [--model MODEL] [--reasoning-effort high] [--max-parallel-reviews 4]
```

`lib.check_best_practices(directory, checks, ...)` with `--check` repeated once per id. 
Prints the result's `output_message`: one line per finding, each suggestion with its practice, evidence, and suggestion, and the counts. 
Exits 0 on a completed review, whatever it suggests.

## smart-tool-creator review-smart-tool

```bash
smart-tool-creator review-smart-tool [--directory PATH] [--tier conformance|spec-adherence|best-practices]... [--check ID]... [--agent-provider copilot|amplifier-agent|codex|claude] [--model MODEL] [--reasoning-effort high] [--max-parallel-reviews 4] [--previous-review PATH]
```

`lib.review_smart_tool(directory, tiers, checks, ...)` with `--tier` and `--check` repeated once per entry. A `--tier` that is not a tier exits 2. 
`--previous-review` reads the JSON file an earlier run saved into the `SmartToolReview` that `previous` takes; a file that cannot be read or is not a review exits 1, naming the path, and one another version saved and this one cannot read says to run a full review. 
Prints the result's `output_message`: a line per tier, failing rules and deviations, tiers that did not finish, suggestions, where the review was saved, and the next step. 
Exits 1 when the kit failed, a spec check deviates, or a tier did not finish. Suggestions never change the exit code.

## smart-tool-creator add-smart-capability

```bash
smart-tool-creator add-smart-capability REQUEST [--directory PATH] [--context TEXT]... [--agent-provider copilot|amplifier-agent|codex|claude] [--model MODEL] [--reasoning-effort high]
```

`lib.add_smart_capability(request, ...)` with `REQUEST` positional and `--context` repeated once per entry. 
Prints the result's `output_message`: the agent's report, one line per check with its status (a skipped check names why on the same line), the next steps, and any check still failing after the fix rounds. 
When one is, the exit code is 1; the work stays in the tool's working tree either way.
