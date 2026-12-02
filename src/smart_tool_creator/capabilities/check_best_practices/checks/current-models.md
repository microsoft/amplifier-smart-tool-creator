---
order: 1
title: Default models are current
reviewer: models-and-sdks
practice: >-
  The models the tool uses by default are the current generation of their family.
why: >-
  Each model generation is usually better and often cheaper than the one before it, so a tool on
  an old default gives worse results than it could, and its users rarely know to change it.
skip_when: >-
  Skip it until you have tested the newer model on your tool's real tasks.
---

## What to decide

Whether each model the tool uses by default is the current release of its family and tier,
and whether the defaults are easy to keep current. This applies to every kind of model the
tool calls: language models, agents, image and audio models, embeddings, and models that run
locally.

What is current changes every few weeks, so never answer from memory. For each vendor whose
model the tool uses, find the vendor's own current model list on the web and read it. Cite
that page and the date you read it in the evidence. When you cannot reach a vendor's own
source, the finding is `unclear`, and the evidence says which source you could not read.

## Where to look first

Start with these. Search only when one fails, follow redirects, and never guess a page's URL.

- OpenAI API models: https://developers.openai.com/api/docs/models.md
- OpenAI Codex models: https://developers.openai.com/codex/models.md
- Anthropic models: https://platform.claude.com/docs/en/models/overview.md
- GitHub Copilot supported models:
  https://docs.github.com/api/article/body?pathname=/en/copilot/reference/ai-models/supported-models
  It is large: search it for the model's display name. Its table cells read "Included" or
  "Not included".
- Other vendors: the `/llms.txt` of their documentation site usually names the models page.

## Good when

- Each default model is the newest release of its family and tier on the vendor's own list.
- The defaults sit in one place in the code, and the caller can override the model.

## Suggest when

- A default model has a newer release in the same family and tier. Name the newer model and
  the page that lists it.
- Defaults are spread over several modules, so changing one leaves others behind.
- The caller has no way to choose another model.

## Do not suggest

- A different family or vendor. This check compares a model with newer releases of its own
  family and tier, not with other vendors.
- A model the tool's documentation says it keeps on purpose, with a reason, such as a
  measured result on that model.
- Automating model updates, or using an alias that moves to a new model by itself. A smart
  tool is tuned and tested on each model it defaults to, so moving to a new model is a
  deliberate change. The suggestion is "test on <model> and make it the default", not "track
  the latest".
- Model ids written in help, skills, docs, or examples. Naming the model a tool was tested on
  is useful to its reader.

## Look at

- Where the default models are defined, and every place that reads or prints them.
- Each vendor's own current model list on the web, with the date you read it.
- Worked example, defaults in one place with an override: https://github.com/microsoft/amplifier-smart-tool-creator/blob/main/src/smart_tool_creator/schemas.py
