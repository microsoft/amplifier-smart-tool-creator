---
order: 7
title: Every capability explains how to call it
why: >-
  An agent can call each capability correctly from its help alone, without reading the source or
  guessing at arguments.
reviewer: minor
spec:
  - file: invocation.md
    sentence: >-
      The CLI renders what the library exposes, at two levels of detail for two different readers.
      The split holds at every scope: on the tool, and on each capability.
  - file: invocation.md
    sentence: >-
      That is the capability's skill, required for every capability: the same shape as the tool's,
      scoped to one capability, and carrying what the tool's skill leaves out: when to use it,
      whether it uses AI where that is not obvious, every argument and what it is for, a worked
      invocation, and the result.
---

## What to decide

Whether `<tool> <capability> --help` answers for every capability with what an agent needs
to call it correctly: when to use it, every argument and what it is for, a worked
invocation, and the result. This is what an agent reads once it has picked the capability,
so an omission here is what the agent will get wrong. Check every capability, not a sample.

Run `<tool> <capability> --help` for each; it has no effects.

## Adheres when

- `<tool> <capability> --help` prints a skill for each capability, and `-h` prints the terse
  summary.
- Each skill says when to use the capability, lists every argument the library and the CLI
  accept with what it is for, shows at least one invocation in the shape a caller would type
  or write, and describes the result: its fields, or what the text contains.
- A capability that only prints documentation, such as a command that prints a skill or a
  guide, has no worked invocation. That is fine.
- A library parameter that injects an implementation, such as `intelligence` for tests, has
  a one-line purpose. It needs no more.
- A public library helper that no command exposes is not a capability, and needs no skill of
  its own.

## Deviates when

- A capability has no skill, or its `--help` is the framework's generated help.
- An argument the CLI or the library accepts is missing from the skill, or the skill
  documents an argument that no longer exists.
- The result section says only that it returns a report, with no fields or content.
- There is no worked invocation for a capability that does work.
- A skill's opening paragraph disagrees with its own arguments or its worked invocation,
  such as naming an option the arguments do not list or a default they contradict.

## Do not flag

The test is whether an agent with only this help would call the capability wrong or misread
its result. Do not flag precision it does not need to act, such as a log file's path
described as the log.

## Look at

- The capability table or registry in the library, for the full list of capabilities.
- Each capability's skill file beside its code.
- `<tool> <capability> --help` for every capability, compared with the library's public
  signature and the CLI command.
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/invocation.md#self-description
- Worked example: https://github.com/microsoft/amplifier-smart-tool-digital-twin-universe/blob/main/src/digital_twin_universe/capabilities/universe/skills/skill_launch.md
