---
order: 10
title: The tool says what it is for
why: >-
  People and agents choosing among tools can tell quickly whether this one fits their job and runs
  on their machine.
reviewer: minor
spec:
  - file: manifest.md
    sentence: >-
      Every smart tool carries a manifest: a single file, shipped with the tool, that says what
      the tool is, what it is for, and what it needs in order to run. It is how a caller decides
      whether this is the right tool before invoking anything, and it is what catalogs and
      registries consume.
  - file: manifest.md
    sentence: >-
      The manifest answers "is this the tool for my job, and can I run it here?" It does not answer
      "how do I call it."
  - file: manifest.md
    sentence: >-
      **`description`** says what the tool does and when to reach for it, in that order. It is
      read by users scanning a registry and by agents deciding whether to route work here, so it
      should carry the words someone would actually use when they need this tool.
  - file: manifest.md
    sentence: >-
      **`use_cases`** are the concrete jobs the tool is for. These are selection aids, not a
      capability list, and they should read like things a person wants, not like functions the
      tool exposes.
  - file: manifest.md
    sentence: >-
      **`platforms`** is the set of operating systems the tool actually works on. Not the ones it
      theoretically compiles for.
  - file: manifest.md
    sentence: >-
      **`requires`** declares what must exist in the environment before the tool can run.
  - file: manifest.md
    sentence: >-
      Everything below the frontmatter is the skill: guidance written for an agent that has
      decided to use the tool and now needs to drive it well.
  - file: invocation.md
    sentence: >-
      It says what an agent would otherwise get wrong: when to reach
      for the tool and when not, the prerequisites and setup a capability needs before it runs,
      worked invocations, sharp edges, where to read more. Whoever reads it already has the tool
      installed, so it need not say how to install the tool itself. The Agent Skills ceiling of
      500 lines applies.
  - file: invocation.md
    sentence: >-
      The skill carries the manifest's name and description, the install and upgrade commands,
      and the instruction to run `--help` and follow it. Nothing more.
---

## What to decide

Whether the tool says what it is for, at each of the three places a reader meets it first.
Three named parts, one finding.

**What the manifest is for.** Judge the manifest for its use, so first know what that use is:

- It is read before anyone installs or calls the tool. A catalog, a registry, or an agent
  choosing among tools reads it to answer "is this the tool for my job, and can I run it
  here?" It does not say how to call the tool.
- The library, the CLI, and every other surface read the same file, so they agree on the
  tool's name, version, and needs.
- So `description` says what the tool does and when to reach for it, in a way a stranger
  understands. `use_cases` read like things a person wants. `platforms` and `requires` are
  true, because a caller decides from them whether the tool runs on its machine.

**The parts.**

- *Manifest*: the manifest's frontmatter, judged for that use.
- *Tool `--help`*: the manifest body as `<tool> --help` renders it. When to use the tool and
  when not, the prerequisites and setup a capability needs before it runs (credentials,
  services, external programs), how to start, sharp edges, where to read more, under 500
  lines. Whoever reads it already has the tool installed, so it need not say how to install
  the tool itself.
- *Agent Skill*: `skills/<name>/SKILL.md`, only when the tool ships one. It exists to
  connect agents that have no built-in smart tool support, and it is thin: the name, the
  description, the install and upgrade commands, and "run `--help` and follow it". When the
  tool ships none, say so in the evidence and judge the other two parts.

## Adheres when

- *Manifest*: the description says what the tool does, then when to reach for it, with the
  words someone would use when they need it.
- *Manifest*: every job the description and the use cases name is something a capability
  does.
- *Manifest*: the use cases read like outcomes a person wants.
- *Manifest*: each listed platform has an install route that works there, and each entry in
  `requires` is something the tool needs on some path.
- *Tool `--help`*: there is a part on when to reach for the tool and one on when not to:
  the jobs it is the wrong choice for, or its non-goals.
- *Tool `--help`*: the prerequisites and setup a capability needs are named: credentials to
  set, services to start, external programs to have. There is a worked invocation, or a
  pointer to the capability skills that carry them.
- *Tool `--help`*: it leaves out the tool's own install and upgrade commands. Those belong in
  the Agent Skill, and in the README.
- *Agent Skill*: Agent Skills frontmatter (`name`, `description`, and optionally `license`
  and `metadata`), trigger words in the description, and a sentence that restates the
  description are part of the name and description, not excess.

## Deviates when

- *Manifest*: the description or a use case promises something no capability does.
- *Manifest*: the description says only what the tool is, never when to reach for it.
- *Manifest*: the use cases are a capability list, one per function, named after it.
- *Manifest*: a listed platform has no install route that works there, or a capability
  fails without something `requires` does not list.
- *Tool `--help`*: it says when to reach for the tool but never when not to.
- *Tool `--help`*: a prerequisite or setup step a capability needs is missing, so an agent
  that has the tool installed cannot get from reading to running. A missing install command
  for the tool itself is not a deviation.
- *Tool `--help`*: it is over 500 lines rendered.
- *Agent Skill*: it carries capability detail (arguments, per-capability invocations, result
  shapes), a capability list, or defaults copied from the code: things that go stale when
  the tool changes and that `--help` already says.
- *Agent Skill*: the install or upgrade commands are missing.

## Do not flag

The test is whether a reader can decide that the tool fits the job and runs on their
machine, and get from installed to running. Do not flag detail that the next place they meet
it already gives them: an install step, its error, or a capability's own help. The system
libraries a browser needs on some Linux machines, named by the install step that needs them,
are such detail.

## Look at

- The manifest, which the descriptor at the distribution root names: the frontmatter, then
  the body.
- `<tool> --help`; run it and count the lines.
- The capability table or registry, and each capability's skill, to confirm a promised job is
  done.
- `README.md`, install scripts, and CI, for the install route on each listed platform. Do
  not judge install command syntax; the best practices check `user-facing-area` covers it.
- `skills/<name>/SKILL.md`, when present, beside the rendered `--help` it would duplicate.
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/manifest.md#selection-not-operation
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/manifest.md#the-frontmatter
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/manifest.md#the-body
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/invocation.md#self-description
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/invocation.md#shipping-an-agent-skill-alongside
- Worked example, a manifest that says what and when, and a body that says when not: https://github.com/microsoft/amplifier-smart-tool-reality-check/blob/main/src/reality_check/SMART_TOOL.md
- Worked example, a manifest: https://github.com/microsoft/amplifier-smart-tool-digital-twin-universe/blob/main/src/digital_twin_universe/SMART_TOOL.md
- Worked example, a thin Agent Skill: https://github.com/microsoft/amplifier-smart-tool-creator/blob/main/skills/smart-tool-creator/SKILL.md
- The Agent Skills format: https://agentskills.io/specification
