---
order: 4
title: Results and messages go to separate streams
why: >-
  A caller can save or pipe the result and get only the result, with progress and warnings kept
  out of it.
spec:
  - file: invocation.md
    sentence: >-
      Stdout carries the requested result, whether text or structured data. Stderr carries
      diagnostics such as progress messages and warnings, keeping them separate from results
      that callers may pipe to another command or save to a file.
---

## What to decide

Whether results reach stdout and diagnostics reach stderr, so a caller can redirect stdout
to a file or pipe it into another command and get only the result. Judge the CLI and any
other text surface; a library return value is not affected.

## Adheres when

- Every command prints its result, and only its result, to stdout.
- Progress lines, warnings, and spinners go to stderr, or are absent.
- A failure's message goes to stderr and the process exits non-zero.
- A command documents a stream of events on stdout, such as one JSON object per line with
  progress and failure events among them. The stream is the result. Reality Check's
  `check-software` works this way.
- A command documents an interactive pass-through: it hands the terminal to another process,
  or exits with that process's code. Digital Twin Universe's `exec` works this way.
- A command documents a structured result on stdout that says which items failed, and exits
  non-zero when one did. The result is on stdout, and the failures are part of it. It needs no
  remedy per item and no copy of the failures on stderr. Reality Check's `install` and Digital
  Twin Universe's `destroy` and `stop` work this way.
- The tool prints its usage when no command is given. That is help, not a result or a
  diagnostic out of place.
- A dependency prints its own output only when its own debug environment variable is set.
  That output is not the tool's.

## Deviates when

- A progress message, banner, or warning is printed to stdout beside the result, and the
  command does not document it as part of the result.
- An error message is printed to stdout, so a caller redirecting stdout captures the error as
  though it were the answer.
- A `--json` or other structured mode still emits chatter on stdout, so the output does not
  parse.
- A subprocess the capability runs inherits stdout and leaks its own output into the result,
  where the command does not document a pass-through.

## Look at

- The CLI's command code: every print or echo, and which stream it names. A framework's
  default echo usually goes to stdout, so an error path that uses it deviates.
- Where failures are caught and reported, and any logging setup.
- Every subprocess call, for whether its output is captured.
- The capability skills, for a documented event stream or pass-through.
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/invocation.md#what-comes-back
- Worked example, an event stream as the result: https://github.com/microsoft/amplifier-smart-tool-reality-check/blob/main/src/reality_check/capabilities/check_software/skill_check_software.md
- Worked example, failures inside a structured result: https://github.com/microsoft/amplifier-smart-tool-reality-check/blob/main/src/reality_check/capabilities/install/skill_install.md
- Worked example, an outcome per item and a non-zero exit: https://github.com/microsoft/amplifier-smart-tool-digital-twin-universe/blob/main/src/digital_twin_universe/capabilities/universe/skills/skill_destroy.md
- Worked example, an interactive pass-through: https://github.com/microsoft/amplifier-smart-tool-digital-twin-universe/blob/main/src/digital_twin_universe/capabilities/universe/skills/skill_exec.md
- Worked example, failures on stderr: https://github.com/microsoft/amplifier-smart-tool-creator/blob/main/src/smart_tool_creator/cli.py
