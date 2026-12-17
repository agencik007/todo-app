import { APIRequestContext, APIResponse, expect } from '@playwright/test';

import { urls } from './env';

/** The protocol version Claude Code speaks; the server answers each request on its own. */
const PROTOCOL_VERSION = '2025-06-18';

/** One JSON-RPC request to the remote MCP server, sent with `token` as an MCP client would. */
export function mcpRequest(
  request: APIRequestContext,
  token: string | null,
  method: string,
  params: object = {},
): Promise<APIResponse> {
  return request.post(urls.mcp, {
    headers: {
      Accept: 'application/json, text/event-stream',
      'MCP-Protocol-Version': PROTOCOL_VERSION,
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    data: { jsonrpc: '2.0', id: 1, method, params },
  });
}

export interface McpToolResult {
  isError: boolean;
  structuredContent: Record<string, unknown>;
}

/** Connects like an MCP client (initialize), then calls one tool and returns its result. */
export async function callMcpTool(
  request: APIRequestContext,
  token: string,
  name: string,
  args: object,
): Promise<McpToolResult> {
  const initialize = await mcpRequest(request, token, 'initialize', {
    protocolVersion: PROTOCOL_VERSION,
    capabilities: {},
    clientInfo: { name: 'e2e', version: '1' },
  });
  expect(initialize.status(), await initialize.text()).toBe(200);

  const call = await mcpRequest(request, token, 'tools/call', { name, arguments: args });
  expect(call.status(), await call.text()).toBe(200);
  return (await call.json()).result;
}
