---
order: 9
title: AI features fail clearly when not set up
why: >-
  A caller is never handed a weaker answer without being told, and learns exactly what to set up.
reviewer: minor
spec:
  - file: invocation.md
    sentence: >-
      **A smart path with no provider configured** fails saying exactly that, and says what to
      configure. It does not fall back to a degraded deterministic answer, because a caller that
      asked for the smart path and got a lesser result without being told has been misled about
      what it received.
  - file: structure.md
    sentence: >-
      A caller that only wants the deterministic capabilities never has to supply model
      credentials, and the tool must not refuse to load without them.
---

## What to decide

Whether a smart path run with nothing configured fails, names what to configure, and never
returns a deterministic answer in its place. A lesser result handed back as though it were
the real one is worse than a failure, because the caller cannot tell it happened.

## Adheres when

- The provider setup raises an error that names the missing provider, credential, or sign-in,
  and the command or documentation that supplies it.
- The failure comes before tokens or time are spent, in a preflight the capability runs
  first.
- The deterministic capabilities of the same tool still run with nothing configured.
- A backend leaves its credentials to a cloud SDK that fails loudly, with a clear message
  naming what is missing, on the first call. That counts as configured or failing. A preflight
  weaker than another backend's is not a deviation unless a degraded answer comes back.

## Deviates when

- A missing provider produces an empty result, a `None`, or a stub answer a caller cannot
  tell from a real one.
- The capability falls back to a template, a cached answer, or a deterministic approximation.
- The error says only that something failed, with no word on what to configure.
- The tool refuses to load, or a deterministic capability refuses to run, without a provider.

## Look at

- Where the model provider is set up, and its preflight.
- Each smart capability's entry point: where the preflight runs, and what happens when it
  raises.
- Fallbacks: error handlers around the model call, branches taken when no provider is set,
  default answers.
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/invocation.md#failure
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/structure.md#the-ai-capability
- Worked example: https://github.com/microsoft/amplifier-smart-tool-creator/blob/main/src/smart_tool_creator/intelligence/interface.py
