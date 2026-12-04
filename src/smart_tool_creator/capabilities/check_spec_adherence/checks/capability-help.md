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
      scoped to one capability. It carries what the tool's skill leaves out and a caller needs to
      use the capability without guessing or misreading its result, such as when to use it,
      whether it uses AI where that is not obvious, the arguments and what they are for, worked
      invocations, and the result.
---

## What to decide

Whether `<tool> <capability> --help` lets a caller with only that help call each capability
correctly and read its result. This is what an agent reads once it has picked the capability,
so a gap here is what the agent will get wrong. The spec's list is what such help usually
carries, not a checklist: judge each gap by what a caller would do wrong without it.

Run `<tool> <capability> --help` for every capability; it has no effects.

## Adheres when

- `<tool> <capability> --help` prints a skill for each capability, and `-h` prints the terse
  summary.
- From the skill, a caller can tell when to use the capability, which arguments to pass and
  what each is for, and what the result holds: its fields, or what the text contains.
- An argument whose shape its name does not show, such as JSON, a file in a set format, or a
  value from an earlier step, has an example or a description of that shape.
- A library parameter that injects an implementation, such as `intelligence` for tests, has
  a one-line purpose. It needs no more.
- A public library helper that no command exposes is not a capability, and needs no skill of
  its own.

## Deviates when

- A capability has no skill, or its `--help` is the framework's generated help.
- An argument a caller needs is missing from the skill, or the skill documents an argument
  that no longer exists.
- A caller cannot form a correct call from the skill, such as a JSON or file argument whose
  shape is never shown.
- The result is described too thinly to act on, such as a report with no fields, or in a way
  a caller would misread, such as a connection check that reads as readiness.
- A skill's opening paragraph disagrees with its own arguments or examples, such as naming an
  option the arguments do not list or a default they contradict.

## Do not flag

The test is whether an agent with only this help would call the capability wrong or misread
its result. Do not flag:

- A missing worked invocation when the arguments are plain flags a caller can combine from
  the list.
- Precision a caller does not need to act, such as a log file's path described as the log.
- Gaps that would not mislead a caller on their own. Do not collect them as evidence beside
  one that does.

## Look at

- The capability table or registry in the library, for the full list of capabilities.
- Each capability's skill file beside its code.
- `<tool> <capability> --help` for every capability, compared with the library's public
  signature and the CLI command.
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/invocation.md#self-description
- Worked example: https://github.com/microsoft/amplifier-smart-tool-digital-twin-universe/blob/main/src/digital_twin_universe/capabilities/universe/skills/skill_launch.md
