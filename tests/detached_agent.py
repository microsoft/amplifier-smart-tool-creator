"""The process a detached build runs in, with its agent faked by the script named as its first argument."""

import asyncio
from pathlib import Path
import sys

from test_agent_provider import SESSION, FakeIntelligence, FakeRun, Script, waits_for_steering, works_forever

from smart_tool_creator.capabilities.build_smart_tool import background, capability, record, tooling
from smart_tool_creator.intelligence.schemas import AgentRequest, AgentResult
from smart_tool_creator.schemas import SmartToolCreatorError


async def prints(run: FakeRun) -> AgentResult:
    print("printed by the agent", flush=True)
    print("warned by the agent", file=sys.stderr, flush=True)
    return await waits_for_steering(run)


async def reports(run: FakeRun) -> AgentResult:
    run.emit("message", "Reading the context.")
    await asyncio.sleep(0)
    return AgentResult(text="Built it.", session_id=SESSION)


async def fails(run: FakeRun) -> AgentResult:
    return AgentResult(error="SessionError: model unavailable", session_id=SESSION)


class NotSignedIn(FakeIntelligence):
    def preflight(self) -> None:
        raise SmartToolCreatorError("gh-not-signed-in", "The GitHub CLI is not signed in.", "Run `gh auth login`.")


class CannotStart(FakeIntelligence):
    async def start(self, request: AgentRequest) -> FakeRun:
        raise SmartToolCreatorError("model-not-available", f"{request.model} is not available.", "Pick another.")


SCRIPTS: dict[str, Script] = {
    "prints": prints,
    "reports": reports,
    "fails": fails,
    "waits-for-steering": waits_for_steering,
    "works-forever": works_forever,
}


def command(name: str, builds: Path, tooling_directory: Path) -> list[str]:
    """What runs a detached build with its agent faked by `name`, in place of `capability.BACKGROUND_COMMAND`."""
    return [sys.executable, str(Path(__file__)), name, str(builds), str(tooling_directory)]


def intelligence(name: str) -> FakeIntelligence:
    match name:
        case "not-signed-in":
            return NotSignedIn(reports)
        case "cannot-start":
            return CannotStart(reports)
    return FakeIntelligence(SCRIPTS[name])


if __name__ == "__main__":
    capability.POLL_SECONDS = 0.01
    record.BUILDS_DIRECTORY = Path(sys.argv[2])
    tooling.TOOLING_DIRECTORY = Path(sys.argv[3])
    raise SystemExit(background.main(intelligence(sys.argv[1])))
