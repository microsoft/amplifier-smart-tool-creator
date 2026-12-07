`init` creates a new smart tool in a git repository: manifest, descriptor, library, thin CLI,
docs, tests, and an `AGENTS.md`, already passing the conformance kit when every file was written.
It syncs the tool's environment, commits what it made, and shallow-clones the spec and the agent
provider SDKs into a gitignored `reference/` to read while developing. It needs the network.
Nothing is pushed.

```bash
smart-tool-creator init incident-postmortem \
  --description "Writes, reviews, and tracks blameless postmortems from your incident platform's records" \
  --repository https://github.com/org/incident-postmortem \
  --skill
```

From Python: `init()` in `smart_tool_creator.lib`.

## Arguments

- `NAME`: the tool's slug: lowercase letters, digits, and single hyphens. It becomes the
  manifest name, the CLI command, and the package name. Required.
- `--description TEXT`: one sentence on what the tool is for and when to reach for it; it
  becomes the manifest description. Required.
- `--directory PATH`: where to create it. Default: `NAME` under the current directory. What it
  already holds is left as it is and kept out of the commit: a file the scaffold has is not
  written, and a git repository keeps its history, branch, and remotes, with `origin` added
  only when it has none.
- `--language`: the language of the tool. `uv-python` is the only one and the default.
- `--agent-provider NAME`: repeatable; `copilot`, `amplifier-agent`, `codex`, or `claude`, for
  the tool's model-backed capabilities. Each becomes an optional extra of the tool, installed,
  with its SDK cloned into `reference/`. Default: all of them. Library: `agent_providers`, a
  list; `None` for all.
- `--no-agent-providers`: none, for a tool whose capabilities are all deterministic: no
  `intelligence/` package and no extras. Not with `--agent-provider`. Library:
  `agent_providers=[]`.
- `--skill`: also ship an Agent Skill at `skills/<name>/SKILL.md` that teaches an agent to
  drive the tool.
- `--repository URL`: the `https://` URL the tool will be cloned from. It goes into
  `pyproject.toml` and every install instruction, and becomes the `origin` remote. Without it,
  `https://github.com/<owner>/<name>` stands in, there is no remote, and the install
  instructions do not work until the placeholder is replaced and the tool is pushed.
- `--mcp-app`: also ship an MCP App (see below). Needs `pnpm` and Node 22 or newer.

## When to add an MCP App

An MCP App is a view of the tool for a person: the tool's `app` command serves it in a browser,
and its `mcp` command serves it to a host that renders MCP Apps. The library and the CLI do
everything without it.

Add one when a person, not only an agent, needs to:
- See results text cannot carry: images, 3D models, screenshots, charts, a long report with linked files.
- Find and compare work over time, past and running, without IDs or folders.
- Watch long work while it runs: progress, activity, partial results.
- Give input that is hard to put into words: mark a region, draw, turn a model, pick a variant.
- Act on something they can see: remove it, copy its ID, open its folder.

Skip it when the result is text or data the agent acts on, only agents or scripts call the
tool, the view would show one answer once, or you do not yet know what the person looks at.

Decide who drives before you build. Start with a view only: the agent drives, the app shows
(a check viewer). Add a few actions on what exists when needed (an environment dashboard with a
destroy action). Build a workspace, where the person also starts and steers work, only when
that is the point (a design workspace).

{% raw %}To add an MCP App to a tool that exists, let `init` render it for the tool's name:

1. Scaffold a throwaway tool into a temporary folder with the tool's name, description, and
   options plus `--mcp-app`. The tool's agent providers are the extras in its `pyproject.toml`;
   it has `--skill` when `skills/` exists.
2. Copy into the tool every file the throwaway got from the templates under
   `capabilities/init/templates/uv-python/mcp-app`, keeping the layout (the package folder in
   place of `__package__`, no `.liquid` suffix).
3. For each template under `capabilities/init/templates/uv-python/base` with a
   `{% if mcp_app %}` block, add what the block renders in the throwaway to the same file in
   the tool, `AGENTS.md` included. Also add the reference repositories `--mcp-app` clones to
   `setup-for-dev.py` and to the reference list in `AGENTS.md`, as in the throwaway.
4. In the tool, run{% endraw %} `uv add "{{ mcp_app_dependencies | join: '" "' }}"`{% raw %}, then
   `uv run build-app.py` (installs the app's packages with pnpm and builds it), then
   `uv run pytest` and `prek run --all-files`.

Without a throwaway, render the same templates by hand: in each `.liquid` file, replace
`{{ name }}`, `{{ package }}`, `{{ title }}`, and `{{ error_class }}` with the tool's slug,
package folder, title, and error class, unwrap each `{% raw %}` block by dropping its two tags,
and drop the suffix.{% endraw %}

## Result

`root` (the new tool's directory), `files` (every file written, relative to `root`),
`not_written` (every file the scaffold has that was already there and left as it was),
`references` (the repositories cloned into `reference/`), and `output_message`, which the CLI
prints. Then work inside the new repository and follow the "Next" steps in `output_message`.
Pushing, and creating the remote, is the user's call.

## Failures

The message goes to stderr and the exit code is 1. Checked before a file is written, so
nothing is left behind: the name is not a slug, the description is empty, `--repository` is
not `https://`, an agent provider is named twice, the directory is a file, `git` or `uv` (or
`pnpm` with `--mcp-app`) is not on `PATH`, or git has no `user.name` or `user.email`. A later
step (`uv sync`, a reference clone, the app build) that fails leaves a partial tool and names
any file left as it was, the likely cause. Remove what `init` added before it runs again, or
it leaves those files as they are too. A bad invocation, including an
unknown agent provider or `--agent-provider` with `--no-agent-providers`, exits 2.
