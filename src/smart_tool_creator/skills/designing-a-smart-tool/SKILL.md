---
name: designing-a-smart-tool
description: >-
  Design a smart tool, or new capabilities for one, from research findings and the reference
  smart tools: what it is for, its language, its capabilities and which are deterministic or
  model-backed, and what each model-backed capability's agent is given, with the questions
  that would change it. Use after researching a domain and before building.
---

Design from the findings and from smart tools that exist. When the host has sub-agents, follow
this skill in one; it gives back the design and its questions, and the main agent asks the user.

## Read smart tools first

Read them rather than recall them:

- The spec's [reference tools](https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/examples.md),
  which say what each one is an example of.
- Any smart tool the caller names.

Take from them how they are architected:

- How the library holds every capability, and how the CLI and other surfaces sit over it.
- How the capabilities are divided, and where the line between deterministic and model-backed
  falls.
- How a model-backed capability reaches a model, and what its agent is given.
- How long runs, state, and artifacts are handled.

When a tool already does part of the work, the design calls it, as reality-check calls
digital-twin-universe.

## Use the findings

A model-backed capability gets a goal, the context it needs, and tools, skills, and checks it
can run. A correction from a session is a reason for better context, a skill, or a check. It
becomes a fixed step in code or a rule in a prompt only when the order or the limit is the
point: safety, a reproducible procedure, results that must be comparable. This is the
`scales-with-models` practice that `smart-tool-creator check-best-practices` reviews.

## The design

- What the tool is for and what it is not for. This becomes the manifest description, and
  `docs/00-vision.md` in a tool scaffolded by `init`.
- The language.
- The capabilities: name, deterministic or model-backed and why, what each takes and returns.
- What the agent of each model-backed capability is given.
- Requirements and platforms.
- State and artifacts.
- For a tool scaffolded by `init`, the `init` options: agent providers, `--skill`, `--mcp-app`.
- Real requests to evaluate against.
- Assumptions and questions.

## Questions

- Finish the design first. Questions come with a design, never in place of one.
- Each question carries the answer the design assumed, and what a different answer would
  change.
- A request for more material is a question of the same kind.
- Ask only when the answer changes the capability list, the line between deterministic and
  model-backed, or what the tool is for, and it cannot be found by reading. Everything below
  that bar is an assumption, listed in the design.
- One list, most important first, asked once. With no answer, the work continues on the design
  as it is.

## Next

`smart-tool-creator init` scaffolds a new Python tool managed by uv, with the design's `init`
options; `smart-tool-creator init --help` says how, and when to add an MCP App. A new tool in
another language is laid out as the spec's
[structure](https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/structure.md)
describes and held to `smart-tool-creator check-conformance`. A tool that exists skips this.
Then build each capability: `smart-tool-creator building-capabilities-skill`.
