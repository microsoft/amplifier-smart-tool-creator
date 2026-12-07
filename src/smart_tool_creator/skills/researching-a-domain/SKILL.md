---
name: researching-a-domain
description: >-
  Find what should shape a smart tool before it is designed: past sessions where the work was
  done, the skills or harness that hold the expertise today, other tools that do part of the
  work, and anything the caller names. Use when turning expertise into a smart tool or
  extending one, before designing it.
---

Find out how this work is done today and why, from what exists rather than from memory. When
the host has sub-agents, follow this skill in one; it gives back the findings.

## Where to look

- Past sessions where this work was done, when the host keeps them. Search them the way the
  host does, with its own tools or commands.
- The skills, bundles, or harness that hold the expertise today.
- Other tools that do this work or a part of it: command line tools, libraries, MCP servers,
  and smart tools in the [catalog](https://microsoft.github.io/amplifier-smart-tools-catalog/).
  For each, what it does well, what it leaves to its caller, and whether the new tool can call
  it instead of doing the work again.
- Repositories, documents, and anything the caller names.

## Session stores

- Search before reading: find the sessions and the lines that matter, then read around them.
- Never read a whole session file. One line can be larger than a model's context.
- Never copy secrets or personal data into a finding.

## What a finding says

A finding says what happened and why. It does not say what the tool must do. The order of steps
in a session is how one agent did the work once, and a correction is one case. Find the reason
behind each, in the session, the skill, or the document around it, and give it with the
finding; when no reason can be found, say so. The reason is what a design can use.

Each finding says where it came from: a session and the line in it, a file and line, or a URL.

## The findings

- What people asked for, in their words, and what made a result good.
- The ways the work went. Several, when it went differently each time.
- Operations that gave the same answer every time, such as listing, converting, or launching.
- Where judgment was used, and what it depended on.
- What went wrong and what was corrected, with the reason. Mark a fix that worked around a
  limit of the model at that time as one.
- What the work needed: tools, credentials, platforms.
- Other tools: what each does, and what it leaves out.
- What could not be found or read.

## Next

Design the tool from the findings: `smart-tool-creator designing-a-smart-tool-skill`.
