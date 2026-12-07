---
name: building-capabilities
description: >-
  Build one capability, deterministic or model-backed, in a smart tool in any language: its
  library code, its thin CLI command, its help, tests, and documents, held to the tool's own
  checks. Use for each capability of a design once the tool exists, or to add a capability to
  a tool.
---

Build one capability in the tool, complete. When the host has sub-agents, build each capability
in one, and build the capabilities that do not depend on each other at the same time, one
sub-agent each. A sub-agent gives back the report at the end of this skill.

## Read the tool first

Where things go, which commands check them, and the language's conventions come from the tool
itself: its `AGENTS.md`, its contributing or development document, and an existing capability
to copy the shape of. Read the spec and the SDKs the tool uses, in its `reference/` folder when
it has one, rather than recalling them.

## Definition of done

Every capability:

- lives in the library and is reachable from its public entry point. The CLI command, and any
  other surface, is a thin wrapper: argument parsing and I/O, then a call into the library.
- has its own help, `<tool> <capability> --help`, which comes from the library: what a caller
  needs to call it correctly and read its result, and no more. What it does and when to use
  it, its arguments and what they are for, what it returns, and how it fails. Show the shape
  of an argument its name does not show, such as JSON or a file in a set format. Add a worked
  invocation only where the arguments alone would leave a caller guessing.
- fails naming what went wrong and how to fix it. The caller is usually an agent.
- has tests that pass with no model provider configured.
- is in the tool's documents, and in its manifest when it changes what the tool requires.

A deterministic capability runs with no model provider configured or installed, and takes no
model.

A model-backed capability says it is model-backed in its help. With no model provider
configured, it fails at once and names what to configure. It never falls back to a
deterministic answer.

## Reaching a model

How a model-backed capability reaches a model is a choice. Follow what the tool already does;
otherwise pick from these:

- An agent SDK, such as the Microsoft Copilot SDK, Amplifier Agent, the OpenAI Codex SDK, or the
  Claude Agent SDK, when the work needs an agent that reads files, runs commands, or uses tools
  and skills.
- A model API directly, when the work is one call, or needs a kind of model an agent does not
  give, such as image or speech.
- An interface in front of them, with one implementation per provider, when the capability
  should run on more than one provider, the caller should pick the provider and model, and
  tests should run on a fake. A tool scaffolded by `smart-tool-creator init` has one in its
  `intelligence` package, and
  [this tool's own](https://github.com/microsoft/amplifier-smart-tool-creator/blob/main/src/smart_tool_creator/intelligence/interface.py)
  is a worked example. Going straight to one SDK is fine when the capability depends on what
  only that provider has.

Whichever it is, let the caller change the model and the reasoning effort where the provider
has them. This is the `scales-with-models` practice that
`smart-tool-creator check-best-practices` reviews.

## Models

Never write a model name from memory. The names you remember are older than the ones the
account can use, and they are wrong even when they look familiar. List what the signed-in
account can use through the SDK's or provider's own listing call, and choose from that list.
Find that call in the SDK's source or docs rather than recalling it.

## Constraints

- Stay inside the tool's repository. Write nothing outside it.
- Never modify `AGENTS.md`.
- Do not commit anything. Whoever asked for the capability owns git here.
- Follow the style of the code already in this repository instead of introducing your own.
- Keep prompts and skills in files, not in strings built up in code.

## Verify

Run the tool's own checks, as its documents describe them, and the conformance kit:
`smart-tool-creator check-conformance --directory <tool>`. Fix what they report and rerun them
until they pass.

## Report

Finish with a plain-text report: the capability's name, the files you added or changed, the
exact command to try it, and any caveats the caller should know. No JSON.

## Next

When every capability is built, review the tool:
`smart-tool-creator review-smart-tool --directory <tool>`.
