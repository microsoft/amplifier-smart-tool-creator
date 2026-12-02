import type { CallToolResult } from "@modelcontextprotocol/client";

import { app } from "@/lib/host";

const READ_VERSION_TOOL = "read_version";

function textOf(result: CallToolResult): string {
  return result.content
    .flatMap((block) => (block.type === "text" ? [block.text] : []))
    .join("\n");
}

/** The tool's version, as its library reports it. */
export async function readVersion(): Promise<string> {
  const result = await app.callServerTool({
    name: READ_VERSION_TOOL,
    arguments: {},
  });
  if (result.isError) {
    throw new Error(textOf(result) || `\`${READ_VERSION_TOOL}\` failed.`);
  }
  const version = (
    result.structuredContent as { version?: unknown } | undefined
  )?.version;
  if (typeof version !== "string") {
    throw new Error(`\`${READ_VERSION_TOOL}\` returned no version.`);
  }
  return version;
}
