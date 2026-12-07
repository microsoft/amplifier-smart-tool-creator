"""Scaffolds a tool for real, then holds it to what a published smart tool is held to."""

import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

import pytest
import yaml

from smart_tool_creator.capabilities.init import scaffold
from smart_tool_creator.capabilities.init.scaffold import AGENT_PROVIDER_SDKS
from smart_tool_creator.cli import main
from smart_tool_creator.lib import init
from smart_tool_creator.schemas import AGENT_PROVIDERS, AgentProvider, SmartToolCreatorError

NAME = "release-notes"
DESCRIPTION = "Summarizes changelogs into release notes"

SPEC_REQUIRED = [
    "smart-tool.json",
    "pyproject.toml",
    "src/release_notes/SMART_TOOL.md",
    "src/release_notes/lib.py",
    "src/release_notes/cli.py",
]
SHIPPED_ALONGSIDE = [
    "AGENTS.md",
    "CONTRIBUTING.md",
    "README.md",
    "docs/00-vision.md",
    "docs/01-library.md",
    "docs/02-cli.md",
    "setup-for-dev.py",
    "src/release_notes/capabilities/__init__.py",
    "src/release_notes/core/skills/skill_manifest.md",
    "src/release_notes/core/skill.py",
    "skills/release-notes/SKILL.md",
    "tests/test_agent_skill.py",
    "tests/test_cli.py",
    "tests/test_manifest.py",
    "tests/test_skill.py",
]
INTELLIGENCE = [
    "src/release_notes/intelligence/__init__.py",
    "src/release_notes/intelligence/events.py",
    "src/release_notes/intelligence/interface.py",
    "src/release_notes/intelligence/schemas.py",
    "src/release_notes/intelligence/submission.py",
    "src/release_notes/capabilities/intelligence_models/__init__.py",
    "src/release_notes/capabilities/intelligence_models/intelligence_models.py",
    "src/release_notes/capabilities/intelligence_models/skills/skill_list_intelligence_models.md",
    "tests/test_agent_provider.py",
    "tests/test_intelligence_models.py",
]
REFERENCES: dict[AgentProvider, str] = {
    "copilot": "copilot-sdk",
    "amplifier-agent": "amplifier-agent",
    "codex": "codex",
    "claude": "claude-agent-sdk-python",
}
# Where a scaffold names its agent providers to a reader, so one it does not ship must not appear there.
PROSE = ["README.md", "CONTRIBUTING.md", "AGENTS.md", "docs/01-library.md", "src/release_notes/SMART_TOOL.md"]

CREATOR_TRACES = ["smart-tool-creator", "smart_tool_creator", "SmartToolCreator"]

# The build in the first commit and `pnpm check` prove the rest of the app's sources.
APP_FRONTEND = ["build-app.py", "app/package.json", "app/pnpm-lock.yaml", "app/src/App.tsx", "app/host/host.ts"]
APP_PYTHON = [
    "src/release_notes/adapters/__init__.py",
    "src/release_notes/adapters/mcp.py",
    "src/release_notes/adapters/skills/skill_mcp.md",
    "src/release_notes/capabilities/app/__init__.py",
    "src/release_notes/capabilities/app/mcp_server.py",
    "src/release_notes/capabilities/app/server.py",
    "src/release_notes/capabilities/app/skills/skill_app.md",
    "src/release_notes/capabilities/app/tools.py",
    "tests/test_app.py",
    "tests/test_mcp.py",
]
APP_DEPENDENCIES = ["fastapi", "mcp", "uvicorn"]
APP_STATIC = Path("src/release_notes/capabilities/app/static")
APP_SERVER = "src/release_notes/capabilities/app/server.py"
APP_REFERENCES = ["ext-apps", "amplifier-smart-tool-reality-check", "amplifier-smart-tool-digital-twin-universe"]
# What the app server fills in when it serves a page, so the render must leave them as they are.
RUNTIME_PLACEHOLDERS = {"index.html": "{{sandbox_port}}", "sandbox.html": "{{host_port}}"}
# The example apps are cloned by URL and linked from the app's part of AGENTS.md, the only places the templates
# name them.
OTHER_TOOLS = [
    spelling
    for url in scaffold.MCP_APP_EXAMPLE_REPOSITORIES
    for name in [url.rsplit("/", maxsplit=1)[-1].removeprefix("amplifier-smart-tool-")]
    for spelling in (name, name.replace("-", "_"))
]


def run(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    environment = dict(os.environ)
    environment.pop("VIRTUAL_ENV", None)
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True, env=environment)


def passes(command: list[str], cwd: Path) -> None:
    completed = run(command, cwd)
    assert completed.returncode == 0, f"{' '.join(command)}\n{completed.stdout}\n{completed.stderr}"


def provider_files(agent_provider: AgentProvider) -> list[str]:
    module = agent_provider.replace("-", "_")
    return [f"src/release_notes/intelligence/{module}.py", f"tests/test_{module}.py"]


def assert_ships_only(root: Path, files: list[Path], references: list[str], shipped: list[AgentProvider]) -> None:
    """The scaffold carries the shipped agent providers, in canonical order, and no trace of the others."""
    for agent_provider in AGENT_PROVIDERS:
        for relative in provider_files(agent_provider):
            assert (Path(relative) in files) == (agent_provider in shipped), relative
    for relative in INTELLIGENCE:
        assert (Path(relative) in files) == bool(shipped), relative
    cloned = {url.rsplit("/", 1)[-1] for url in references} - {"amplifier-smart-tools", "agentskills", *APP_REFERENCES}
    assert cloned == {REFERENCES[agent_provider] for agent_provider in shipped}

    pyproject = (root / "pyproject.toml").read_text(encoding="utf-8")
    schemas = (root / "src/release_notes/schemas.py").read_text(encoding="utf-8")
    if shipped:
        assert f'"{NAME}[{",".join(shipped)}]"' in pyproject
        assert (
            f"AgentProvider = Literal[{', '.join(json.dumps(agent_provider) for agent_provider in shipped)}]" in schemas
        )
    else:
        assert not (root / "src/release_notes/intelligence").exists()
        assert "[project.optional-dependencies]" not in pyproject
        assert "jsonschema" not in pyproject
        assert "AgentProvider" not in schemas
        assert "DEFAULT_INTELLIGENCE_MODELS" not in schemas
        assert "INTELLIGENCE_MODELS" not in schemas
        for relative in ("src/release_notes/lib.py", "src/release_notes/cli.py", "src/release_notes/core/skill.py"):
            assert "intelligence_models" not in (root / relative).read_text(encoding="utf-8"), relative
        for relative in ("README.md", "docs/01-library.md", "docs/02-cli.md"):
            assert "list-intelligence-models" not in (root / relative).read_text(encoding="utf-8"), relative
    for agent_provider in AGENT_PROVIDERS:
        if agent_provider not in shipped:
            for relative in PROSE:
                assert f"`{agent_provider}`" not in (root / relative).read_text(encoding="utf-8"), relative


def frontmatter(content: str) -> dict[str, Any]:
    """The YAML between a document's opening `---` lines, or nothing when it has none."""
    if not content.startswith("---\n"):
        return {}
    return yaml.safe_load(content.split("---", 2)[1]) or {}


def commit_file(repository: Path, name: str) -> str:
    """Commit one new file and return the commit it made."""
    (repository / name).write_text(name, encoding="utf-8")
    passes(["git", "add", name], repository)
    passes(["git", "commit", "-m", f"Add {name}"], repository)
    return run(["git", "rev-parse", "HEAD"], repository).stdout.strip()


def assert_setup_for_dev_clones_then_updates_references(root: Path, workspace: Path) -> None:
    """The setup script clones a missing reference, then moves it to a later commit without losing local files."""
    spec = importlib.util.spec_from_file_location("setup_for_dev", root / "setup-for-dev.py")
    assert spec is not None
    assert spec.loader is not None
    setup = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(setup)
    upstream = workspace / "upstream"
    upstream.mkdir(parents=True)
    passes(["git", "init", "--initial-branch=main"], upstream)
    references = workspace / "reference"
    # A file URL, because git ignores `--depth` when cloning a plain local path.
    setup.__dict__.update(REFERENCE_ROOT=references, REFERENCES=[upstream.as_uri()])
    clone = references / "upstream"

    first = commit_file(upstream, "first.txt")
    setup.clone_or_update_references()
    assert run(["git", "rev-parse", "HEAD"], clone).stdout.strip() == first

    (clone / "local.txt").write_text("kept", encoding="utf-8")
    second = commit_file(upstream, "second.txt")
    setup.clone_or_update_references()
    assert run(["git", "rev-parse", "HEAD"], clone).stdout.strip() == second
    assert (clone / "second.txt").is_file()
    assert (clone / "local.txt").read_text(encoding="utf-8") == "kept"


def conforms(root: Path, skipped: int = 0) -> None:
    """The tool's own checks pass, it is still as committed, and the spec's conformance kit passes it."""
    passes(["prek", "run", "--all-files"], root)
    tests = run(["uv", "run", "pytest"], root)
    assert tests.returncode == 0, f"{tests.stdout}\n{tests.stderr}"
    # A new tool's test run is clean, so a deprecation a developer sees there is one their own change brought.
    assert "PytestDeprecationWarning" not in tests.stdout + tests.stderr
    assert run(["git", "status", "--porcelain"], root).stdout.strip() == ""
    kit = Path("reference") / "amplifier-smart-tools" / "conformance" / "run.py"
    conformance = run(["uv", "run", "--", "uv", "run", "--no-project", str(kit), ".", "--json-only"], root)
    verdict = json.loads(conformance.stdout)
    assert conformance.returncode == 0, conformance.stderr
    assert verdict["verdict"] == "PASS", verdict["failed_rules"]
    assert verdict["counts"]["skip"] == skipped, verdict


def test_init_produces_a_conforming_committed_tool_without_an_app_that_passes_at_its_floors(tmp_path: Path) -> None:
    root = tmp_path / NAME
    result = init(NAME, DESCRIPTION, directory=root, skill=True)

    assert result.root == root.resolve()
    for relative in SPEC_REQUIRED + SHIPPED_ALONGSIDE:
        assert Path(relative) in result.files, relative
        assert (root / relative).is_file(), relative
    assert_ships_only(root, result.files, result.references, list(AGENT_PROVIDERS))

    committed = run(["git", "ls-files"], root).stdout.split()
    assert sorted(committed) == sorted([*(str(file) for file in result.files), "uv.lock"])
    assert len(run(["git", "log", "--oneline"], root).stdout.strip().splitlines()) == 1
    assert run(["git", "remote"], root).stdout.strip() == ""

    placeholder = f"https://github.com/<owner>/{NAME}"
    for relative in ("README.md", "pyproject.toml", "src/release_notes/SMART_TOOL.md", f"skills/{NAME}/SKILL.md"):
        assert placeholder in (root / relative).read_text(encoding="utf-8"), relative
    assert f"placeholder {placeholder}" in result.output_message
    assert "git remote add origin <url>" in result.output_message

    for relative in committed:
        content = (root / relative).read_text(encoding="utf-8")
        assert not any(trace in content for trace in CREATOR_TRACES), relative
        assert "license" not in frontmatter(content), relative
    assert not list(root.glob("LICENSE*"))

    skill_files = [file for file in result.files if file.name.startswith("skill_") and file.suffix == ".md"]
    assert skill_files
    assert all(file.parent.name == "skills" for file in skill_files), skill_files

    contributing = (root / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert 'exclude-newer = "7 days"' in (root / "pyproject.toml").read_text(encoding="utf-8")
    assert run(["git", "check-ignore", "--no-index", "-q", "_site/index.html"], root).returncode == 0
    assert run(["git", "check-ignore", "--no-index", "-q", "site/index.html"], root).returncode == 1
    assert_setup_for_dev_clones_then_updates_references(root, tmp_path / "setup-for-dev")

    assert sorted(path.name for path in (root / "reference").iterdir()) == sorted(
        url.rsplit("/", 1)[-1] for url in result.references
    )
    assert f"Scaffolded {NAME} at {root}" in result.output_message
    assert f"{len(result.files)} files written" in result.output_message
    assert all(url in result.output_message for url in result.references)

    assert not any(
        (root / relative).exists() for relative in ("app", "build-app.py", APP_STATIC, "src/release_notes/adapters")
    )
    assert not set(APP_REFERENCES) & {url.rsplit("/", 1)[-1] for url in result.references}
    assert not set(APP_PYTHON) & {str(file) for file in result.files}
    assert "node_modules" not in (root / ".gitignore").read_text(encoding="utf-8")
    assert "build-app.py" not in (root / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    pyproject = (root / "pyproject.toml").read_text(encoding="utf-8")
    assert not any(f'"{dependency}>=' in pyproject for dependency in APP_DEPENDENCIES)
    for relative in ("src/release_notes/lib.py", "src/release_notes/cli.py", "src/release_notes/core/skill.py"):
        content = (root / relative).read_text(encoding="utf-8")
        traces = ("app_server", "app_view", "mcp_adapter", "skill_app", "skill_mcp")
        assert not any(trace in content for trace in traces), relative
    for relative in (
        "README.md",
        "AGENTS.md",
        "docs/00-vision.md",
        "docs/02-cli.md",
        "src/release_notes/SMART_TOOL.md",
    ):
        assert "MCP App" not in (root / relative).read_text(encoding="utf-8"), relative
    assert "uv run release-notes app" not in result.output_message
    for command in ("app", "mcp"):
        assert run(["uv", "run", NAME, command, "-h"], root).returncode == 2, command

    invoked = run(["uv", "run", NAME, "manifest"], root)
    assert invoked.returncode == 0, invoked.stderr
    manifest = json.loads(invoked.stdout)
    assert (manifest["name"], manifest["version"], manifest["description"]) == (NAME, "0.1.0", DESCRIPTION)
    conforms(root)

    floors_run = contributing.split("Verify the floors in a throwaway copy of the repository:", 1)[1]
    for command in floors_run.split("```bash\n", 1)[1].split("```", 1)[0].splitlines():
        passes(command.split(), root)
    floors = {
        sdk.requirement.split(">=", 1)[0]: sdk.requirement.split(">=", 1)[1].split(",", 1)[0]
        for sdk in AGENT_PROVIDER_SDKS.values()
        if ">=" in sdk.requirement
    }
    assert floors
    script = (
        "import json, sys; from importlib.metadata import version; "
        "print(json.dumps({name: version(name) for name in sys.argv[1:]}))"
    )
    installed = run(["uv", "run", "--frozen", "python", "-c", script, *floors], root)
    assert installed.returncode == 0, installed.stderr
    assert json.loads(installed.stdout) == floors


def test_init_with_a_subset_and_a_repository_ships_only_those_agent_providers_and_installs_from_it(
    tmp_path: Path,
) -> None:
    root = tmp_path / NAME
    repository = "https://github.com/example/release-notes"
    result = init(
        NAME,
        DESCRIPTION,
        directory=root,
        skill=True,
        agent_providers=["claude", "copilot"],
        repository=f"{repository}.git",
    )

    assert_ships_only(root, result.files, result.references, ["copilot", "claude"])
    assert run(["git", "remote", "get-url", "origin"], root).stdout.strip() == repository
    assert f"whose origin is {repository}" in result.output_message
    assert "git push -u origin main" in result.output_message

    readme = (root / "README.md").read_text(encoding="utf-8")
    assert f'uv tool install "{NAME}[all | copilot | claude] @ git+{repository}"' in readme
    assert "npx skills add example/release-notes" in readme
    assert f"uv tool upgrade {NAME}" in readme
    assert f"uv tool uninstall {NAME}" in readme
    for relative in ("README.md", "src/release_notes/SMART_TOOL.md", f"skills/{NAME}/SKILL.md"):
        assert f'uv add "{NAME}[all] @ git+{repository}"' in (root / relative).read_text(encoding="utf-8"), relative
    assert "github.com/<owner>/" not in "".join(
        (root / relative).read_text(encoding="utf-8") for relative in result.files
    )
    assert f"repository: {repository}" in (root / f"skills/{NAME}/SKILL.md").read_text(encoding="utf-8")
    assert f'Repository = "{repository}"' in (root / "pyproject.toml").read_text(encoding="utf-8")

    header = run(["uv", "run", NAME, "--help"], root).stdout.splitlines()
    assert (header[2], header[3]) == (f"Repository: {repository}", "Version: 0.1.0")
    capability_skill = run(["uv", "run", NAME, "manifest", "--help"], root).stdout
    assert f'<skill_content name="{NAME} manifest">' in capability_skill
    assert "`manifest` prints the tool's manifest as JSON." in capability_skill
    assert "Usage:" in run(["uv", "run", NAME, "manifest", "-h"], root).stdout
    assert run(["uv", "run", NAME, "--version"], root).stdout == f"{NAME} 0.1.0\n"
    resolves = "from release_notes.intelligence.interface import resolve_intelligence; resolve_intelligence('{}')"
    for agent_provider in ("copilot", "claude"):
        passes(["uv", "run", "python", "-c", resolves.format(agent_provider)], root)
    passes(["prek", "run", "--all-files"], root)
    passes(["uv", "run", "pytest"], root)
    assert run(["git", "status", "--porcelain"], root).stdout.strip() == ""


def test_init_with_an_mcp_app_and_no_agent_providers_ships_a_working_app_built_into_the_first_commit(
    tmp_path: Path,
) -> None:
    root = tmp_path / NAME
    result = init(NAME, DESCRIPTION, directory=root, agent_providers=[], mcp_app=True)

    assert_ships_only(root, result.files, result.references, [])
    assert "with no agent provider" in result.output_message

    for relative in APP_FRONTEND:
        assert Path(relative) in result.files, relative
        assert (root / relative).is_file(), relative
    view = root / APP_STATIC / "view" / "mcp_app.html"
    for built in (view, root / APP_STATIC / "host" / "index.html", root / APP_STATIC / "host" / "sandbox.html"):
        assert built.is_file(), built
    html = view.read_text(encoding="utf-8")
    assert re.search(r"<script[^>]*\ssrc=", html) is None
    assert re.search(r"<link[^>]*\shref=", html) is None
    assert "<style" in html
    assert "read_version" in html

    committed = run(["git", "ls-files"], root).stdout.split()
    assert str(APP_STATIC / "view" / "mcp_app.html") in committed
    assert str(APP_STATIC / "host" / "index.html") in committed
    assert len(run(["git", "log", "--oneline"], root).stdout.strip().splitlines()) == 1
    assert run(["git", "status", "--porcelain"], root).stdout.strip() == ""

    for relative in committed:
        content = (root / relative).read_text(encoding="utf-8")
        assert "{%" not in content, relative
        unrendered = set(re.findall(r"\{\{\s*\w+\s*\}\}", content))
        filled = (
            set(RUNTIME_PLACEHOLDERS.values())
            if relative == APP_SERVER
            else {RUNTIME_PLACEHOLDERS.get(Path(relative).name)}
        )
        assert unrendered <= filled, relative
        for url in scaffold.MCP_APP_EXAMPLE_REPOSITORIES:
            content = content.replace(url, "")
        assert not any(tool in content for tool in OTHER_TOOLS), relative
    for page, placeholder in RUNTIME_PLACEHOLDERS.items():
        assert placeholder in (root / "app" / page).read_text(encoding="utf-8"), page
        assert placeholder in (root / APP_STATIC / "host" / page).read_text(encoding="utf-8"), page
    assert f'<meta name="{NAME}-sandbox-port"' in (root / "app" / "index.html").read_text(encoding="utf-8")
    assert f'<meta name="{NAME}-host-port"' in (root / "app" / "sandbox.html").read_text(encoding="utf-8")
    assert f'"ui://{NAME}/app"' in (root / "app" / "host" / "host.ts").read_text(encoding="utf-8")

    cloned = {url.rsplit("/", 1)[-1] for url in result.references}
    assert set(APP_REFERENCES) <= cloned
    assert set(APP_REFERENCES) <= {path.name for path in (root / "reference").iterdir()}
    assert run(["git", "check-ignore", "--no-index", "-q", "app/node_modules/.modules.yaml"], root).returncode == 0
    assert "uv run build-app.py build build:view" in (root / ".pre-commit-config.yaml").read_text(encoding="utf-8")

    passes(["pnpm", "check"], root / "app")
    assert run(["git", "status", "--porcelain"], root).stdout.strip() == ""

    for relative in APP_PYTHON:
        assert Path(relative) in result.files, relative
        assert (root / relative).is_file(), relative
    pyproject = (root / "pyproject.toml").read_text(encoding="utf-8")
    for requirement in scaffold.MCP_APP_DEPENDENCIES:
        assert f'"{requirement}",' in pyproject, requirement
    for command, opening in (("app", "`app` serves"), ("mcp", "`mcp` runs")):
        capability_skill = run(["uv", "run", NAME, command, "--help"], root)
        assert capability_skill.returncode == 0, capability_skill.stderr
        assert capability_skill.stdout.startswith(f'<skill_content name="{NAME} {command}">')
        assert opening in capability_skill.stdout
    tool_skill = run(["uv", "run", NAME, "--help"], root).stdout
    assert all(f"- `{command}` [deterministic]" in tool_skill for command in ("app", "mcp"))
    invoked = run(["uv", "run", NAME, "manifest"], root)
    assert invoked.returncode == 0, invoked.stderr
    manifest = json.loads(invoked.stdout)
    assert (manifest["name"], manifest["version"], manifest["requires"]) == (NAME, "0.1.0", [])
    assert f"`uv run {NAME} app` opens it" in result.output_message

    # With no agent provider the manifest requires nothing, so the kit has no `requires` entry to check.
    conforms(root, skipped=1)


def test_init_scaffolds_beside_a_project_s_own_skills_and_leaves_them_uncommitted(tmp_path: Path) -> None:
    root = tmp_path / NAME
    kept = root / ".agents" / "skills" / "designing-a-smart-tool" / "SKILL.md"
    kept.parent.mkdir(parents=True)
    kept.write_text("---\nname: designing-a-smart-tool\n---\n", encoding="utf-8")

    result = init(NAME, DESCRIPTION, directory=root, agent_providers=[])

    assert result.not_written == []
    assert "left as they were" not in result.output_message
    assert "committed to a new git repository with no remote" in result.output_message
    assert "git push -u origin main" in result.output_message
    committed = run(["git", "ls-files"], root).stdout.split()
    assert sorted(committed) == sorted([*(str(file) for file in result.files), "uv.lock"])
    assert run(["git", "status", "--porcelain"], root).stdout == "?? .agents/\n"
    assert kept.read_text(encoding="utf-8") == "---\nname: designing-a-smart-tool\n---\n"
    invoked = run(["uv", "run", NAME, "manifest"], root)
    assert invoked.returncode == 0, invoked.stderr
    assert json.loads(invoked.stdout)["name"] == NAME


def test_init_in_a_repository_leaves_its_files_history_and_uncommitted_changes_as_they_were(tmp_path: Path) -> None:
    root = tmp_path / NAME
    root.mkdir()
    origin = "https://github.com/example/kept"
    passes(["git", "init", "--initial-branch=trunk"], root)
    passes(["git", "remote", "add", "origin", origin], root)
    first = commit_file(root, "notes.md")
    (root / "notes.md").write_text("modified", encoding="utf-8")
    (root / "staged.md").write_text("staged", encoding="utf-8")
    passes(["git", "add", "staged.md"], root)
    readme = b"# Kept\r\nWritten before init.\n"
    (root / "README.md").write_bytes(readme)
    (root / "ideas with a space.txt").write_text("unrelated", encoding="utf-8")

    result = init(NAME, DESCRIPTION, directory=root, agent_providers=[], skill=True, repository=f"{origin}-tool")

    assert result.not_written == [Path("README.md")]
    assert (root / "README.md").read_bytes() == readme
    for relative in SPEC_REQUIRED + SHIPPED_ALONGSIDE:
        if relative != "README.md":
            assert Path(relative) in result.files, relative
            assert (root / relative).is_file(), relative
    assert "left as they were, since they were already there, and not committed:\n    README.md\n" in (
        result.output_message
    )
    assert f"committed to the git repository already there whose origin is {origin}" in result.output_message
    assert "git push -u origin trunk" in result.output_message

    assert run(["git", "branch", "--show-current"], root).stdout.strip() == "trunk"
    assert run(["git", "remote", "get-url", "origin"], root).stdout.strip() == origin
    assert run(["git", "rev-parse", "HEAD~1"], root).stdout.strip() == first
    scaffolded = run(["git", "show", "--name-only", "--format=", "HEAD"], root).stdout.split("\n")
    assert sorted(filter(None, scaffolded)) == sorted([*(str(file) for file in result.files), "uv.lock"])
    assert run(["git", "diff", "--name-only"], root).stdout == "notes.md\n"
    assert (root / "notes.md").read_text(encoding="utf-8") == "modified"
    assert run(["git", "diff", "--cached", "--name-only"], root).stdout == "staged.md\n"
    untracked = run(["git", "ls-files", "--others", "--exclude-standard"], root).stdout.splitlines()
    assert untracked == ["README.md", "ideas with a space.txt"]


def test_a_failed_step_after_files_were_left_as_they_were_names_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / NAME
    root.mkdir()
    (root / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    real = subprocess.run

    def fails_to_sync(command: list[str], **keywords: Any) -> subprocess.CompletedProcess[str]:
        if command[:2] == ["uv", "sync"]:
            return subprocess.CompletedProcess(command, 1, "", "No `project.name` found.")
        return real(command, **keywords)

    monkeypatch.setattr(scaffold.subprocess, "run", fails_to_sync)

    with pytest.raises(SmartToolCreatorError) as failure:
        init(NAME, DESCRIPTION, directory=root, agent_providers=[])

    assert failure.value.code == "init-step-failed"
    assert failure.value.message.endswith(
        f"{root} already held these files, which init left as they were; any of them may be the cause: pyproject.toml."
    )
    assert f"Remove what init added to {root}, keeping what was there before" in failure.value.remedy
    assert (root / "pyproject.toml").read_text(encoding="utf-8") == "[project]\n"


def test_the_templates_name_no_other_tool() -> None:
    agents = scaffold.TEMPLATES_ROOT / "uv-python" / "base" / "AGENTS.md.liquid"
    for template in scaffold.TEMPLATES_ROOT.rglob("*"):
        if template.is_file():
            content = template.read_text(encoding="utf-8")
            if template == agents:
                for url in scaffold.MCP_APP_EXAMPLE_REPOSITORIES:
                    assert content.count(url) == 1, url
                    content = content.replace(url, "")
            assert not any(tool in content for tool in OTHER_TOOLS), template


@pytest.mark.parametrize(
    ("name", "description", "keywords", "condition", "code"),
    [
        ("Release Notes", DESCRIPTION, {}, None, "invalid-tool-name"),
        (NAME, "  ", {}, None, "missing-description"),
        (NAME, DESCRIPTION, {"repository": "git@github.com:example/release-notes.git"}, None, "invalid-repository-url"),
        (NAME, DESCRIPTION, {"agent_providers": ["gemini"]}, None, "unknown-agent-provider"),
        (NAME, DESCRIPTION, {"agent_providers": ["codex", "copilot", "codex"]}, None, "repeated-agent-provider"),
        (NAME, DESCRIPTION, {}, "a-file", "directory-is-a-file"),
        (NAME, DESCRIPTION, {}, "git", "git-not-installed"),
        (NAME, DESCRIPTION, {}, "uv", "uv-not-installed"),
        (NAME, DESCRIPTION, {"agent_providers": [], "mcp_app": True}, "pnpm", "pnpm-not-installed"),
        (NAME, DESCRIPTION, {}, "no-git-identity", "git-identity-missing"),
    ],
)
def test_init_refuses_what_it_cannot_scaffold_by_name_before_writing_anything(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    description: str,
    keywords: dict[str, Any],
    condition: str | None,
    code: str,
) -> None:
    root = tmp_path / NAME
    which = shutil.which
    match condition:
        case "a-file":
            root.write_text("", encoding="utf-8")
        case "no-git-identity":
            monkeypatch.setattr(
                scaffold.subprocess, "run", lambda command, **_: subprocess.CompletedProcess(command, 1, "", "")
            )
        case "git" | "uv" | "pnpm":
            monkeypatch.setattr(
                shutil, "which", lambda executable: None if executable == condition else which(executable)
            )
    before = sorted(tmp_path.rglob("*"))

    with pytest.raises(SmartToolCreatorError) as failure:
        init(name, description, directory=root, **keywords)

    assert (failure.value.code, bool(failure.value.message), bool(failure.value.remedy)) == (code, True, True)
    assert sorted(tmp_path.rglob("*")) == before


@pytest.mark.parametrize(
    ("arguments", "received"),
    [
        ([], {"agent_providers": None, "mcp_app": False}),
        (
            ["--agent-provider", "claude", "--agent-provider", "codex", "--mcp-app"],
            {"agent_providers": ["claude", "codex"], "mcp_app": True},
        ),
        (["--no-agent-providers"], {"agent_providers": []}),
        (["--agent-provider", "codex", "--no-agent-providers"], None),
        (["--agent-provider", "gemini"], None),
    ],
    ids=["omitted", "repeated-with-app", "none", "both", "unknown"],
)
def test_the_cli_passes_init_s_options_through_refuses_bad_ones_and_prints_a_failure_to_stderr(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    arguments: list[str],
    received: dict[str, Any] | None,
) -> None:
    passed: dict[str, object] = {}

    def refuses(*positional: object, **keywords: object) -> object:
        passed.update(keywords)
        raise SmartToolCreatorError(code="stopped", message="Stopped after the arguments were read.", remedy="Fix it.")

    monkeypatch.setattr("smart_tool_creator.lib.init", refuses)
    monkeypatch.setattr(sys, "argv", ["smart-tool-creator", "init", NAME, "--description", DESCRIPTION, *arguments])

    if received is None:
        with pytest.raises(SystemExit) as usage:
            main()
        assert (usage.value.code, passed) == (2, {})
        return
    assert main() == 1
    assert {name: passed[name] for name in received} == received
    assert capsys.readouterr() == ("", "Stopped after the arguments were read. Fix it.\n")
