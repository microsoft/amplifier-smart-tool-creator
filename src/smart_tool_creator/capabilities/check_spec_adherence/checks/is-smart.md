---
order: 2
title: At least one capability uses AI
why: >-
  A smart tool earns its place by doing something written rules cannot, which is why a caller
  reaches for it over a plain script.
spec:
  - file: structure.md
    sentence: >-
      A smart tool has to do something genuinely powered by a model. If every path through it is
      deterministic code, it is a tool, and that is fine, but it is not a smart tool.
  - file: structure.md
    sentence: >-
      A model here is anything that learned its behavior instead of having it written out: an
      agent, a language model, a decision model, a hosted smart service, an image or audio model,
      a model that runs locally, or a classifier as small as a logistic regression.
---

## What to decide

Whether at least one capability gets its result from learned intelligence, not from
hand-written rules. The model earns its place when it does judgment, language, perception,
prediction, or open-ended work whose output is not a function the code already wrote down.
One such capability is enough; the rest of the tool may be deterministic.

"Model" is broad. Do not ask for a language model in particular, and do not judge which
model or SDK the tool uses.

## Adheres when

- A capability runs an agent through any agent SDK, and the agent's work or answer is the
  result.
- A capability calls a language model, a decision model, a hosted smart service, an image or
  audio model, a model that runs locally, or a trained classifier, and its output shapes the
  result.
- The model call is real: it runs through the tool's provider interface or the model's own
  client, not through a stub that ships as the only path.

## Deviates when

- Every path through the tool is hand-written code and no capability reaches a model.
- The only model call fills a template the code already decided, so string formatting could
  replace it without changing the result.
- The model is called but its output is discarded, or only picks among branches the code
  could have picked itself.

## Look at

- The library's public entry point, and the capability table or registry where there is one,
  for which capabilities claim to use AI.
- The code of each such capability: what it sends to the model, and what it does with the
  answer.
- Where the model provider or model client is set up.
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/structure.md#the-ai-capability
- Worked example, one agent with a goal and its result as the answer: https://github.com/microsoft/amplifier-smart-tool-reality-check/blob/main/src/reality_check/capabilities/check_software/check.py
- Worked example, reviewers whose judgment is the result: https://github.com/microsoft/amplifier-smart-tool-creator/blob/main/src/smart_tool_creator/capabilities/check_spec_adherence/capability.py
