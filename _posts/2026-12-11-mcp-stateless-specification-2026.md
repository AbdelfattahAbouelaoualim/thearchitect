---
title: "MCP Goes Stateless: What the 2026-07-28 Specification Changes for Server Architecture"
layout: post
date: 2026-12-11
description: "The 2026-07-28 MCP revision drops sessions and the initialize handshake. What replaces them, what is deprecated, and what it means for load balancing, serverless hosting, auth and migration."
image: "AI.jpg"
cover: "covers/mcp-stateless-specification-2026.svg"
categories: ["Artificial Intelligence", "AI Agents"]
---

The Model Context Protocol (MCP) is the JSON-RPC protocol that lets an AI application (the *host*, through an embedded *client*) call tools, read resources and fetch prompts from external *servers*. Until 2025, an MCP connection looked like a conversation: the client opened a session with an `initialize` handshake, the server remembered what was negotiated, and either side could send requests to the other at any time. That model works well for a local process started over stdio. It works less well for a remote server running as ten replicas behind a load balancer.

The revision published on 28 July 2026, versioned `2026-07-28`, changes this. Sessions are gone, the handshake is gone, and every request now carries everything the server needs to answer it. Server-initiated requests are replaced by a retry pattern, long-running work moves to an extension called Tasks, and three client features (Roots, Sampling, Logging) are deprecated. This is a final release, not a release candidate: the official announcement says the spec "is out" and that all four Tier 1 SDKs support it as of the release day.

This post explains what changed, why it matters for how you host and secure an MCP server, and how to plan a migration from the previous revision, `2025-11-25`. All sources are public and linked at the end, mostly the specification itself and the official MCP blog. I did not deploy or benchmark anything; the code samples are adapted from the specification and are illustrative only.

## 1. Status and timeline

| Item | Status (as of December 2026) |
|---|---|
| Specification `2026-07-28` | Final, released 28 July 2026 |
| Previous revision | `2025-11-25` (now called "legacy" by the spec) |
| Tier 1 SDKs (TypeScript, Python, Go, C#) | Support `2026-07-28` since release day |
| Rust SDK | Supported "in beta" at release, according to the launch post |
| Deprecated features | Still functional for at least twelve months after the revision's release |

Betas of the four Tier 1 SDKs were announced on 29 June 2026. Since then, stable releases have followed. On GitHub, as of 11 December 2026, the latest releases are TypeScript `v2.5.0` (8 December), Python `v2.3.0` (2 October, with `v1.30.0` still published on the 1.x line in September), Go `v1.9.1` (7 December) and C# `v2.4.1` (4 December, with `v1.4.2` on the 1.x line in November). Check each SDK's own release notes for which protocol versions a given release enables by default; the beta announcement noted that TypeScript and Go required an explicit opt-in to the new wire protocol, while C#'s HTTP transport defaulted to the stateless mode.

## 2. The stateless core

### 2.1 No handshake, no session

The changelog lists two linked changes. First, protocol-level sessions and the `Mcp-Session-Id` header are removed from the Streamable HTTP transport. Second, the `initialize` / `notifications/initialized` exchange is removed. Instead, every request carries its context in the `_meta` field of its parameters:

- `io.modelcontextprotocol/protocolVersion`: the protocol version this request uses;
- `io.modelcontextprotocol/clientCapabilities`: what the client supports (elicitation, extensions, and so on);
- `io.modelcontextprotocol/clientInfo`: the client's name and version (a SHOULD, not a MUST).

Servers, in turn, SHOULD put `io.modelcontextprotocol/serverInfo` in each result's `_meta`. A tool call over HTTP now looks like this (adapted from the transport specification):

```http
POST /mcp HTTP/1.1
Host: example.com
Content-Type: application/json
Accept: application/json, text/event-stream
MCP-Protocol-Version: 2026-07-28
Mcp-Method: tools/call
Mcp-Name: get_weather

{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": {
    "name": "get_weather",
    "arguments": { "location": "Seattle, WA" },
    "_meta": {
      "io.modelcontextprotocol/protocolVersion": "2026-07-28",
      "io.modelcontextprotocol/clientInfo": { "name": "ExampleClient", "version": "1.0.0" },
      "io.modelcontextprotocol/clientCapabilities": {}
    }
  }
}
```

### 2.2 Version negotiation per request

Without a handshake, negotiation happens on each request. If the server does not implement the requested version, it returns an `UnsupportedProtocolVersionError` (code `-32022`) whose `data.supported` lists the versions it does accept; the client picks one and retries. A new RPC, `server/discover`, MUST be implemented by servers and returns supported versions, capabilities and server identity. Clients MAY call it up front, but are not required to.

### 2.3 Where state goes instead

The spec does not forbid state; it forbids *implicit* state tied to a connection. The changelog says that servers needing cross-call state "use explicit, server-minted handles passed as ordinary tool arguments". The launch post puts it more directly: "mint an explicit handle from a tool and have the model pass it back as an argument." A shopping cart, a database transaction or a browser session becomes an ID returned by one tool and accepted by the next, with the actual state in a store the server controls.

List endpoints (`tools/list`, `resources/list`, `prompts/list`) also "no longer vary per-connection". A server that used to show different tools depending on what happened earlier in a session now has to express that difference through the caller's identity or explicit arguments.

### 2.4 Other transport changes worth knowing

- **Header mirroring.** Every Streamable HTTP POST MUST carry `MCP-Protocol-Version` and `Mcp-Method`; `tools/call`, `resources/read` and `prompts/get` also carry `Mcp-Name`. Tools can mark parameters with `x-mcp-header` to have them mirrored as `Mcp-Param-{Name}` headers. Servers that read the body MUST reject mismatches between headers and body with `400` and a `HeaderMismatch` error (`-32020`), so a gateway routing on the header and a server executing the body cannot disagree.
- **No GET stream, no resumability.** The standalone GET stream and `Last-Event-ID` resumption are removed. If a response stream breaks, the in-flight request is lost and the client MUST re-issue it with a new request ID. Closing a response stream is now the cancellation signal on HTTP.
- **One subscription stream.** Change notifications (list changes, resource updates) arrive on the response stream of a single long-lived `subscriptions/listen` request, to which clients opt in per notification type. `resources/subscribe` and `resources/unsubscribe` are replaced.
- **Cacheable results.** `server/discover`, the list methods, `resources/read` and `resources/templates/list` MUST return `ttlMs` (a freshness hint) and `cacheScope` (`"public"` or `"private"`, which tells shared intermediaries whether they may cache).
- **Removed methods.** `ping`, `logging/setLevel` and `notifications/roots/list_changed` are removed. Log level is set per request through `io.modelcontextprotocol/logLevel` in `_meta`.

## 3. Multi round-trip requests replace server-initiated requests

In earlier revisions, a server in the middle of a tool call could send its own request to the client: ask the user a question (`elicitation/create`), ask the client's model for a completion (`sampling/createMessage`) or list the client's root directories (`roots/list`). That required a stream held open between the two, and the server instance holding the open stream had to be the one that received the answer.

The **Multi Round-Trip Requests (MRTR)** pattern removes that coupling. The server ends the request with a result of type `input_required`, listing what it needs. The client gathers the answers and sends the *original* request again, with a new JSON-RPC ID, adding the answers. The specification is explicit that "the previous pattern of server-initiated requests is no longer supported. This is a breaking change."

A shortened example of the interim result, adapted from the MRTR page:

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "resultType": "input_required",
    "inputRequests": {
      "github_login": {
        "method": "elicitation/create",
        "params": {
          "mode": "form",
          "message": "Please provide your GitHub username",
          "requestedSchema": {
            "type": "object",
            "properties": { "name": { "type": "string" } },
            "required": ["name"]
          }
        }
      }
    },
    "requestState": "AEAD-protected blob"
  }
}
```

The retry carries `inputResponses` keyed by the same identifiers (`"github_login": {"action": "accept", "content": {"name": "octocat"}}`) and echoes `requestState` unchanged. MRTR is allowed only on `tools/call`, `resources/read` and `prompts/get`. Every result now has a required `resultType` field (`"complete"` or `"input_required"`); clients MUST treat results from older servers that omit it as complete.

The important architectural piece is `requestState`. It is an opaque string the server can use to carry intermediate state through the client, so the instance handling the retry does not need any memory of the first attempt. Because it travels through the client, the spec says servers MUST treat it as attacker-controlled input and, if it influences authorization, resource access or business logic, MUST protect its integrity (for example with HMAC or AEAD). It also recommends binding the state to the authenticated principal, a short expiry and the originating request, and warns that these measures do not guarantee single use: one-time operations must be enforced server-side.

## 4. Tasks: long-running work as an extension

Tasks were an experimental part of the core protocol in the previous revision. In `2026-07-28` they move to an official extension, `io.modelcontextprotocol/tasks`, listed on the extensions page as "Beta, to Core", meaning the intended destination is the core specification.

The flow: a client that declares the extension in its per-request capabilities may receive, instead of a normal result, a `CreateTaskResult` with `resultType: "task"`, a `taskId`, an initial status, a `ttlMs` and a suggested `pollIntervalMs`. The client then polls `tasks/get` until the task reaches a terminal status (`completed`, `failed` or `cancelled`; non-terminal states are `working` and `input_required`). If the task needs input, `tasks/get` returns `inputRequests` and the client answers through the new `tasks/update`. `tasks/cancel` is cooperative. The redesign removed the blocking `tasks/result` method and `tasks/list`, and servers decide per request whether to create a task, without a per-request opt-in from the client.

Two requirements matter for hosting. The task "is durably created before the response is sent", and the client is told to persist task IDs so it can resume polling after a restart. In other words, a task handle is a promise that any replica can answer `tasks/get` later, which means task state lives in shared storage, not in process memory. Optional push updates (`notifications/tasks`) go through `subscriptions/listen`; polling remains the default.

## 5. Deprecations and the new lifecycle policy

The revision introduces a formal feature lifecycle: features are Active, Deprecated or Removed, with a minimum twelve-month deprecation window and a public registry of deprecated features. Under that policy, `2026-07-28` deprecates:

| Feature | Suggested replacement (from the changelog) |
|---|---|
| Roots | Pass directories or files via tool parameters, resource URIs or server configuration |
| Sampling | Integrate directly with LLM provider APIs |
| Logging | Log to `stderr` (stdio) or use OpenTelemetry |
| HTTP+SSE transport (2024-11-05) | Streamable HTTP |
| `includeContext` values `"thisServer"`, `"allServers"` | Omit the field or use `"none"` |
| Dynamic Client Registration (RFC 7591) | Client ID Metadata Documents |

Deprecated features "remain fully functional during the deprecation window but new implementations should not add support for them." Note the interaction with MRTR: sampling and roots requests can still appear inside `inputRequests` while they are deprecated, but a new server should not build on them. The specification overview now lists Elicitation as the only client feature.

## 6. Authorization changes

Authorization remains OPTIONAL in MCP and applies to HTTP transports; stdio servers should take credentials from the environment. When used, an MCP server is an OAuth 2.1 resource server, and "authorization MUST be included in every HTTP request from client to server", which fits the stateless model well: each request is authenticated on its own. The changes in this revision:

- **Issuer validation (RFC 9207).** Authorization servers SHOULD return `iss` in authorization responses, and clients MUST validate a present `iss` against the issuer they recorded before redeeming the code. This defends against mix-up attacks when a client talks to several authorization servers. The spec expects a future revision to make `iss` a MUST.
- **Credentials bound to their issuer.** Persisted client credentials MUST be keyed by the authorization server's issuer, MUST NOT be reused with a different one, and the client MUST re-register when the server's protected resource metadata points to a new authorization server.
- **`application_type` in DCR.** Clients MUST specify it, with `"native"` for desktop, mobile, CLI and localhost apps, to avoid OIDC redirect URI conflicts (OIDC defaults to `"web"`).
- **DCR deprecated in favour of CIMD.** With Client ID Metadata Documents, the `client_id` is an HTTPS URL pointing to a JSON document the client hosts (with at least `client_id`, `client_name` and `redirect_uris`). The authorization server fetches and validates it. Support is advertised with `client_id_metadata_document_supported: true`. Clients that support everything should prefer pre-registration, then CIMD, then DCR.

Two authorization extensions, OAuth Client Credentials (machine-to-machine) and Enterprise-Managed Authorization, are listed as Stable extensions in the `ext-auth` repository.

## 7. The extensions framework

Extensions are now an official part of the protocol. They are named `{vendor-prefix}/{extension-name}` (official ones use `io.modelcontextprotocol`; third parties should use a reversed domain they own), advertised in an `extensions` map inside client capabilities (per request) and server capabilities (in `server/discover`), and are always disabled by default. Each moves through Experimental, Beta and Stable stages, and may be promoted to core. At the time of writing, the extensions page lists MCP Apps and the two auth extensions as Stable; Tasks, Skills over MCP, Server Cards and Events as Beta; and several experimental repositories. If one side lacks an extension, the other MUST fall back to core behaviour or reject the request.

## 8. Architectural consequences

### 8.1 Horizontal scaling behind a load balancer

The launch post states the goal plainly: "Any request can now land on any server instance behind a plain round-robin load balancer without needing shared storage." Under `2025-11-25`, a session ID and a server-to-client stream pinned a client to one instance, which meant sticky sessions or a shared session store. With per-request `_meta`, MRTR and `requestState`, most traffic needs neither. The `Mcp-Method` and `Mcp-Name` headers let a gateway, rate limiter or WAF route and meter without parsing JSON, and `cacheScope: "public"` lets a shared cache serve tool lists.

Two caveats. Explicit handles and Tasks do need shared storage, by design. And `subscriptions/listen` is still a long-lived stream, so instances serving it need connection-friendly timeouts (the spec suggests SSE keep-alive comments and `X-Accel-Buffering: no` for proxies).

### 8.2 Serverless hosting

The specification and blog do not use the word "serverless", so what follows is my reading. A request/response exchange with no handshake and no held stream maps directly onto function-style platforms that scale per request and may run each request on a fresh instance. The parts that do not map well are the long-lived `subscriptions/listen` stream and any SSE response that outlives the platform's maximum request duration. For the latter, Tasks are the intended answer: return a handle quickly, run the work elsewhere, let the client poll.

### 8.3 Auth and state design

Statelessness moves trust decisions into data the client carries back: handles, `requestState`, task IDs. Treat each as untrusted input. Bind handles and task IDs to the authenticated principal and check that binding on every call, since the model chooses which handle to pass. Sign or encrypt `requestState`, give it a short expiry, and keep a server-side record for anything that must happen only once. The per-request bearer token remains the only identity signal; there is no session to fall back on.

## 9. Practical guidance

**When it fits well:** remote HTTP servers that need to scale out, sit behind standard gateways, or run on per-request compute; servers whose tools are naturally independent calls.

**When to be careful:** servers whose design relied on session memory or on asking the client's model for completions (Sampling). Both need rework, not a version bump.

**Migration checklist from `2025-11-25`:**

1. Upgrade to an SDK release that supports `2026-07-28`, and confirm whether the new protocol must be explicitly enabled.
2. Decide whether to run dual-era. A dual-era server answers both `initialize` (legacy) and modern per-request traffic, and the spec's compatibility matrix shows that a legacy client cannot talk to a modern-only server.
3. Replace any use of `Mcp-Session-Id` with explicit handles stored in your own backend.
4. Convert server-initiated elicitation to MRTR, with integrity-protected `requestState`.
5. Move long-running operations to the Tasks extension, with durable task storage.
6. Plan replacements for Roots, Sampling and Logging within the twelve-month window.
7. Update clients that match the old resource-not-found code: it changed from `-32002` to `-32602`.
8. On the auth side, validate `iss`, key credentials by issuer, set `application_type`, and plan for CIMD.
9. Return `ttlMs` and `cacheScope` on list results, and return tools in a deterministic order.

**Open questions:** Tasks are still Beta, so their wire format may change before reaching core. Host support for extensions varies by client, and the spec points to a client matrix rather than guaranteeing support. Losing stream resumability means a dropped connection loses in-flight work unless it was a Task.

## Sources

- [MCP Specification, 2026-07-28 (overview)](https://modelcontextprotocol.io/specification/2026-07-28)
- [MCP 2026-07-28 Changelog (Key Changes)](https://modelcontextprotocol.io/specification/2026-07-28/changelog)
- [Streamable HTTP transport, 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http)
- [Versioning and Compatibility, 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning)
- [Multi Round-Trip Requests, 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/basic/patterns/mrtr)
- [Authorization, 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization)
- [Client Registration, 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/client-registration)
- [MCP Extensions overview](https://modelcontextprotocol.io/extensions/overview)
- [MCP Tasks extension overview](https://modelcontextprotocol.io/extensions/tasks/overview)
- [MCP Blog: the 2026-07-28 release post](https://blog.modelcontextprotocol.io/posts/2026-07-28/)
- [MCP Blog: SDK betas for 2026-07-28 (29 June 2026)](https://blog.modelcontextprotocol.io/posts/sdk-betas-2026-07-28/)
- [TypeScript SDK releases](https://github.com/modelcontextprotocol/typescript-sdk/releases)
- [Python SDK releases](https://github.com/modelcontextprotocol/python-sdk/releases)
- [Go SDK releases](https://github.com/modelcontextprotocol/go-sdk/releases)
- [C# SDK releases](https://github.com/modelcontextprotocol/csharp-sdk/releases)
- [RFC 9207: OAuth 2.0 Authorization Server Issuer Identification](https://www.rfc-editor.org/rfc/rfc9207)
