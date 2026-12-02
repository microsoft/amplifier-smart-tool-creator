---
order: 3
title: Works on Windows, macOS, and Linux
practice: >-
  The tool can be installed and used on Windows, macOS, and Linux.
why: >-
  An agent and its user can be on any of the three, and a tool that installs on only some of them
  is out of reach for everyone else.
skip_when: >-
  Skip it when the tool exists to drive something that only runs on one system.
---

## What to decide

Whether the tool reaches users on all three operating systems, as its manifest and its
install instructions present it. Read the manifest's `platforms` and the install
instructions: the README, the tool's skill, any shipped Agent Skill, and install scripts. Do
not read the code for platform-specific calls; this check is about what a user meets when
they install the tool.

Whether `platforms` is true is a rule of the spec, judged elsewhere. Here, judge only reach.

## Good when

- `platforms` lists Windows, macOS, and Linux.
- The install route works on each: a cross-platform installer or package manager, or one
  route per platform, each documented.

## Suggest when

- An operating system is missing from `platforms`. Say what stands in the way, where the
  instructions show it.
- An install route works only on some systems, such as a shell script with no route for
  Windows, or a step that needs a tool one system lacks, and no other route is documented.
- A prerequisite the instructions name exists on only one or two of the systems.

## Do not suggest

- Support for a system the tool cannot work on by its nature, where its documentation says
  why.
- Install command syntax. `user-facing-area` judges it.

## Look at

- The manifest's `platforms`.
- `README.md`, the tool's `--help`, any `skills/<name>/SKILL.md`, and install scripts.
- Worked example, three platforms and one install route for all: https://github.com/microsoft/amplifier-smart-tool-reality-check/blob/main/src/reality_check/SMART_TOOL.md
