---
order: 5
title: Changes to the machine are named and in the right place
why: >-
  Users are not surprised by files in their project, in the installed tool, or elsewhere on their
  machine, and they can find what the tool made.
spec:
  - file: invocation.md
    sentence: >-
      Where a capability writes an artifact, such as a profile, document, or configuration, to a
      file, the result clearly identifies its location.
  - file: invocation.md
    sentence: >-
      State, caches, logs, and temporary files belong outside the tool's own directory. A smart
      tool is installed from a distribution it does not own, so the install tree is never a place
      to write. It is invoked from a working directory it did not choose, so it does not scatter
      files there unasked. State goes to the conventional per-user location for the platform,
      temporary files to a temporary directory, and output artifacts where the caller asked for
      them.
  - file: invocation.md
    sentence: >-
      A tool that works on what is in the working directory may keep a workspace there, or in a
      directory the caller names. The workspace is one named directory. The tool's documentation
      and its results say what is written there, and the tool writes nowhere else in the working
      directory unless the caller asked.
---

## What to decide

Whether every change the tool makes to the caller's machine is named, and whether each lands
where the spec puts it. This covers more than files: saved credentials, edits to `PATH` or
shell profiles, services or processes left running, and anything installed.

Judge by whether a user would be surprised. It deviates only on the cases listed under
"Deviates when"; report the most important one or two.

## Adheres when

- The result names each output it writes, with an absolute path or a stated base. "Relative to
  the working directory" is a stated base. A capability that writes many files may name the
  root and list the files under it.
- Where the caller chose the location, the result still echoes it back.
- The tool writes no state at all.
- A tool that works on the working directory keeps one named workspace there, and its
  documentation and results say what goes in it. Reality Check keeps its checks in
  `.agents/reality-check/` this way.
- State outside a workspace goes to the platform's per-user location (the conventional
  per-user data, state, or cache directory, as a per-user directory library for the platform
  resolves it), or to a path the caller configured.
- Temporary files go through the standard temporary-directory facility.
- A credential saved, a `PATH` changed, or a service started is named in the result or in
  the capability's documented outcome, with how to undo it.
- A third-party tool the capability runs inside the caller's project leaves its own cache
  there, such as a test runner's cache. That is not this tool's state.
- A third-party program the tool installs or drives keeps its own home directory. That is
  the program's state, not this tool's.
- A download is staged beside its destination so it can be moved into place in one atomic
  rename, and the staged file is cleaned up afterward.

## Deviates when

- State, caches, logs, or config of the tool's own are written in the install tree: beside
  the installed package or in its source checkout.
- The tool scatters files of its own in the working directory outside one named workspace,
  without the caller asking.
- A lasting change to the user's machine, such as something installed, a `PATH` or registry
  edit, a service left running, or a saved credential, that neither the result nor the
  documentation mentions.
- An output artifact whose location the result does not say, or says only in a progress
  line a caller capturing the result never sees, or where the documentation names one
  location and the code writes another.

## Do not flag

- Which per-user directory convention the tool uses, when it is documented and stays under
  the user's home. A dot-directory in the home directory, where the platform has its own
  per-user location, is a nit: mention it at most as the suggestion's second sentence, never
  as the reason for `deviates`.
- Temporary files and locks the tool cleans up.
- Caches and internal session stores.
- A result that names the main output but not every incidental file.
- Relative paths whose base is the working directory.

## Look at

- Every place the code writes a file or creates a directory, template rendering included.
- Paths built from the installed package's own location, the working directory, and the home
  directory.
- Credential stores, `PATH` or profile edits, and processes started in the background.
- The result type and the rendered message of each capability that writes, for the paths.
- The skills and the documentation, for the workspace and what is written there.
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/invocation.md#what-comes-back
- Spec: https://github.com/microsoft/amplifier-smart-tools/blob/main/spec/invocation.md#where-a-tool-puts-its-files
- Worked example, a named workspace: https://github.com/microsoft/amplifier-smart-tool-reality-check/blob/main/src/reality_check/capabilities/check_software/skill_check_software.md
- Worked example, a result naming its root and files: https://github.com/microsoft/amplifier-smart-tool-creator/blob/main/src/smart_tool_creator/capabilities/init/output_message.md.liquid
- Worked example, the platform's per-user state location: https://github.com/microsoft/amplifier-smart-tool-creator/blob/main/src/smart_tool_creator/intelligence/interface.py
