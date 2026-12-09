<h1 align="center">Smart Tool Creator</h1>

<p align="center">
  <a href="https://microsoft.github.io/amplifier-smart-tool-creator/">Website</a> |
  <a href="https://microsoft.github.io/amplifier-smart-tools/">Smart Tools</a>
</p>

<p align="center">Turn what you know into a tool any agent can use. It builds the tool and checks it against the spec.</p>

## Quickstart

Ask your agent:

> Go to https://github.com/microsoft/amplifier-smart-tool-creator and install it.

Then describe the tool you want to build:

> Create a research notebook smart tool. Give it a topic, URLs, papers, or datasets to gather and organize in a searchable local collection. Track sources and changes over time, and let me ask questions across everything I have collected, with citations back to the original material.

For manual setup, see [Installation](#installation).

## About

Smart Tool Creator builds [smart tools](https://github.com/microsoft/amplifier-smart-tools).
It scaffolds the structure the spec requires, checks a tool against the spec's conformance kit, reviews it against the parts of the spec the kit cannot decide and against best practices beyond the spec, and turns what you know into a built tool, or extends one.

Your coding agent can hand the whole build to `build-smart-tool`, which runs one agent that follows the same skills.
Or it can build the tool itself by following the creator's skills for researching a domain, designing a smart tool, and building its capabilities.

We support the [Microsoft Copilot SDK](https://github.com/microsoft/copilot-sdk), [Amplifier Agent](https://github.com/microsoft/amplifier-agent), the [OpenAI Codex SDK](https://github.com/openai/codex/tree/main/sdk/python), and the [Claude Agent SDK](https://github.com/anthropics/claude-agent-sdk-python).

## Installation

Prerequisites:
- [uv](https://docs.astral.sh/uv/getting-started/installation/) 0.9.17 or newer
- [Git](https://git-scm.com/), for uv to fetch the tool from its repository. `init` also makes the new tool's first commit with it, so set `user.name` and `user.email` with `git config --global`.
- For the model-backed capabilities, one of:
  - `copilot` agent provider: [GitHub CLI](https://cli.github.com/) signed in to an account with a [GitHub Copilot subscription](https://github.com/github/copilot-cli#prerequisites).
  - `amplifier-agent` agent provider: the model provider's credentials, for instance `OPENAI_API_KEY` for the default `openai/...` models. See [providers](https://github.com/microsoft/amplifier-agent/blob/main/docs/providers.md).
  - `codex` agent provider: the [Codex CLI](https://github.com/openai/codex) signed in with ChatGPT or an API key. See [authentication](https://developers.openai.com/codex/auth).
  - `claude` agent provider: `ANTHROPIC_API_KEY`, or any of its other supported modes of [authentication](https://code.claude.com/docs/en/agent-sdk/quickstart).
- [Node.js](https://nodejs.org/) 22.20 or later, for the `npx skills` commands.
- (Optional) Install the Smart Tools skill so your agent knows about Smart Tools: `npx skills add microsoft/amplifier-smart-tools`

Install the agent skill and the tool:

```bash
# Install the Agent Skill so your agent knows about it.
npx skills add microsoft/amplifier-smart-tool-creator#v0.7.3
# Install the tool, choosing the provider(s) you want
uv tool install "amplifier-smart-tool-creator[all | copilot | amplifier-agent | codex | claude] @ git+https://github.com/microsoft/amplifier-smart-tool-creator@v0.7.3"
# Check the install; needs no credentials
smart-tool-creator manifest
```

To use it as a library:

```bash
uv add "amplifier-smart-tool-creator[all] @ git+https://github.com/microsoft/amplifier-smart-tool-creator@v0.7.3"
```

To update, find the newest release, then run the install commands again with its tag. Each release is a `v<version>`
tag and an install stays on its tag, so `uv tool upgrade` does not move it. Before moving a project that uses it as a
library, read the `Breaking:` entries in the [changelog](CHANGELOG.md).

```bash
git ls-remote --tags --refs --sort=-v:refname https://github.com/microsoft/amplifier-smart-tool-creator "v*" | head -1
```

To uninstall:

```bash
npx skills remove smart-tool-creator   # add -g for global installs
uv tool uninstall amplifier-smart-tool-creator
```

## Interface

```bash
# Print the tool's manifest as JSON
smart-tool-creator manifest

# List the models the model-backed capabilities can run on
smart-tool-creator list-intelligence-models

# Scaffold a new smart tool into ./incident-postmortem, optionally with an Agent Skill and the repository it will be pushed to. Specify a specific directory with --directory, and add --mcp-app for an MCP App
smart-tool-creator init incident-postmortem --description "Writes, reviews, and tracks blameless postmortems from your incident platform's records" --skill --repository https://github.com/org/incident-postmortem

# Review a smart tool: the conformance kit, then the spec adherence and best practices reviews (model-backed)
smart-tool-creator review-smart-tool --directory ./incident-postmortem

# Run the conformance kit against a smart tool
smart-tool-creator check-conformance --directory ./incident-postmortem

# Review a smart tool against the parts of the spec the kit cannot decide, and get suggestions (model-backed)
smart-tool-creator check-spec-adherence --directory ./incident-postmortem

# The same review through Amplifier Agent on another model
smart-tool-creator check-spec-adherence --directory ./incident-postmortem --agent-provider amplifier-agent --model anthropic/claude-opus-5-5

# Suggest what the author may improve beyond the spec; never a failure (model-backed)
smart-tool-creator check-best-practices --directory ./incident-postmortem

# Build a smart tool, in a new directory or in place in an existing repository, or extend one, with one agent; continue it later with --resume <build_id> (model-backed)
smart-tool-creator build-smart-tool "Draft blameless postmortems from an incident's chat transcript and alert timeline" --directory ./incident-postmortem --context "Findings from past postmortem sessions: ./notes/postmortem-findings.md"

# The same build in a process of its own; it prints the build's id and how to follow it
smart-tool-creator build-smart-tool "Draft blameless postmortems from an incident's chat transcript and alert timeline" --directory ./incident-postmortem --detach

# Watch, steer, or cancel a running build, find builds again, and read one with its report
smart-tool-creator read-build-activity <build_id> --tail-events 3
smart-tool-creator steer-build <build_id> "Leave out the MCP App"
smart-tool-creator cancel-build <build_id>
smart-tool-creator list-builds --directory ./incident-postmortem
smart-tool-creator read-build <build_id>

# Print the skills for researching a domain, designing a smart tool, and building one of its capabilities
smart-tool-creator researching-a-domain-skill
smart-tool-creator designing-a-smart-tool-skill
smart-tool-creator building-capabilities-skill
```

See the [CLI reference](docs/02-cli.md) for every flag and the [library reference](docs/01-library.md) for the Python surface.

## Contributing

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for details on how to set up your development environment.

> [!NOTE]
> This project is not currently accepting external contributions, but we're actively working toward opening this up. We value community input and look forward to collaborating in the future. For now, feel free to fork and experiment!

Most contributions require you to agree to a
Contributor License Agreement (CLA) declaring that you have the right to, and actually do, grant us
the rights to use your contribution. For details, visit [Contributor License Agreements](https://cla.opensource.microsoft.com).

When you submit a pull request, a CLA bot will automatically determine whether you need to provide
a CLA and decorate the PR appropriately (e.g., status check, comment). Simply follow the instructions
provided by the bot. You will only need to do this once across all repos using our CLA.

This project has adopted the [Microsoft Open Source Code of Conduct](https://opensource.microsoft.com/codeofconduct/).
For more information see the [Code of Conduct FAQ](https://opensource.microsoft.com/codeofconduct/faq/) or
contact [opencode@microsoft.com](mailto:opencode@microsoft.com) with any additional questions or comments.

## Trademarks

This project may contain trademarks or logos for projects, products, or services. Authorized use of Microsoft
trademarks or logos is subject to and must follow
[Microsoft's Trademark & Brand Guidelines](https://www.microsoft.com/legal/intellectualproperty/trademarks/usage/general).
Use of Microsoft trademarks or logos in modified versions of this project must not cause confusion or imply Microsoft sponsorship.
Any use of third-party trademarks or logos are subject to those third-party's policies.
