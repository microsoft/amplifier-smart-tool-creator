`list-intelligence-models` lists the models the model-backed capabilities run on for the
installed agent providers, with their reasoning efforts and the default. It needs no sign-in,
so use it to pick a model before calling a model-backed capability.

```bash
smart-tool-creator list-intelligence-models
```

```python
from smart_tool_creator.lib import list_intelligence_models

models = list_intelligence_models()
[(model.agent_provider, model.id, model.reasoning_efforts) for model in models.models], models.default
```

## Arguments

None.

## Result

JSON with `models`, each with `agent_provider`, `id` (pass it as the model), `label`,
`reasoning_efforts` (pass one as the reasoning effort), and `vision` (whether it can be shown
images), and `default`, the `agent_provider`, `model`, and `reasoning_effort` a model-backed
capability runs with when given none. With no agent provider installed, `models` is empty and
`default` names the first agent provider in order. The reviews, `check-spec-adherence`,
`check-best-practices`, and `review-smart-tool`, have a default model of their own, which their
skills name.

{% assign example = intelligence_models.first -%}
Abridged to one model:

```json
{
  "models": [
    {
      "agent_provider": "{{ example.agent_provider }}",
      "id": "{{ example.id }}",
      "label": "{{ example.label }}",
      "reasoning_efforts": [{% for effort in example.reasoning_efforts %}"{{ effort }}"{% unless forloop.last %}, {% endunless %}{% endfor %}],
      "vision": {% if example.vision %}true{% else %}false{% endif %}
    }
  ],
  "default": {
    "agent_provider": "{{ example.agent_provider }}",
    "model": "{{ default_intelligence_models[example.agent_provider] }}",
    "reasoning_effort": "{{ default_intelligence_reasoning_effort }}"
  }
}
```
