---
order: 6
title: The README gets people started fast
practice: >-
  A person who finds the tool can see what it is for and start using it within minutes.
why: >-
  The README, and a site when there is one, is where a person decides whether to try the tool.
  A tool nobody can understand at a glance is not tried.
skip_when: >-
  Skip it while the tool is used only by people who already know it.
---

## What to decide

Whether the tool's public face, the README and any site or other page it links, tells a
person what the tool is for and gets them to a first result quickly, and whether what it
shows is current.

## Good when

- An easily understood tagline/description that says what the tool does for its user.
- Install is a few copy-pasteable lines, and a first example follows it.
- A picture or a short video shows the tool at work, where the tool is visual or its result
  is easier to show than to describe.
- Version numbers and install lines are current, and links work.
- A site exists when the tool has an audience beyond its authors, and the README links it.

## Suggest when

- The README restates the manifest and never shows the tool in use.
- Placeholder text, template leftovers, or empty sections remain.
- Version numbers or install lines are stale, or links are dead. Name each.
- A visual tool has no picture or video.
- The first example needs setup the README does not mention.
- An install command cannot work even after the documented choice is made, such as a
  package name, extra, or source that does not exist.

## Do not suggest

- A site or a video for a tool whose audience is only agents, where the README is enough.
- A choice notation in an install command, such as `"pkg[all | first | second]"`, when the
  text around it says to pick one.

## Look at

- `README.md` from the top: tagline, install, first example, pictures, links. This check
  is the one place install command syntax is judged.
- The site or page the README links, if any; follow the links you can.
- The package definition and the manifest, for the current version to compare with.
- Worked example, a tagline, a picture, a site, and a pinned install: https://github.com/microsoft/amplifier-smart-tool-reality-check/blob/main/README.md
