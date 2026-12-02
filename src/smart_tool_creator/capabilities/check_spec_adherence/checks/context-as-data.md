---
order: 3
title: Context can be passed as content
why: >-
  A caller in another process, a container, or a remote service can hand over its material without
  sharing a filesystem with the tool.
spec:
  - file: invocation.md
    sentence: >-
      **The payload is data, not a reference.** At the library level, a caller passes the actual
      content. This keeps the library free of assumptions about where the caller's material lives
      and keeps it usable from processes that have no filesystem in common with the caller. A CLI
      wrapper may accept a file path and read it into the payload, because that is a convenience
      of the command line, not a change to what the library accepts.
  - file: structure.md
    sentence: >-
      The CLI may add things that only make sense at a command line. Loading a file path into a
      value the library takes as data is the common case, permitted while the library still
      accepts the data directly.
  - file: invocation.md
    sentence: >-
      The tool can decide if its own intelligence takes advantage of the working directory with
      tools like read, bash, etc. as another means of providing context. The tool's documentation
      should make it clear how it works and how to configure permissions and scope of actions.
---

## What to decide

Where a smart path takes extra context, whether the library accepts the content itself, so
a caller in another process, a container, or a service with no filesystem in common can
still hand it over. A path is a convenience of the CLI.

This is `not-applicable` when no capability takes extra context. Say so in the evidence.

## Adheres when

- A context or payload parameter of the library takes the content: a string, bytes, a
  structure, or a list of them.
- A context argument takes the content as text, and may also take paths or let the tool's
  own agent read the files it names. Documentation that recommends naming paths, for an
  agent that reads the filesystem, is not a deviation.
- The CLI takes a path and reads it into that value before it calls the library.
- The input is by nature a path: a repository to scaffold, a tool to review, a workspace the
  tool's agent reads with its own tools. The documentation says how the agent works there.
- A path parameter sits beside a content parameter, so the caller may use either.

## Deviates when

It deviates only when a caller that holds the content, and shares no filesystem with the
tool, cannot pass it:

- Documents, images, or other material a caller already holds can reach the library only as
  paths it opens itself, with no way to pass the content.
- The library takes content but ignores it in favour of re-reading a path.
- The documentation promises content and the signature takes only a path.

## Look at

- The library's public signatures: the type of each context, payload, document, or image
  parameter.
- The CLI command that feeds each one, for whether a path is read in at that layer.
- The capability's skill and the tool's documentation, for an agent that reads the working directory and what
  it is allowed to do there.
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/invocation.md#passing-context-in
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/structure.md#the-cli
- Worked example, context as text: https://github.com/microsoft/amplifier-smart-tool-creator/blob/main/src/smart_tool_creator/capabilities/add_smart_capability/skills/skill_add_smart_capability.md
