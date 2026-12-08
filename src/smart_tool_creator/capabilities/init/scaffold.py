"""Init: a new smart tool rendered from templates into a git repository of its own."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess

from liquid import Environment, StrictUndefined

from smart_tool_creator.schemas import (
    AGENT_PROVIDERS,
    DEFAULT_INTELLIGENCE_MODELS,
    INTELLIGENCE_MODELS,
    SLUG_PATTERN,
    AgentProvider,
    AgentProviderSdk,
    Language,
    Scaffold,
    SmartToolCreatorError,
)

TEMPLATES_ROOT = Path(__file__).parent / "templates"
OUTPUT_MESSAGE_PATH = Path(__file__).parent / "output_message.md.liquid"
TEMPLATE_SUFFIX = ".liquid"
PACKAGE_SEGMENT = "__package__"
NAME_SEGMENT = "__name__"

INITIAL_VERSION = "0.1.0"
PYTHON_VERSION = "3.13"

BASE_DEPENDENCIES = ["pydantic>=2.13,<3.0", "pyyaml>=6.0.3,<7.0.0", "typer>=0.29.1,<1.0.0"]
# Every agent provider's SDK is an optional extra of its own; this is what their shared code needs.
INTELLIGENCE_DEPENDENCIES = ["jsonschema>=4.26.0,<5.0.0"]
MCP_APP_DEPENDENCIES = ["fastapi>=0.100.0,<1.0.0", "mcp>=2.1.0,<3.0.0", "uvicorn>=0.31.1,<1.0.0"]
AGENT_PROVIDER_SDKS: dict[AgentProvider, AgentProviderSdk] = {
    "copilot": AgentProviderSdk(
        title="GitHub Copilot",
        link="the [Microsoft Copilot SDK](https://github.com/microsoft/copilot-sdk)",
        module="copilot",
        requirement="microsoft-copilot-sdk>=2.0.3,<3.0.0",
        repository="https://github.com/microsoft/copilot-sdk",
    ),
    "amplifier-agent": AgentProviderSdk(
        title="Amplifier Agent",
        link="[Amplifier Agent](https://github.com/microsoft/amplifier-agent)",
        module="amplifier_agent",
        requirement="amplifier-agent @ git+https://github.com/microsoft/amplifier-agent#subdirectory=packages/python",
        repository="https://github.com/microsoft/amplifier-agent",
    ),
    "codex": AgentProviderSdk(
        title="Codex",
        link="the [OpenAI Codex SDK](https://github.com/openai/codex/tree/main/sdk/python)",
        module="openai_codex",
        requirement="openai-codex>=0.159.2,<1.0.0",
        repository="https://github.com/openai/codex",
    ),
    "claude": AgentProviderSdk(
        title="Claude",
        link="the [Claude Agent SDK](https://github.com/anthropics/claude-agent-sdk-python)",
        module="claude_agent_sdk",
        requirement="claude-agent-sdk>=0.2.163,<1.0.0",
        repository="https://github.com/anthropics/claude-agent-sdk-python",
    ),
}


# The agent providers that keep state under the platform's per-user state directory.
STATEFUL_AGENT_PROVIDERS: tuple[AgentProvider, ...] = ("amplifier-agent", "claude")

SPEC_REPOSITORY = "https://github.com/microsoft/amplifier-smart-tools"
SKILL_REPOSITORY = "https://github.com/agentskills/agentskills"
MCP_APPS_REPOSITORY = "https://github.com/modelcontextprotocol/ext-apps"
# Two smart tools whose MCP Apps made different choices about who drives and how the view looks.
MCP_APP_EXAMPLE_REPOSITORIES = [
    "https://github.com/microsoft/amplifier-smart-tool-reality-check",
    "https://github.com/microsoft/amplifier-smart-tool-digital-twin-universe",
]
# Stands in for the tool's remote until there is one, so every install instruction is already in its final shape.
PLACEHOLDER_REPOSITORY = "https://github.com/<owner>/{name}"

ENVIRONMENT = Environment(undefined=StrictUndefined)


def init(
    name: str,
    description: str,
    directory: Path | None = None,
    language: Language = "uv-python",
    agent_providers: list[AgentProvider] | None = None,
    skill: bool = False,
    repository: str | None = None,
    mcp_app: bool = False,
) -> Scaffold:
    """Scaffold a new smart tool and leave it committed, synced, and runnable."""
    root = (Path.cwd() / name if directory is None else directory).resolve()
    # One line with no closing period, so it drops into the manifest as is and into prose as a sentence.
    description = " ".join(description.split()).rstrip(".")
    if repository is not None:
        repository = repository.strip().rstrip("/").removesuffix(".git")
    _preflight(name, description, root, repository, agent_providers, mcp_app)
    chosen = list(AGENT_PROVIDERS) if agent_providers is None else _in_order(agent_providers)
    placeholder = repository is None
    if repository is None:
        repository = PLACEHOLDER_REPOSITORY.format(name=name)

    references = reference_repositories(chosen, skill, mcp_app)
    sources = [TEMPLATES_ROOT / language / "base"]
    if chosen:
        intelligence = TEMPLATES_ROOT / language / "intelligence"
        sources += [intelligence / "shared", *(intelligence / agent_provider for agent_provider in chosen)]
    if skill:
        sources.append(TEMPLATES_ROOT / language / "skill")
    if mcp_app:
        sources.append(TEMPLATES_ROOT / language / "mcp-app")
    variables = _variables(name, description, chosen, references, skill, repository, placeholder, mcp_app)

    existing = (root / ".git").exists()
    root.mkdir(parents=True, exist_ok=True)
    if not existing:
        _git(
            ["init", "--initial-branch=main"],
            root,
            "Could not create the git repository",
            "Check that git can write here.",
        )
    if not placeholder and not _origin(root):
        _git(
            ["remote", "add", "origin", repository],
            root,
            f"Could not add {repository} as the remote",
            "Check the URL.",
        )
    # What the directory held before init wrote anything stays out of the scaffold commit.
    before = _uncommitted(root)
    rendered = [_render(source, root, variables) for source in sources]
    files = sorted(file for written, _ in rendered for file in written)
    not_written = sorted(file for _, kept in rendered for file in kept)
    try:
        _finish(name, root, files, references, mcp_app, before)
    except SmartToolCreatorError as error:
        if not not_written:
            raise
        raise SmartToolCreatorError(
            code=error.code,
            message=f"{error.message} {root} already held these files, which init left as they were; any of them "
            f"may be the cause: {', '.join(str(file) for file in not_written)}.",
            remedy=error.remedy,
        ) from error
    output_message = ENVIRONMENT.render(
        OUTPUT_MESSAGE_PATH.read_text(encoding="utf-8"),
        {
            "root": str(root),
            "files": [str(file) for file in files],
            "not_written": [str(file) for file in not_written],
            "existing": existing,
            "origin": _origin(root),
            "branch": _git(["branch", "--show-current"], root, "Could not read the branch", "").strip(),
            "language": language,
            **variables,
        },
    ).rstrip()
    return Scaffold(
        root=root, files=files, not_written=not_written, references=references, output_message=output_message
    )


def _finish(name: str, root: Path, files: list[Path], references: list[str], mcp_app: bool, before: set[str]) -> None:
    """Sync, settle, and build the rendered tool, clone its references, and commit what init made."""
    _run(
        ["uv", "sync", "--all-extras"],
        root,
        "Could not sync the new tool's environment",
        "Check that uv can reach the package index.",
    )
    # Whether an import fits on one line depends on the package name, so the rendered code is settled by the
    # same fixers its hooks run; otherwise the first `prek run` would rewrite a fresh tool. Only the rendered files,
    # so Python already in the directory is left as it was.
    rendered_python = [str(file) for file in files if file.suffix == ".py"]
    if rendered_python:
        for fixer in (["check", "--fix", "--quiet"], ["format", "--quiet"]):
            _run(
                ["uv", "run", "ruff", *fixer, "--force-exclude", "--config", "pyproject.toml", *rendered_python],
                root,
                "Could not settle the new tool's code style with ruff",
                "",
            )
    if mcp_app:
        # Every step of the script, not only the builds: its lint and format settle the rendered app files the
        # way the ruff fixers settle the Python, and the built view must be in the first commit.
        _run(
            ["uv", "run", "build-app.py"],
            root,
            "Could not check and build the new tool's app",
            "Check that pnpm can reach the npm registry and that Node 22 or newer is installed.",
        )
    for reference in references:
        destination = Path("reference") / reference.rsplit("/", 1)[-1]
        _git(
            ["clone", "--depth", "1", "--single-branch", reference, str(destination)],
            root,
            f"Could not clone the reference {reference}",
            "Check the network.",
        )
    made = "\0".join(sorted(_uncommitted(root) - before))
    if not made:
        return
    # Naming the paths commits only them, so changes the repository already had staged stay staged and uncommitted.
    _git(
        ["--literal-pathspecs", "add", "--pathspec-from-file=-", "--pathspec-file-nul"],
        root,
        "Could not stage the new tool",
        "Check that no other process holds git's index lock.",
        stdin=made,
    )
    _git(
        [
            "--literal-pathspecs",
            "commit",
            "-m",
            f"Scaffold {name} with smart-tool-creator",
            "--pathspec-from-file=-",
            "--pathspec-file-nul",
        ],
        root,
        "Could not commit the new tool",
        "Check that git has a user.name and user.email.",
        stdin=made,
    )


def reference_repositories(agent_providers: list[AgentProvider], skill: bool, mcp_app: bool = False) -> list[str]:
    """The repositories an agent developing the new tool should read rather than recall."""
    references = [
        SPEC_REPOSITORY,
        *(AGENT_PROVIDER_SDKS[agent_provider].repository for agent_provider in agent_providers),
    ]
    if skill:
        references.append(SKILL_REPOSITORY)
    if mcp_app:
        references += [MCP_APPS_REPOSITORY, *MCP_APP_EXAMPLE_REPOSITORIES]
    return references


def _preflight(
    name: str,
    description: str,
    root: Path,
    repository: str | None,
    agent_providers: list[AgentProvider] | None,
    mcp_app: bool,
) -> None:
    """Everything that can be known before a file is written, so a failure leaves no half-built tool."""
    if re.match(SLUG_PATTERN, name) is None:
        raise SmartToolCreatorError(
            code="invalid-tool-name",
            message=f"'{name}' is not a usable tool name.",
            remedy="Use lowercase letters, digits, and single hyphens, as in 'incident-postmortem'.",
        )
    if not description:
        raise SmartToolCreatorError(
            code="missing-description",
            message="The new tool needs a description.",
            remedy="Say what it is for and when to reach for it; it becomes the manifest description.",
        )
    if repository is not None and not repository.startswith("https://"):
        raise SmartToolCreatorError(
            code="invalid-repository-url",
            message=f"'{repository}' is not a usable repository URL.",
            remedy="Give the https:// URL the tool will be cloned from, as in "
            "'https://github.com/org/incident-postmortem'.",
        )
    if agent_providers is not None:
        known = ", ".join(AGENT_PROVIDERS)
        unknown = [agent_provider for agent_provider in agent_providers if agent_provider not in AGENT_PROVIDERS]
        if unknown:
            raise SmartToolCreatorError(
                code="unknown-agent-provider",
                message=f"Not an agent provider: {', '.join(unknown)}.",
                remedy=f"Choose from {known}, or none for a tool whose capabilities are all deterministic.",
            )
        repeated = sorted(
            {agent_provider for agent_provider in agent_providers if agent_providers.count(agent_provider) > 1}
        )
        if repeated:
            raise SmartToolCreatorError(
                code="repeated-agent-provider",
                message=f"Named more than once: {', '.join(repeated)}.",
                remedy="Name each agent provider once.",
            )
    if root.exists() and not root.is_dir():
        raise SmartToolCreatorError(
            code="directory-is-a-file",
            message=f"{root} is a file.",
            remedy="Choose a directory, or a path that does not exist yet.",
        )
    for executable, install in (("git", "https://git-scm.com/"), ("uv", "https://docs.astral.sh/uv/")):
        if shutil.which(executable) is None:
            raise SmartToolCreatorError(
                code=f"{executable}-not-installed",
                message=f"'{executable}' is not on PATH.",
                remedy=f"Install it from {install} and try again.",
            )
    if mcp_app and shutil.which("pnpm") is None:
        raise SmartToolCreatorError(
            code="pnpm-not-installed",
            message="'pnpm' is not on PATH, and --mcp-app builds the new tool's app with it.",
            remedy="Install it from https://pnpm.io/installation (with Node 22 or newer) and try again, "
            "or scaffold without --mcp-app.",
        )
    for setting in ("user.name", "user.email"):
        configured = subprocess.run(["git", "config", setting], capture_output=True, text=True)
        if configured.returncode != 0 or not configured.stdout.strip():
            raise SmartToolCreatorError(
                code="git-identity-missing",
                message=f"git has no {setting}, so the new tool's first commit cannot be made.",
                remedy=f"Set it with `git config --global {setting} <value>`.",
            )


def _variables(
    name: str,
    description: str,
    agent_providers: list[AgentProvider],
    references: list[str],
    skill: bool,
    repository: str,
    placeholder: bool,
    mcp_app: bool,
) -> dict[str, object]:
    package = name.replace("-", "_")
    title = " ".join(word.capitalize() for word in name.split("-"))
    return {
        "name": name,
        "package": package,
        "title": title,
        "error_class": f"{title.replace(' ', '')}Error",
        "description": description,
        # A description carrying quotes or backslashes still has to render valid TOML and valid
        # Python, so those two positions take an escaped form; everywhere else takes the plain text.
        "description_literal": json.dumps(description),
        "description_docstring": _docstring(description),
        "version": INITIAL_VERSION,
        "python_version": PYTHON_VERSION,
        "dependencies": sorted(
            BASE_DEPENDENCIES
            + (INTELLIGENCE_DEPENDENCIES if agent_providers else [])
            + (MCP_APP_DEPENDENCIES if mcp_app else [])
        ),
        "agent_providers": agent_providers,
        "stateful_agent_providers": [
            agent_provider for agent_provider in agent_providers if agent_provider in STATEFUL_AGENT_PROVIDERS
        ],
        "sdk_modules": {
            agent_provider: AGENT_PROVIDER_SDKS[agent_provider].module for agent_provider in agent_providers
        },
        "agent_provider_requirements": {
            agent_provider: AGENT_PROVIDER_SDKS[agent_provider].requirement for agent_provider in agent_providers
        },
        "default_models": {
            agent_provider: DEFAULT_INTELLIGENCE_MODELS[agent_provider] for agent_provider in agent_providers
        },
        "intelligence_models": {
            agent_provider: [
                model.model_dump(exclude={"agent_provider"})
                for model in INTELLIGENCE_MODELS
                if model.agent_provider == agent_provider
            ]
            for agent_provider in agent_providers
        },
        # What the install message names when no agent provider is installed; with one, `all` is the only extra.
        "none_installed_extras": ["all", *agent_providers] if len(agent_providers) > 1 else ["all"],
        "agent_provider_series": _series([f"`{agent_provider}`" for agent_provider in agent_providers], "and"),
        "agent_provider_extras": _series([f"`[{agent_provider}]`" for agent_provider in agent_providers], "or"),
        "agent_provider_titles": _series(
            [AGENT_PROVIDER_SDKS[agent_provider].title for agent_provider in agent_providers], "or"
        ),
        "agent_provider_links": _series(
            [AGENT_PROVIDER_SDKS[agent_provider].link for agent_provider in agent_providers], "and"
        ),
        **_install_sources(name, agent_providers, repository),
        "references": references,
        "skill": skill,
        "repository": repository,
        "placeholder": placeholder,
        "skill_source": _skill_source(repository),
        "mcp_app": mcp_app,
    }


def _in_order(agent_providers: list[AgentProvider]) -> list[AgentProvider]:
    """The chosen agent providers in `AGENT_PROVIDERS` order, which is also the order one is picked in."""
    return [agent_provider for agent_provider in AGENT_PROVIDERS if agent_provider in agent_providers]


def _install_sources(name: str, agent_providers: list[AgentProvider], repository: str) -> dict[str, str]:
    """What each install instruction installs: the tool with its agent providers, or bare when it has none."""
    if not agent_providers:
        return {
            "tool_source": f"git+{repository}",
            "library_source": f'"{name} @ git+{repository}"',
            "run_source": f"git+{repository}",
        }
    choice = " | ".join(["all", *agent_providers]) if len(agent_providers) > 1 else "all"
    return {
        "tool_source": f'"{name}[{choice}] @ git+{repository}"',
        "library_source": f'"{name}[all] @ git+{repository}"',
        "run_source": f'"{name}[all] @ git+{repository}"',
    }


def _series(items: list[str], conjunction: str) -> str:
    """The items as prose: `a`, `a or b`, `a, b, or c`."""
    if len(items) < 3:
        return f" {conjunction} ".join(items)
    return f"{', '.join(items[:-1])}, {conjunction} {items[-1]}"


def _skill_source(repository: str) -> str:
    """What `npx skills add` takes: the short `owner/repo` for a GitHub repository, the URL for any other host."""
    match = re.fullmatch(r"https://github\.com/([^/]+/[^/]+)", repository)
    return match.group(1) if match else repository


def _docstring(text: str) -> str:
    """The text as a triple-quoted Python docstring, in the shape a formatter would leave it."""
    escaped = text.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    if escaped.endswith('"'):
        escaped = f'{escaped[:-1]}\\"'
    return f'"""{escaped}"""'


def _render(source: Path, root: Path, variables: dict[str, object]) -> tuple[list[Path], list[Path]]:
    """Render one template tree into the new tool, returning the files written and the files already there.

    Both are relative to the root. A file already there is left as it is. A file ending in `.liquid` is rendered and
    loses the suffix; any other file is copied as it is, so files that carry their own `{{ }}` syntax, or are not
    text, pass through untouched.
    """
    written: list[Path] = []
    not_written: list[Path] = []
    for template in sorted(path for path in source.rglob("*") if path.is_file()):
        relative = _destination(template.relative_to(source), variables)
        destination = root / relative
        if destination.exists(follow_symlinks=False):
            not_written.append(relative)
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        if template.name.endswith(TEMPLATE_SUFFIX):
            with destination.open("w", encoding="utf-8", newline="\n") as handle:
                handle.write(ENVIRONMENT.render(template.read_text(encoding="utf-8"), variables))
        else:
            destination.write_bytes(template.read_bytes())
        written.append(relative)
    return written, not_written


def _destination(relative: Path, variables: dict[str, object]) -> Path:
    substitutions = {PACKAGE_SEGMENT: str(variables["package"]), NAME_SEGMENT: str(variables["name"])}
    segments = [substitutions.get(segment, segment) for segment in relative.parts]
    segments[-1] = segments[-1].removesuffix(TEMPLATE_SUFFIX)
    return Path(*segments)


def _origin(root: Path) -> str:
    """The URL of the repository's `origin` remote, or nothing when it has none."""
    completed = subprocess.run(["git", "remote", "get-url", "origin"], cwd=root, capture_output=True, text=True)
    return completed.stdout.strip() if completed.returncode == 0 else ""


def _uncommitted(root: Path) -> set[str]:
    """The files git would commit from the root that its last commit does not hold as they are: new or modified."""
    listed = _git(
        ["ls-files", "-z", "--others", "--modified", "--exclude-standard"],
        root,
        "Could not list the files in the directory",
        "Check that git can read it.",
    )
    return {path for path in listed.split("\0") if path}


def _git(arguments: list[str], root: Path, failure: str, remedy: str, stdin: str | None = None) -> str:
    return _run(["git", *arguments], root, failure, remedy, stdin)


def _run(command: list[str], root: Path, failure: str, remedy: str, stdin: str | None = None) -> str:
    """Run one step of init in the root and return what it printed."""
    completed = subprocess.run(command, cwd=root, input=stdin, capture_output=True, text=True, env=_clean_environment())
    if completed.returncode != 0:
        # Any of these can fail after files are written, and the next init would leave those files as they are
        # rather than write them again. Say so once, here, rather than per message.
        raise SmartToolCreatorError(
            code="init-step-failed",
            message=f"{failure}: {completed.stderr.strip() or completed.stdout.strip()}",
            remedy=f"{remedy} Remove what init added to {root}, keeping what was there before, then run init "
            "again.".lstrip(),
        )
    return completed.stdout


def _clean_environment() -> dict[str, str]:
    """This process's environment without its own virtual environment, which uv would otherwise sync."""
    return {key: value for key, value in os.environ.items() if key != "VIRTUAL_ENV"}
