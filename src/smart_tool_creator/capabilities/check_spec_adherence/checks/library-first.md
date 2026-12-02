---
order: 1
title: Everything works from the library
why: >-
  Any program, agent, or service can use everything the tool does, not only someone at a shell,
  and every surface behaves the same because there is one implementation.
spec:
  - file: structure.md
    sentence: >-
      A smart tool is a library with wrappers around it. The library holds the capability; every
      other surface is a thin adapter that exposes the same capability in a different shape.
  - file: structure.md
    sentence: >-
      Everything the tool can do is reachable from the library.
  - file: structure.md
    sentence: >-
      The rule is one-directional and absolute: no capability exists only in a wrapper.
  - file: structure.md
    sentence: >-
      Thin means the CLI hooks up argument parsing and I/O conventions and then calls the
      library. Domain logic in the CLI is a defect: it is capability the library cannot reach.
  - file: structure.md
    sentence: >-
      What `--help` prints is a skill, the tool's on the tool and a capability's on that
      capability, and every skill comes from the library. The CLI prints it and adds nothing.
  - file: structure.md
    sentence: >-
      Each new surface is a new adapter over the same library, and it adds no capability of its own.
---

## What to decide

Whether everything the tool does is reachable from the library, and whether every other
surface only parses its input, calls the library, and renders what comes back. The test is
whether deleting a surface would lose something a different caller might want: another
program that imports the library, an MCP host, a harness that cannot shell out. Three named parts, one finding:

- *Library holds every capability*: nothing a surface does is missing from the library.
- *Thin CLI*: each command body parses arguments, does I/O, and calls the library.
- *Help from the library*: what `--help` prints, on the tool and on each capability, is a
  string the library produces, and the CLI echoes it unchanged.

Judge every surface and every command on its own; one thick command is enough to deviate.

## Adheres when

- A command body reads as: build the arguments, call the library, print the result, map a
  failure to an exit code.
- The CLI reads a file path into the value the library takes as data, chooses text or JSON,
  handles colour or `--quiet`, or maps the library's error type onto an exit code. These are
  the wrapper's own medium, not capability.
- The CLI checks its own arguments before it calls the library, so bad usage fails with the
  usual exit code 2, even when the library checks the same thing again. Digital Twin Universe
  refuses `create-profile --keep --no-verify` this way in its CLI.
- A library function builds a surface, such as an MCP server, and returns it. Building the
  surface is part of the library, and the surface then calls the same library functions.
  Reality Check's `lib.app_server` returns its MCP server this way.
- A view that searches, filters, or sorts a list the library already returned. That is
  rendering, not logic. So are display-only rules in a view: which item to highlight, a
  status badge, a label.
- An MCP tool or other surface entry point calls public library functions in sequence, such
  as checking an id with one and listing with another. That adds no capability. Finding an
  item by id among what a public list function returns is a composition a caller already
  has. So is a view action that opens a folder or file the library's result already names.
- Code in a surface module that the library builds and returns, such as an MCP server behind
  a library function, is library code. It deviates only when a library caller cannot get the
  same result from the library's public functions.
- An installer, tray app, or other distribution surface drives the tool only through its CLI
  or its library.
- Two surfaces document different defaults for their own medium, such as an MCP adapter
  defaulting to the current directory. Only a default that changes the answer for the same
  surface and the same input counts against the tool.
- `<tool> --help` and `<tool> <capability> --help` print what a library function returns.
  `-h` stays the framework's terse generated summary, which is not a second skill.

## Deviates when

- A command validates domain rules, normalizes domain input, or derives domain values that a
  library caller would have to reimplement.
- A command post-processes the library's result into a different result, rather than
  rendering it.
- A command composes library calls in an order that is itself the capability, and no library
  function does that composition.
- A surface other than the CLI (an MCP server, a web handler, an app) holds logic the
  library lacks, such as a lookup or a filter no library function offers.
- The CLI concatenates, reformats, or appends to the skill the library returned, or builds
  the capability list or the skill text itself.
- A capability's `--help` is the framework's generated help with no skill behind it.

## Look at

- The library's public entry point: every capability should be reachable there.
- The CLI's command definitions: every command body, and anything that runs before them.
- Any other surface the tool ships: an MCP adapter, a web server, an app, an installer.
- The module that renders the skill, and the help options at both scopes. Run `<tool> --help`,
  `<tool> -h`, and `<tool> <capability> --help`, and compare what each prints.
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/structure.md#the-library-is-the-tool
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/structure.md#the-cli
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/structure.md#optional-surfaces
- Worked example, a surface built by the library: https://github.com/microsoft/amplifier-smart-tool-reality-check/blob/main/src/reality_check/lib.py
- Worked example, a thin CLI that checks its own arguments: https://github.com/microsoft/amplifier-smart-tool-digital-twin-universe/blob/main/src/digital_twin_universe/cli.py
- Worked example, help from the library: https://github.com/microsoft/amplifier-smart-tool-creator/blob/main/src/smart_tool_creator/core/skill.py
