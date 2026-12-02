---
order: 2
title: AI SDKs are up to date
reviewer: models-and-sdks
practice: >-
  The AI and agent SDKs the tool builds on are recent, and the tool has a routine that keeps them
  recent.
why: >-
  AI and agent SDKs move fast: new models, tools, and fixes reach a tool only through a newer SDK,
  and a tool that falls behind loses them without anyone noticing.
skip_when: >-
  Skip it while a newer release breaks something the tool relies on, and say so where the version
  is set.
---

## What to decide

Whether the SDKs through which the tool reaches models and agents are at or near their latest
release, and whether the tool has a routine that keeps them there. This check looks at the
top of the allowed range. How low the floors are belongs to `low-minimums`.

What is latest changes every few weeks, so never answer from memory. Read the package
registry of the tool's own ecosystem over the web or from the shell. Where the registry is
not enough, clone an SDK's repository into the scratch directory and read its releases or
tags. Cite each source and the date you read it in the evidence. When you cannot reach one,
the finding is `unclear`, and the evidence says which.

## Where to look first

- The registry's own API, every SDK in one shell command rather than one call each:
  - PyPI: `https://pypi.org/pypi/<name>/json`
  - npm: `https://registry.npmjs.org/<name>/latest`
  - crates.io: `https://crates.io/api/v1/crates/<name>`, sent with a User-Agent header
  - Go: `https://proxy.golang.org/<module>/@latest`
  - NuGet: `https://api.nuget.org/v3-flatcontainer/<id>/index.json`

  A registry's project links and description often announce a rename.
- GitHub releases: `gh api repos/<owner>/<repo>/releases/latest`, signed in, or
  `git ls-remote --tags <repo>`. Without a sign-in, api.github.com allows 60 calls an hour,
  shared by every reviewer running at once.
- A dependency installed from a git branch is in no registry: run `git ls-remote <repo> HEAD`
  and compare it with the commit the lock records.
- Read a repository's files from raw.githubusercontent.com, not from github.com/.../blob.

## Good when

- The locked or pinned version of each AI or agent SDK is its latest release, or close to it.
- The allowed range admits the latest release.
- Updates are routine: an update bot that covers the tool's packages, or a documented update
  step that is followed.

## Suggest when

- A cap in the allowed range blocks an SDK's latest release, with no reason given.
- An SDK installed from an unpinned source, such as a repository branch, has drifted from
  what the lock records, or has no lock at all.
- The lock holds an older release while a newer one is out, and the tool has no update
  routine. Name the newer release and where you read it.

## Do not suggest

- A release published in the last few days, when the tool documents a cooldown before it
  takes new releases.
- Raising a floor. Floors belong to `low-minimums`.
- Following the latest release automatically. A newer SDK is adopted deliberately, and
  tested before it ships.
- Install command syntax. `user-facing-area` judges it.

## Look at

- The package definition and the lock file: the AI and agent SDKs, their ranges, and their
  locked versions.
- Update bot configuration, CI, and the documentation, for an update routine.
- The package registry of the tool's ecosystem, and the SDKs' own release pages, with the
  date you read them.
- Worked example, an update bot over every package: https://github.com/microsoft/amplifier-smart-tool-digital-twin-universe/blob/main/.github/dependabot.yml
- Worked example, a written update routine: https://github.com/microsoft/amplifier-smart-tool-digital-twin-universe/blob/main/docs/DEVELOPMENT.md
