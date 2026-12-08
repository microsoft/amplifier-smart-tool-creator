---
smart_tool_format: 1
name: smart-tool-creator
version: 0.7.3
description: >
  Creates, validates, and evaluates smart tools that follow the Amplifier Smart Tool
  Spec. Use when you want to build a smart tool from domain expertise or extend one, check
  that an existing one conforms to the spec, or measure how well its smart capabilities work.
use_cases:
  - Research, design, and build a smart tool from domain expertise, or extend one
  - Scaffold a new smart tool that is ready to push and conforms to the spec
  - Check an existing smart tool against the spec and its conformance kit
  - Build and run evaluations for a smart tool's model-backed capabilities
platforms:
  - linux
  - macos
  - windows
requires:
  - name: uv
    purpose: >
      Installs the tool, runs its checks, and runs the conformance kit; every capability
      needs it.
    install: https://docs.astral.sh/uv/
  - name: git
    purpose: >
      Installs the tool from its repository. init, which the agent of build-smart-tool runs,
      clones the new tool's references and makes its first commit, with user.name and
      user.email set.
    install: https://git-scm.com/
  - name: prek
    purpose: >
      The agent of build-smart-tool runs the built tool's lint and format checks with it.
      Without it those checks are skipped.
    optional: true
    install: https://github.com/j178/prek
  - name: pnpm
    purpose: >
      Builds the MCP App of a tool scaffolded by init --mcp-app, with Node 22 or newer.
      Needed only for --mcp-app.
    optional: true
    install: https://pnpm.io/installation
  - name: gh
    purpose: >
      Generates the token that signs in to GitHub Copilot, for the copilot agent provider.
      Without it, the model-backed capabilities cannot authenticate through copilot.
    optional: true
    install: https://cli.github.com/
  - name: github-copilot-subscription
    purpose: >
      A Copilot subscription on the account signed in to gh powers the model-backed
      capabilities, for the copilot agent provider.
    optional: true
    install: https://github.com/github/copilot-cli#prerequisites
  - name: amplifier-agent-provider-credentials
    purpose: >
      The credentials of the model provider the amplifier-agent agent provider calls, for
      instance OPENAI_API_KEY for its default model. Without them, the model-backed
      capabilities cannot run through amplifier-agent. See the full list of options at the install link.
    optional: true
    install: https://github.com/microsoft/amplifier-agent/blob/main/docs/providers.md
  - name: codex-sign-in
    purpose: >
      The Codex CLI signed in with ChatGPT or an API key, for the codex agent provider.
      Without it, the model-backed capabilities cannot run through codex.
    optional: true
    install: https://developers.openai.com/codex/auth
  - name: claude-credentials
    purpose: >
      ANTHROPIC_API_KEY, or a cloud provider's credentials, for the claude agent provider.
      Without them, the model-backed capabilities cannot run through claude.
    optional: true
    install: https://code.claude.com/docs/en/agent-sdk/quickstart
---

A smart tool for building smart tools. It scaffolds the structure the
[spec](https://github.com/microsoft/amplifier-smart-tools) requires, checks a tool against
the spec, and evaluates the tool's model-backed capabilities in isolation.

**The library is the tool.** `smart_tool_creator.lib` holds every capability. The CLI is a
thin wrapper over it, so anything you can do from the shell you can also do from Python.

## When to reach for it

- You have domain expertise in a harness, a bundle, or a set of skills and want to share it
  as a standalone tool that any agent can call.
- You built a smart tool and want to know whether it conforms to the spec before publishing it.
- You want evidence that a smart tool's model-backed capabilities work, independent of the
  harness that calls it.

Not for:

- Generating a general-purpose project, or as a template engine.
- Hosting or distributing smart tools; that is the catalog's job.
- Making a smart tool discoverable inside a host like Copilot or Claude Code; the catalog's
  skill does that.

## From expertise to a built tool

There are two ways. A caller with a coding agent builds the tool itself, following the skill
each `*-skill` command prints:

1. `researching-a-domain-skill`
2. `designing-a-smart-tool-skill`
3. `init`, for a new Python tool
4. `building-capabilities-skill`, for each capability. Build each in a sub-agent when the host
   has them, and the capabilities that do not depend on each other at the same time.
5. `review-smart-tool`

A caller without a coding agent, or one that wants it done in one call, runs
`build-smart-tool`: one agent has the same skills, for a new tool, one built in place in a
directory of existing files, or to extend one. A build takes much longer than a review and can
be detached; `read-build-activity`, `steer-build`, `cancel-build`, `list-builds`, and
`read-build` follow it. Each command's `--help` says how to call it.

## Before writing code

Every capability has its own skill. Read `smart-tool-creator <command> --help` before calling
it: it carries how to call it and what it returns. Do not fill gaps from
memory. The library source beside this file, `lib.py`, carries the signatures. The
repository's `docs/01-library.md` and `docs/02-cli.md` carry the rest.

`smart-tool-creator init --help` also says when a tool should get an MCP App, a view for a
person, and how to add one to a tool that exists.

To check a smart tool, run `review-smart-tool`: the conformance kit first, then the spec
adherence review and the best practices review. Use `check-conformance`,
`check-spec-adherence`, or `check-best-practices` when only one of them is wanted. The
reviews are model-backed, take minutes, and never change the tool. `review-smart-tool` saves
each review under the per-user state directory, so a later run can confirm its fixes;
`smart-tool-creator review-smart-tool --help` says where.

## Prerequisites

Deterministic capabilities need only `uv`. Model-backed capabilities run through an agent
provider, picked with `--agent-provider`, or the first installed of `copilot`,
`amplifier-agent`, `codex`, and `claude` when omitted. Each is an extra of the package of the
same name, and `[all]` brings every one; signing in alone does not install it:

- `copilot`: GitHub Copilot, signed in as the GitHub CLI's user. `gh` must be installed and
  `gh auth login` completed with an account that has a Copilot subscription.
- `amplifier-agent`: [Amplifier Agent](https://github.com/microsoft/amplifier-agent), calling
  the model provider named in `--model <provider>/<model>` with that provider's credentials,
  for instance `OPENAI_API_KEY` for the default `openai/...` models. See its
  [providers](https://github.com/microsoft/amplifier-agent/blob/main/docs/providers.md).
- `codex`: [OpenAI Codex](https://github.com/openai/codex), with the user's Codex configuration.
  The Codex CLI must be signed in with ChatGPT or an API key, see
  [authentication](https://developers.openai.com/codex/auth).
- `claude`: the [Claude Agent SDK](https://github.com/anthropics/claude-agent-sdk-python), with the
  user's Claude Code settings. Needs `ANTHROPIC_API_KEY`, or Amazon Bedrock, Claude Platform on AWS,
  Google Cloud's Agent Platform, or Microsoft Foundry credentials, see
  [authentication](https://code.claude.com/docs/en/agent-sdk/quickstart).

`smart-tool-creator list-intelligence-models` lists the models of the installed agent providers.

Runs on Linux, macOS, and Windows.

## Straight and smart paths

Deterministic capabilities run with no provider configured. 
Model-backed capabilities go through GitHub Copilot, Amplifier Agent, Codex, or Claude. 
A model-backed capability with nothing configured fails immediately.

## Output and failure contract

Results go to stdout, diagnostics to stderr. A failure prints a message naming what went
wrong and how to fix it, and exits non-zero: 1 for a failure the tool can name, 2 for a bad
invocation. From the library, the same failure raises `SmartToolCreatorError` carrying a stable
`code`, the `message`, and the `remedy`. Never treat an empty result as success.

## Choosing a surface

Import the library from Python. Shell out to the CLI from anything that cannot import Python
in-process: a shell script, a CI job, or an agent that can run commands but not load a Python
object. Both reach the same capabilities. The model-backed library functions are `async def`.

To chain capabilities, here or with other smart tools, write a script against the libraries
and pass return values between calls. The CLI's text output is for reading, not for parsing.
