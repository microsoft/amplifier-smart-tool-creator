---
name: smart-tool-creator
description: >-
  Create, validate, and evaluate smart tools that follow the Amplifier Smart Tool Spec,
  by driving the smart-tool-creator smart tool from a CLI, a library, or an agent. Use
  when (1) packaging domain expertise as a standalone tool any agent can call, or
  extending one, (2) checking an existing smart tool against the spec and its conformance
  kit, (3) measuring how well a smart tool's model-backed capabilities work. Triggers on
  "smart tool", "smart-tool-creator", "amplifier smart tool", "conformance kit",
  "SMART_TOOL.md", "smart-tool.json".
license: MIT
metadata:
  author: DavidKoleczek
  repository: https://github.com/microsoft/amplifier-smart-tool-creator
---

# Using smart-tool-creator

A smart tool for building smart tools. It scaffolds the structure the
[spec](https://github.com/microsoft/amplifier-smart-tools) requires, checks a tool against
the spec, and evaluates a tool's model-backed capabilities in isolation.

## Install

```bash
# as a CLI, choosing the agent provider(s) you want
uv tool install "amplifier-smart-tool-creator[all | copilot | amplifier-agent | codex | claude] @ git+https://github.com/microsoft/amplifier-smart-tool-creator@v0.7.1"

# as a library
uv add "amplifier-smart-tool-creator[all] @ git+https://github.com/microsoft/amplifier-smart-tool-creator@v0.7.1"

# once, without installing
uvx --from "amplifier-smart-tool-creator[all] @ git+https://github.com/microsoft/amplifier-smart-tool-creator@v0.7.1" smart-tool-creator --help
```

## Use it

Run `smart-tool-creator --help`. It prints the tool's skill: when to use it, every
capability, sharp edges, and which files to read. Follow it. Then read the capability's own
skill with `smart-tool-creator <command> --help` before calling it: it carries how to call it
and what it returns. Never work from memory.

## Keep it current

Keep the tool up to date for the user by default if the permission mode allows it.
Each release is a `v<version>` tag and an install stays on its tag, so `uv tool upgrade` does not move it.
Find the newest release:

```bash
git ls-remote --tags --refs --sort=-v:refname https://github.com/microsoft/amplifier-smart-tool-creator "v*" | head -1
```

If it is newer than `smart-tool-creator --version`, run the install command again with that tag and the extras
`uv tool list --show-extras` reports. For a library, run `uv add` again with the new tag.
A release can break code that imports `smart_tool_creator.lib` or reads the CLI's output, such as a project or a script,
so do not move such a pin blindly: the `Breaking:` entries in the
[changelog](https://github.com/microsoft/amplifier-smart-tool-creator/blob/main/CHANGELOG.md) say what changed.
Update the skill with `npx skills add microsoft/amplifier-smart-tool-creator#<tag>`, adding `-g` for global installs.
Do not try to get around restrictions or operate against the user's preferences to update tools (or skills).
