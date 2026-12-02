---
order: 6
title: Callers know what happened and what to do next
why: >-
  An agent calling the tool usually has no human to ask, so it has to tell success from failure on
  its own and know how to recover.
spec:
  - file: invocation.md
    sentence: >-
      A result says what the capability did. Where there is a next step, it names it: the command
      that continues the work, or what to check before the result is relied on.
  - file: invocation.md
    sentence: >-
      Failures are loud and they name the remedy. A caller should never have to infer what went
      wrong from an empty result.
  - file: invocation.md
    sentence: >-
      A tool that describes an error in its output while exiting 0 has hidden that error from all
      of them.
  - file: invocation.md
    sentence: >-
      **A missing prerequisite** fails immediately, naming what is absent and how to install it.
      The manifest already declares these, so the failure and the manifest must agree.
  - file: invocation.md
    sentence: >-
      **A partial result** is a failure unless the capability documents partial completion as a
      valid outcome, in which case the result says which parts succeeded. A capability never
      silently returns the portion that worked.
---

## What to decide

Whether a caller, usually an agent with no human to ask, is never stuck: it knows whether
the call worked, and when it failed, roughly what to do next. Three named parts, one finding:

- *Done and next*: a capability that changes something says what it did.
- *Partial results*: a result never looks like success when its main deliverable is missing.
- *Failures name the fix*: the failures a caller commonly hits say what went wrong and point
  the right way.

Judge what a caller would actually hit, not every raise site. Report at most the two or three
most important problems. One weak message among good ones is not a deviation.

## Adheres when

- *Done and next*: the result or its message names what was produced or changed, and the
  command that continues the work, or what to check before relying on it. The creator's
  `init` ends its message with the steps to take in the new tool.
- *Partial results*: a step that fails raises, so nothing incomplete is handed back.
- *Partial results*: the capability documents partial completion, and the result carries a
  status per item, or an outcome enum, that a caller can branch on. Digital Twin Universe's
  `destroy` returns `outcome` (`removed`, `residue`, `unknown`), `remaining`, and the errors
  per item, and exits 1 when cleanup is incomplete.
- *Partial results*: an error carries what was done before it, such as a timeout error that
  holds the partial result.
- *Failures name the fix*: an error type carries a code, a message, and a remedy, and the
  CLI prints them on stderr and exits non-zero. Reality Check's `RealityCheckError(code,
  message, remedy)` works this way.
- *Failures name the fix*: a diagnostic step is the fix when the tool cannot know the cause,
  such as "run `<exe> --version` to see why" or "its log is at <path>".
- *Failures name the fix*: forwarded stderr from a subprocess, with a next step beside it.
  Digital Twin Universe's `launch` passes on Docker's message, says what it left running, and
  names the command that removes it.
- *Failures name the fix*: a missing prerequisite fails before work begins, names what is
  absent and where to install it, and has an entry in the manifest's `requires`.
- A command that exits 0 once a request is accepted, where the outcome is readable through a
  documented command and a failure there is loud.
- State kept on purpose after a failure, such as a run directory for inspection, that the
  next attempt does not trip over.

## Deviates when

Only these deviate:

- *Failures name the fix*: a common failure gives a traceback, or a message that leaves the
  caller with no idea what to do. The common failures are a missing prerequisite, missing
  credentials, bad input, and the main external dependency being down or unreachable.
- *Failures name the fix*: an error for one of those common, named failures carries an empty
  or generic remedy, such as `""` or "try again". A catch-all for an unexpected error, whose
  message carries the underlying error, may give a general remedy.
- *Failures name the fix*: a remedy points the wrong way: it tells the caller to do something
  that cannot fix the failure, such as "use a smaller checkout" for a missing executable.
  Shared remedy helpers are where this happens most; read the common errors routed through
  them.
- *Partial results*: a result looks like success while the main deliverable is missing: exit
  0 with nothing done, a step that could not run reported as skipped with exit 0, so "could
  not check" reads as "checked and fine", or a listing that silently hides entries it could
  not read.
- *Partial results*: failed items that belong in the result are dropped, and the rest is
  returned as the whole answer.
- A failure is described in the output while the process exits 0.
- *Done and next*: a capability that changes something gives no account of what it did.

## Do not flag

- Rare internal errors, and errors in code paths only a developer hits.
- Every raise site: judge the common failures, not each message.
- Cleanup and teardown details, such as a loop that skips an item already gone.
- A missing next-step line when the next step is obvious from the help.
- Results in prose when the caller does not need to branch on them.
- Remedies that are general but correct.
- What `optional` means in `requires`: an entry marked optional because any one of several
  providers is enough.

## Look at

- The tool's error type and its main raise sites: preflight, input checks, provider setup,
  and the calls to the main external dependency.
- The errors raised for the common failures above, and the remedy each carries.
- Any shared helper that builds remedies or wraps calls to external programs, and the common
  errors routed through it.
- Capabilities that return a list or fan out over items: what happens to an item that fails.
- Each capability's skill, for documented outcomes, partial completion, and exit codes.
- The rendered message of capabilities that change things, for what was done and what next.
- The manifest's `requires` entries, beside each preflight check.
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/invocation.md#what-comes-back
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/invocation.md#failure
- Worked example, done and next: https://github.com/microsoft/amplifier-smart-tool-creator/blob/main/src/smart_tool_creator/capabilities/init/output_message.md.liquid
- Worked example, partial results: https://github.com/microsoft/amplifier-smart-tool-digital-twin-universe/blob/main/src/digital_twin_universe/capabilities/universe/skills/skill_destroy.md
- Worked example, an error with a remedy: https://github.com/microsoft/amplifier-smart-tool-reality-check/blob/main/src/reality_check/schemas.py
- Worked example, forwarded stderr with a next step: https://github.com/microsoft/amplifier-smart-tool-digital-twin-universe/blob/main/src/digital_twin_universe/capabilities/universe/launch.py
