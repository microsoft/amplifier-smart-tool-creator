`init` creates a git repository (no remote) holding a tool that already passes the
conformance kit: manifest, descriptor, library, thin CLI, docs, tests, an `AGENTS.md`
carrying the spec's principles, and a gitignored `reference/` with shallow clones of the
spec and the agent provider SDKs to read while developing. The environment is synced and the first commit is
made.

```bash
smart-tool-creator init incident-postmortem --description "Writes, reviews, and tracks blameless postmortems from your incident platform's records" --skill --repository https://github.com/org/incident-postmortem
```

```python
from smart_tool_creator.lib import init

scaffold = init(
    "incident-postmortem",
    "Writes, reviews, and tracks blameless postmortems from your incident platform's records",
    skill=True,
    repository="https://github.com/org/incident-postmortem",
)
scaffold.root, scaffold.files, scaffold.references, scaffold.output_message
```

## Arguments

- `NAME`: the tool's slug, lowercase alphanumeric and hyphens. It becomes the manifest name,
  the CLI command, and the package name. Required.
- `--description TEXT`: what the tool is for and when to reach for it, in one sentence; it
  becomes the manifest description. Required.
- `--directory PATH`: where to create it; the name under the current directory when omitted.
  It must not exist, or must be empty.
- `--language`: the language the tool is written in. `uv-python`, the default, is the only
  one.
- `--agent-provider`: repeatable; an agent provider its model-backed capabilities can run
  through: `copilot`, `amplifier-agent`, `codex`, or `claude`. Each is an optional extra of
  the new tool, installed in its environment, with its SDK cloned into `reference/`. Every one
  when omitted. Library: `agent_providers`, a list, every one when `None`.
- `--no-agent-providers`: ship none, for a tool whose capabilities are all deterministic: no
  `intelligence/` package, extras, or provider prerequisites. Library: `agent_providers=[]`.
  Not together with `--agent-provider`.
- `--skill`: also ship an Agent Skill at `skills/<name>/SKILL.md` that teaches an agent to
  drive the tool. Off by default.
- `--repository URL`: the `https://` URL the tool will be cloned from. It is declared in
  `pyproject.toml`, every install instruction is built on it, and it becomes the `origin`
  remote; nothing is pushed. Without it, `https://github.com/<owner>/<name>` stands in, there
  is no remote, and the install instructions do not work until the placeholder is replaced
  and the tool is pushed.
- `--mcp-app`: also ship an MCP App, a view of the tool for a person, which the new tool's
  `app` command serves in a browser and its `mcp` command to a host that renders MCP Apps.
  It needs `pnpm` and Node 22 or newer. Off by default; see below for when to add one.

## When to add an MCP App

An MCP App is a view of the tool that a person opens in a browser or inside a host that renders MCP Apps.
It is optional. The library and the CLI do everything without it.

Add one when a person, not only an agent, needs to:
- See results that text cannot carry: images, 3D models, screenshots, charts, a long report with linked files.
- Find and compare work over time: every run on the machine, past and running, without IDs or folders.
- Watch long work while it runs: progress, activity, partial results.
- Give input that is hard to put into words: mark a region, draw, turn a model, pick one of several variants.
- Do a small action on something they can see: remove it, copy its ID, open its folder.

Do not add one when:
- The result is text or data that the agent reads and acts on. A good tool result is enough.
- Only agents or scripts call the tool.
- The view would show one answer once. A host already renders Markdown and tables.
- You do not know yet what the person looks at. Build the capability, use it, then decide.

Decide who drives before you build:
- View only. The agent starts and steers the work. The app shows it. Start here.
- View and tidy up. The app also has a few actions on things that exist.
- Workspace. The person starts and steers work in the app, and the agent does the same through the tool.

Examples:
- A check viewer: every check with its report, evidence gallery, and live activity. View only.
- An environment dashboard: every environment on the machine and its state, with a destroy action. View and tidy up.
- A 3D modeling workspace: look at the model from any side, give inputs, steer the agent. Workspace.
- An image workspace: mark and draw on an image, compare variants, start runs from references. Workspace.

{% raw %}To add an MCP App to a tool that exists, let `init` render the app for the tool's name
rather than rendering the templates by hand:

1. Scaffold a throwaway tool with the tool's name, description, and options plus `--mcp-app`
   into a temporary folder. The tool's files give the options: its agent providers are the
   extras in `pyproject.toml`, and `skills/` exists when `--skill` was given.
2. Copy into the tool every file the throwaway got from the templates under
   `capabilities/init/templates/uv-python/mcp-app`, keeping the folder layout: in the tool, a
   template's path has the package folder in place of `__package__` and no `.liquid` suffix.
3. For each template under `capabilities/init/templates/uv-python/base` with a
   `{% if mcp_app %}` block, add what the block renders, as it reads in the throwaway, to the
   same file in the tool. This includes the tool's `AGENTS.md`. Also add the reference
   repositories that `--mcp-app` clones to `setup-for-dev.py` and to the reference list in
   `AGENTS.md`, as they read in the throwaway.
4. In the tool, run{% endraw %} `uv add "{{ mcp_app_dependencies | join: '" "' }}"`{% raw %}, then
   `uv run build-app.py`, which installs the app's packages with pnpm and builds it, then
   `uv run pytest` and `prek run --all-files`.

Without a throwaway, render the same templates by hand: in a file that ends in `.liquid`,
replace `{{ name }}`, `{{ package }}`, `{{ title }}`, and `{{ error_class }}` with the tool's
slug, package folder, title, and error class, unwrap each `{% raw %}` block by dropping its
two tags and keeping what they wrap, and drop the suffix.{% endraw %}

## Result

`Scaffold` carries `root`, the new tool's distribution root; `files`, every file written,
relative to that root; `references`, the repositories cloned into `reference/`; and
`output_message`, what was created and what to do next in the new tool. The CLI prints
`output_message`.

Afterwards, work inside the new repository, following the next steps in that message: read
its `AGENTS.md`, fill in `docs/00-vision.md` and, if the surface is already clear,
`docs/01-library.md`, then add domain capabilities to its library and run the conformance kit
as its `CONTRIBUTING.md` describes. The docs come first because they set the stage for
everything implemented; keep them concise and written for people. Pushing is the user's call,
as is creating the remote and replacing the placeholder when `--repository` was not given.

## Failures

Deterministic, but it needs the network for `uv sync`, the reference clones, and, with
`--mcp-app`, the app's `pnpm install`.

A failure prints its message to stderr and exits 1: the name is not a slug, the description
is empty, an agent provider is unknown or named twice, `--repository` is not an `https://`
URL, the target directory is a file or is not empty, `git` or `uv` is not on `PATH`, or
`pnpm` with `--mcp-app`, git has no `user.name` or `user.email` for the first commit, a
reference cannot be cloned, or the app cannot be checked and built. A bad
invocation, including `--agent-provider` with `--no-agent-providers`, exits 2. Everything knowable is
checked before a file is written, so a failure caught there leaves no half-built tool.
