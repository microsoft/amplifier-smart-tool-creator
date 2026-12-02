---
order: 4
title: Version requirements are no stricter than needed
practice: >-
  The library asks for the lowest runtime and dependency versions that work, so other projects can
  take it in.
why: >-
  A smart tool is a library first. A floor set to the newest release, or a tight cap, forces a
  project that wants the tool to upgrade or downgrade its own dependencies, and often stops it.
skip_when: >-
  Skip it when a floor or cap guards against a known problem, and the reason is written next to
  it.
---

## What to decide

Whether the version ranges the tool's package declares let it fit into other projects: floors
no newer than needed, and caps no tighter than needed. This check looks at the bottom of each
range, and at caps. Whether the top admits the latest release belongs to `current-sdks`.

Use the dates releases were published, from the package registry, to judge how new a floor
is. Cite where you read them.

## Good when

- No floor requires a release newer than about 3 to 6 months, unless a reason is given.
- Caps sit at the next major version, which for a package not yet at 1.0 means below 1.0.
- The policy for floors and caps is written down.
- The floors are tested, for instance by a CI job that installs the lowest versions allowed.

## Suggest when

- A floor is set to the newest release, or to one only weeks old, with no reason given.
- A cap sits at the next minor, or below the next major, with no known break behind it.
- The runtime version has an upper cap, which blocks the next runtime release for every
  project that installs the tool.
- No policy is written down, or the floors are never tested.

## Do not suggest

- Lowering a floor that a security fix needs.
- Lowering the floor of an AI or agent SDK. These move fast, and a tool often needs a recent
  release for the models and features it uses.
- Lowering a floor where the code uses a feature that release added, and says so.
- Install command syntax. `user-facing-area` judges it.

## Look at

- The package definition: the runtime requirement, and every dependency's range.
- The documentation and the contributing guide, for a written policy.
- CI, for a job that tests the lowest versions allowed.
- The package registry, for when each floor was released, with the date you read it.
- Worked example, a written policy on floors and caps: https://github.com/microsoft/amplifier-smart-tool-digital-twin-universe/blob/main/docs/DEVELOPMENT.md
