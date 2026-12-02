---
order: 7
title: Gets better as models get better
practice: >-
  The smart capabilities leave room for a better model or harness to do more, without the tool
  being rewritten.
why: >-
  Models and agent harnesses improve every few months. A generic harness, an agent with tools,
  skills, MCP servers, and a goal, gets better with them for free; scaffolding that hard-codes
  today's model limits has to be refactored before it can.
skip_when: >-
  Skip it when the fixed structure is what makes results safe, reproducible, or comparable.
---

## What to decide

Whether the structure around each smart capability is so restrictive that a better model or
harness could not do more without the tool being rewritten. The question is not whether the
tool has fixed steps. Judge each smart capability, then the tool as a whole.

Fixed workflow steps are fine, and sometimes they are the point of the tool: a required
order, a reproducible procedure, a safety gate, results that must be comparable. Do not
discourage them. Look for scaffolding that only exists because of what today's models cannot
do.

## Good when

- The model gets a goal and the context it needs, and plans the open-ended parts itself.
- Code supplies what the model works with: tools, skills, MCP servers, and checks it can run.
- The caller can change the model and the reasoning effort.
- Skills and prompts are files, not strings built up in code.

## Suggest when

- Code splits a task into steps a model could plan itself, and nothing in the task needs that
  split.
- Code parses a model's prose with patterns instead of asking for structured output or
  letting the agent act through tools.
- Turns, steps, or output are capped tightly and no reason is given.
- A decision where judgment is the point is forced into a tiny set of choices.
- One model is hard-wired for a stage, so the caller cannot move it to a better one.

When the status is `suggestion`, name the one restriction with the biggest effect and how to
loosen it, not a list.

## Do not suggest

Structure that has a reason is not a defect here. Do not flag:

- Fixed workflow steps that are the point: a required order, a reproducible procedure, a
  safety gate.
- A schema at the boundary, where a caller needs typed output.
- A measured check whose result is fed back to the model, such as running tests and handing
  the failures back.
- A safety limit on what the model can choose or run, such as allowing only commands taken
  from official documentation.
- A fixed list that makes results comparable between runs, such as a checklist.
- Switching to newer models automatically. Which model is the default belongs to
  `current-models`, and moving to a new one is deliberate.

## Look at

- The code of each smart capability: what the model is given, what it decides, and what code
  decides around it.
- Prompts, skills, and the tools or MCP servers given to the agent.
- The library signatures, for model and reasoning effort parameters.
- Worked example, one agent with a goal, skill directories, and no fixed steps: https://github.com/microsoft/amplifier-smart-tool-reality-check/blob/main/src/reality_check/capabilities/check_software/prompt.md
- Worked example, a safety limit on what the model can run: https://github.com/microsoft/amplifier-smart-tool-digital-twin-universe/blob/main/src/digital_twin_universe/capabilities/install/skills/skill_install.md
