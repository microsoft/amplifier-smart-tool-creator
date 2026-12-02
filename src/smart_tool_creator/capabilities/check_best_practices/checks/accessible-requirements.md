---
order: 5
title: New users can meet the requirements
practice: >-
  A new user can meet the tool's requirements, or has a second route when one requirement is out
  of reach.
why: >-
  Every requirement a user cannot meet is a user the tool loses. A second route, or making a
  heavy part optional, keeps them.
skip_when: >-
  Skip it when the hard requirement is what the tool is for, or when every expected user already
  has it.
---

## What to decide

Whether the prerequisites in the manifest's `requires` and in the install instructions are
within reach of most new users, and whether each hard one has an alternative. Judge the
requirements of the smart capabilities as well as the rest: a single paid subscription is as
much a barrier as a missing system package.

## Good when

- The smart capabilities run through several interchangeable providers behind one interface,
  and the user picks the one they have.
- A paid service can be reached with an API key or a subscription, whichever the user has and the terms of service permit its use.
- Heavy parts, such as a virtual machine, a container runtime, or a large model download, are
  optional, and the tool says what works without them.

## Suggest when

- The smart capabilities run through one provider only, so a user without it cannot use them.
- A subscription or a private API is the only way in, with no alternative.
- A heavy or single-platform dependency is required where it could be optional for some
  capabilities.
- A dependency is hard or flaky to install (it needs a compiler toolchain, a large native
  download, admin rights, one system package manager, or a GPU or driver), or does not work
  on all of Windows, macOS, and Linux, where it could be optional, replaced, or given a
  fallback.

## Do not suggest

- An alternative for a requirement that is the point of the tool, however hard it is to
  install. A tool that stands up container environments needs a container runtime; that is
  what it is for.
- Dropping a requirement the tool's documentation explains it cannot work without.
- Install command syntax. `user-facing-area` judges it.

## Look at

- The manifest's `requires`, with each entry's `purpose` and `optional`.
- The install instructions and prerequisites in `README.md` and the tool's `--help`.
- Where the smart capabilities choose their provider.
- Worked example, four providers behind one interface: https://github.com/microsoft/amplifier-smart-tool-creator/blob/main/src/smart_tool_creator/intelligence/interface.py
- Worked example, a requirement that is the point of the tool: https://github.com/microsoft/amplifier-smart-tool-digital-twin-universe/blob/main/src/digital_twin_universe/SMART_TOOL.md
