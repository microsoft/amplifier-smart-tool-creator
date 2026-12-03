# Smart Tool Creator Development

## Development Setup

### Prerequisites

Install:

- [Git](https://git-scm.com/)
- [uv](https://docs.astral.sh/uv/getting-started/installation/) 0.9.17 or newer: Manages Python environments. Older versions cannot read the project's relative `exclude-newer` setting.
- [prek](https://github.com/j178/prek): Used for precommit hooks. Recommended to install through PyPI/uv with `uv tool install prek`. Use `uv tool upgrade prek` to update it.
- [pnpm](https://pnpm.io/installation) and [Node.js](https://nodejs.org/) 22 or newer: the test suite scaffolds a tool with `--mcp-app`, which builds its app with them.
- [GitHub CLI](https://cli.github.com/) for intelligence features with GitHub Copilot.
- [GitHub Copilot subscription](https://github.com/github/copilot-cli#prerequisites) for intelligent features through the `copilot` agent provider.
- [Model provider credentials](https://github.com/microsoft/amplifier-agent/blob/main/docs/providers.md), such as `OPENAI_API_KEY`, for intelligent features through the `amplifier-agent` agent provider.
- [Codex CLI](https://github.com/openai/codex) [signed in](https://developers.openai.com/codex/auth) with ChatGPT or an API key, for intelligent features through the `codex` agent provider.
- [`ANTHROPIC_API_KEY` or a cloud provider's credentials](https://code.claude.com/docs/en/agent-sdk/quickstart), for intelligent features through the `claude` agent provider.

### Initial Setup

1. Clone the repository:

   ```bash
   git clone https://github.com/microsoft/amplifier-smart-tool-creator.git
   cd amplifier-smart-tool-creator
   ```

1. Run the development installation script (sets up uv env and precommit hooks):

   ```bash
   uv run setup-for-dev.py
   ```

### Essential Development Commands

*Commands should be run from the repository root, unless otherwise specified.*

#### Precommit hooks

Setup precommit hooks:

```bash
prek install
```

Run precommit hooks manually:

```bash
prek run --all-files
```

#### Python Library Development

Create uv virtual environment and install dependencies:

```bash
uv sync --frozen --all-extras --all-groups
```

To update dependencies and the lock file:

```bash
uv sync -U --all-extras --all-groups
```

Smart Tool Creator is also a library, so its dependency ranges leave room for the projects that install it. Keep each floor unless a release within the range breaks the tool or the code uses a feature from a newer release. When a new major is out, try it and raise the cap if the checks pass. Tools that `init` scaffolds carry the same ranges, in `capabilities/init/scaffold.py` and the `uv-python` templates, so change them together. Verify the floors in a throwaway copy of the repository:

```bash
uv lock --resolution lowest-direct
uv sync --frozen --all-extras --all-groups
uv run --frozen pytest
```

`--frozen` keeps `uv run` on that lock; without it, uv resolves again to the newest releases.

`src/smart_tool_creator/intelligence/` is the `uv-python` intelligence templates rendered for this tool with every agent provider, so a change to one goes to the other. The models `list-intelligence-models` lists, `INTELLIGENCE_MODELS` in `schemas.py`, are also the ones `init` writes into every tool it scaffolds.

The app template's JavaScript dependencies (`mcp-app/app/` in the `uv-python` templates) are updated in a tool scaffolded from it:

```bash
uv run smart-tool-creator init app-deps --description "Updates the app template's dependencies" --no-agent-providers --mcp-app --directory <temporary folder>/app-deps
cd <temporary folder>/app-deps/app
pnpm update
cd ..
uv run build-app.py
```

Copy its `app/package.json` and `app/pnpm-lock.yaml` back into the template, then run the tests.

Lint code:

```bash
uv run ruff check --fix --config pyproject.toml
```

Format code (also formats code blocks in .md files):

```bash
uv run ruff format --config pyproject.toml
```

Type check:

```bash
uv run ty check .
```

Run tests:

```bash
uv run pytest
```

Run the deterministic capabilities on an install without any agent provider, then restore the full environment:

```bash
uv sync --no-dev
uv run --no-sync smart-tool-creator manifest
uv run --no-dev --with pytest --with pytest-asyncio pytest
uv sync --all-extras --all-groups
```

#### Conformance

Run the spec's [conformance kit](https://github.com/microsoft/amplifier-smart-tools/tree/main/conformance) against this repository through the tool's own capability, which fetches the kit and wraps it so this project's `smart-tool-creator` is on `PATH` for it to invoke:

```bash
uv run smart-tool-creator check-conformance
```

`uv run pytest` runs the same check, so a passing test suite includes conformance.

## Releasing

Each PR that changes the library or CLI bumps the version: `uv version --bump <part>`, then the same version in
`SMART_TOOL.md` and the `@v<version>` and `#v<version>` install pins in `README.md` and `SKILL.md`, which
`tests/test_manifest.py` holds to the package version.

Each PR also adds its user-visible changes under `## Unreleased` in `CHANGELOG.md`. A change that breaks callers starts
with `Breaking:`. The version bump renames `## Unreleased` to `## X.Y.Z (YYYY-MM-DD)` and starts a new, empty
`## Unreleased` above it.

Tag the merge commit right after the PR merges, since main's docs already point at the new tag:

```bash
git tag v<version> <commit>
git push origin v<version>
```

The tag runs `.github/workflows/release.yml`, which builds the wheel and sdist and publishes them as a GitHub Release
with generated notes.
