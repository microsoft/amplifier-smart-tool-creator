from pathlib import Path
import re
import shutil
import subprocess
import tomllib
import zipfile

import pytest
import typer
from typer.testing import CliRunner
import yaml

from smart_tool_creator import lib
from smart_tool_creator.capabilities.init.scaffold import MCP_APP_DEPENDENCIES
from smart_tool_creator.cli import app
from smart_tool_creator.core import skill as skill_module
from smart_tool_creator.core.skill import CAPABILITIES, ENVIRONMENT, SKILL_VARIABLES
from smart_tool_creator.lib import (
    capability_skill_resources,
    load_manifest,
    repository_url,
    skill,
    skill_directory,
    skill_resources,
    version,
)
from smart_tool_creator.schemas import DEFAULT_INTELLIGENCE_MODELS, DEFAULT_REVIEW_MODELS, SmartToolCreatorError

DISTRIBUTION_ROOT = Path(__file__).parents[1]
# What the init skill tells an agent to fill in when it renders the app templates by hand.
APP_TEMPLATE_VARIABLES = {"name", "package", "title", "error_class"}
AGENT_SKILLS = ("researching-a-domain", "designing-a-smart-tool", "building-capabilities")

runner = CliRunner()


def test_the_tool_s_skill_is_a_wrapped_router_naming_every_capability() -> None:
    document = skill()
    body = load_manifest().body

    assert document.startswith('<skill_content name="smart-tool-creator">')
    assert document.endswith("</skill_content>")
    assert "# smart-tool-creator" in document
    assert body in document
    assert not body.startswith("#")
    assert "## Scaffolding a new smart tool" not in body
    assert "Each has its own skill: `smart-tool-creator <capability> --help`." in document
    for capability in CAPABILITIES:
        kind = "model-backed" if capability.model_backed else "deterministic"
        assert f"- `{capability.name}` [{kind}] -- {capability.summary}" in document


def test_every_skill_s_header_names_its_directory_the_declared_repository_and_the_version() -> None:
    declared = tomllib.loads((DISTRIBUTION_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["urls"]
    expected = [
        f"Repository: {declared['Repository']}",
        f"Version: {version()}",
        "Relative paths in this skill are relative to the skill directory.",
    ]

    assert repository_url() == declared["Repository"]
    assert load_manifest().version == version()
    for name in [None, *(capability.name for capability in CAPABILITIES)]:
        header = skill(name).splitlines()
        assert header[1].startswith("Skill directory: ")
        assert header[2:5] == expected


def test_every_skill_resource_ships_under_the_skill_directory() -> None:
    root = skill_directory()
    lines = [line.strip() for line in skill().splitlines()]
    listed = lines[lines.index("<skill_resources>") + 1 : lines.index("</skill_resources>")]
    resources = [line.removeprefix("<file>").removesuffix("</file>") for line in listed]

    assert resources
    assert resources == skill_resources()
    assert (root / "SMART_TOOL.md").is_file()
    for resource in resources:
        assert (root / resource).is_file()
    for capability in CAPABILITIES:
        assert (root / capability.skill).is_file()
        assert capability_skill_resources(capability.name) == list(capability.resources)
        for resource in capability.resources:
            assert (root / resource).exists()


def test_every_capability_skill_is_its_markdown_in_the_tool_s_shape_with_its_default_models_from_the_code() -> None:
    for capability in CAPABILITIES:
        document = skill(capability.name)
        text = (skill_directory() / capability.skill).read_text(encoding="utf-8")
        if capability.skill.endswith("/SKILL.md"):
            body = text.split("---", 2)[2].strip()
        else:
            body = ENVIRONMENT.render(text, **SKILL_VARIABLES).strip()
        kind = "Model-backed." if capability.model_backed else "Deterministic."

        assert document.startswith(f'<skill_content name="smart-tool-creator {capability.name}">')
        assert f"# smart-tool-creator {capability.name}" in document
        assert kind in document
        assert body in document
        assert document.endswith("</skill_content>")
        if not capability.resources:
            assert "<skill_resources>" not in document
    for name, defaults in (
        ("build-smart-tool", DEFAULT_INTELLIGENCE_MODELS),
        ("check-spec-adherence", DEFAULT_REVIEW_MODELS),
        ("check-best-practices", DEFAULT_REVIEW_MODELS),
        ("review-smart-tool", DEFAULT_REVIEW_MODELS),
    ):
        rendered = skill(name)
        assert ("{{" in rendered, "{%" in rendered) == (False, False)
        for model in defaults.values():
            assert f"`{model}`" in rendered


def test_each_agent_skill_ships_with_its_name_and_no_liquid_and_its_command_prints_it_without_frontmatter() -> None:
    root = skill_directory() / "skills"

    assert sorted(path.parent.name for path in root.glob("*/SKILL.md")) == sorted(AGENT_SKILLS)
    for name in AGENT_SKILLS:
        text = (root / name / "SKILL.md").read_text(encoding="utf-8")
        _, frontmatter, body = text.split("---", 2)
        metadata = yaml.safe_load(frontmatter)
        command = f"{name}-skill"
        printed = runner.invoke(app, [command])
        from_library = getattr(lib, command.replace("-", "_"))()

        assert text.startswith("---\n")
        assert (metadata["name"], bool(metadata["description"])) == (name, True)
        assert ("{{" in text, "{%" in text) == (False, False)
        assert printed.exit_code == 0
        assert printed.stdout.strip() == from_library == skill(command)
        assert f"Deterministic.\n\n{body.strip()}\n</skill_content>" in from_library
        assert f"name: {name}" not in from_library


def test_an_unknown_capability_and_a_path_the_package_does_not_ship_are_named_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(SmartToolCreatorError) as unknown:
        skill("nope")
    init = skill_module.capability("init")
    missing = "capabilities/init/templates/uv-python/missing"
    monkeypatch.setattr(skill_module, "CAPABILITIES", (init._replace(resources=(*init.resources, missing)),))
    with pytest.raises(SmartToolCreatorError) as unshipped:
        skill("init")

    assert (unknown.value.code, "'nope'" in unknown.value.message) == ("unknown-capability", True)
    for capability in CAPABILITIES:
        assert capability.name in unknown.value.remedy
    assert (unshipped.value.code, missing in unshipped.value.message) == ("skill-file-missing", True)


def test_init_help_says_when_to_add_an_mcp_app_and_names_the_templates_and_the_variables_they_need() -> None:
    result = runner.invoke(app, ["init", "--help"])
    root = skill_directory()
    layer = root / "capabilities/init/templates/uv-python/mcp-app"
    used: set[str] = set()
    for template in layer.rglob("*.liquid"):
        text = re.sub(r"{%-? raw -?%}.*?{%-? endraw -?%}", "", template.read_text(encoding="utf-8"), flags=re.DOTALL)
        assert "{%" not in text, template
        used |= set(re.findall(r"{{-?\s*(\w+)\s*-?}}", text))

    assert result.exit_code == 0
    assert "## When to add an MCP App" in result.stdout
    assert "uv add " + " ".join(f'"{dependency}"' for dependency in MCP_APP_DEPENDENCIES) in result.stdout
    for template in ("mcp-app", "base"):
        resource = f"capabilities/init/templates/uv-python/{template}"
        assert f"<file>{resource}</file>" in result.stdout
        assert (root / resource).is_dir()
    assert used == APP_TEMPLATE_VARIABLES
    for variable in APP_TEMPLATE_VARIABLES:
        assert f"`{{{{ {variable} }}}}`" in result.stdout


def test_the_wheel_ships_every_template_the_init_skill_names(tmp_path: Path) -> None:
    uv = shutil.which("uv")
    assert uv is not None
    built = subprocess.run(
        [uv, "build", "--wheel", "--out-dir", str(tmp_path), str(DISTRIBUTION_ROOT)], capture_output=True, text=True
    )
    assert built.returncode == 0, built.stderr
    [wheel] = tmp_path.glob("*.whl")
    with zipfile.ZipFile(wheel) as archive:
        shipped = set(archive.namelist())

    root = skill_directory()
    for resource in capability_skill_resources("init"):
        templates = [
            path for path in (root / resource).rglob("*") if path.is_file() and "__pycache__" not in path.parts
        ]
        assert templates
        for template in templates:
            assert f"smart_tool_creator/{template.relative_to(root).as_posix()}" in shipped


def test_help_prints_the_skill_and_short_help_the_terse_summary_for_the_tool_and_every_command() -> None:
    assert runner.invoke(app, ["--help"]).stdout.strip() == skill()
    for arguments in (["-h"], []):
        terse = runner.invoke(app, arguments).stdout
        assert "<skill_content" not in terse
        assert "manifest" in terse
    for capability in CAPABILITIES:
        helped = runner.invoke(app, [capability.name, "--help"])
        short = runner.invoke(app, [capability.name, "-h"])
        assert (helped.exit_code, short.exit_code) == (0, 0)
        assert helped.stdout.strip() == skill(capability.name)
        assert "Usage:" in short.stdout
        assert "<skill_content" not in short.stdout


def test_the_cli_exposes_exactly_the_capabilities_and_each_skill_documents_every_argument() -> None:
    commands = typer.main.get_group(app).commands

    assert set(commands) == {capability.name for capability in CAPABILITIES}
    for capability in CAPABILITIES:
        document = skill(capability.name)
        for parameter in commands[capability.name].get_params(typer.Context(commands[capability.name])):
            names = [name for name in parameter.opts if name.startswith("-")]
            if not names:
                assert parameter.name is not None
                assert parameter.name.upper() in document
            for name in names:
                assert name in document or name in {"-h", "--help"}


@pytest.mark.parametrize("flag", ["--version", "-V"])
def test_version_prints_the_distribution_and_its_installed_version(flag: str) -> None:
    result = runner.invoke(app, [flag])

    assert result.exit_code == 0
    assert result.output == f"amplifier-smart-tool-creator {version()}\n"
