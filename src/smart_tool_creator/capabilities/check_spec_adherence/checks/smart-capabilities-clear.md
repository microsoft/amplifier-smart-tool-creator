---
order: 8
title: It is clear which capabilities use AI
why: >-
  Calls that use AI cost more and can answer differently each time, so callers need to know which
  ones they are making.
reviewer: minor
spec:
  - file: structure.md
    sentence: >-
      Callers should know which features are AI-enabled, and which ones are not based on the context
      and the capability being advertised. If it is genuinely ambiguous, it can be explicitly stated
      which capabilities require AI.
  - file: invocation.md
    sentence: >-
      Based on the documentation and help text of the library and other surfaces, it should be
      clear which functionality is AI-enabled.
---

## What to decide

Whether a caller can tell which capabilities use AI, from the name, the description, or the
help. A model-backed path costs more and may answer differently on a second run, so a caller
deciding what to call needs to know which kind it reaches for. No label is required: an
explicit statement is needed only where the context leaves it ambiguous. Do not demand a
particular word, sentence, or place for it.

## Adheres when

- The capability's name and description make it plain, for instance where the whole tool
  exists to do one job only a model can do.
- The capability list in the tool's skill, the help, or the documentation marks which
  capabilities use AI.
- The help for a capability that uses AI names the provider it runs through, or the
  credentials it needs.
- A capability that mixes code and a model is described as using AI.

## Deviates when

- Nothing distinguishes the paths and the names do not settle it, so a caller cannot tell
  whether a call costs tokens or a metered service.
- The documentation calls one set of capabilities AI-enabled and the code shows another.
- A capability quietly consults a model while presenting itself as deterministic.

## Look at

- `<tool> --help` and `<tool> <capability> --help`; run them.
- The manifest body and each capability's skill.
- The capability table in the library, where one exists, and whether it carries the kind.
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/structure.md#the-ai-capability
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/invocation.md#self-description
- Worked example: https://github.com/microsoft/amplifier-smart-tool-creator/blob/main/src/smart_tool_creator/core/skill.py
