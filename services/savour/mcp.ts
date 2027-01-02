import { z } from "zod/v4";
import { apply, Problem, tools } from "./db/actions";
import type { Store } from "./db/store";

// Registration and dispatch use the same closed set. The Mac editor has other operations.
const definitions = Object.entries(tools).filter(([, tool]) => tool.readOnly).map(([name, tool]) => {
  const { $schema, ...inputSchema } = z.toJSONSchema(tool.schema, { io: "input" });
  return {
    name, description: tool.description, inputSchema,
    annotations: { readOnlyHint: true, destructiveHint: false, openWorldHint: false, idempotentHint: true },
  };
});
const info = { capabilities: { tools: {} }, serverInfo: { name: "savour", version: "1.0.0" } };
const versions = ["2025-11-25", "2025-06-18", "2025-03-26"];
const request = z.object({
  jsonrpc: z.literal("2.0"), id: z.union([z.string(), z.number()]).optional(),
  method: z.string(), params: z.record(z.string(), z.unknown()).optional(),
});

export function rpc(body: string, store: Store) {
  let id: string | number | null = null;
  const fail = (code: number, message: string) => ({ jsonrpc: "2.0", id, error: { code, message } });
  const reply = (result: unknown) => ({ jsonrpc: "2.0", id, result });
  let value;
  try {
    value = JSON.parse(body);
  } catch {
    return fail(-32700, "Parse error");
  }
  const call = request.safeParse(value);
  if (!call.success) return fail(-32600, "Invalid request");
  if (call.data.id === undefined) return null;
  id = call.data.id;
  const params = call.data.params ?? {};
  switch (call.data.method) {
    case "server/discover":
      return reply({ ...info, supportedVersions: ["2026-07-28"] });
    case "initialize": {
      const offered = params.protocolVersion;
      const protocolVersion = typeof offered === "string" && versions.includes(offered) ? offered : versions[0];
      return reply({ ...info, protocolVersion });
    }
    case "ping":
      return reply({});
    case "tools/list":
      return reply({ tools: definitions });
    case "tools/call": {
      const { name } = params;
      if (typeof name !== "string" || !definitions.some((t) => t.name === name))
        return fail(-32602, "Unknown read-only tool");
      const args = params.arguments === undefined ? {} : params.arguments;
      if (!args || typeof args !== "object" || Array.isArray(args)) return fail(-32602, "Expected an arguments object");
      try {
        const { result } = apply(store.load(), { name, arguments: args as Record<string, unknown> });
        return reply({ content: [{ type: "text", text: JSON.stringify(result) }] });
      } catch (error) {
        if (!(error instanceof Problem)) return fail(-32603, "Unable to read the library");
        return reply({ isError: true, content: [{ type: "text", text: error.message }] });
      }
    }
    default:
      return fail(-32601, "Method not found");
  }
}
