---
title: "Architecture of Production AI Agents at the End of 2026: Loops, Protocols, Evaluation and Security"
layout: post
date: 2026-12-11
description: "A vendor-neutral look at how production AI agents are built in late 2026: the agent loop, workflows vs agents, multi-agent patterns, A2A and MCP, context, evals, tracing and security."
image: "ml.jpg"
cover: "covers/ai-agents-architecture-2026.svg"
categories: ["Artificial Intelligence", "AI Agents"]
---

An "AI agent" is, at its core, a language model running in a loop: it reads a goal, decides to call a tool, reads the result, and decides again, until it stops. Making that loop reliable, observable and safe is the hard part, and by the end of 2026 a fairly stable set of building blocks exists for it: design patterns from model providers, two open protocols under neutral governance, draft OpenTelemetry conventions for tracing, and an OWASP risk list for agents.

This post walks through those blocks in the order you meet them when designing a system, from the loop itself to security, and ends with practical guidance on when an agent is the right tool and what to check before shipping one.

All sources are public and linked at the end: specifications, engineering guides from model providers, and OWASP and OpenTelemetry documents. Status information (versions, stability levels) was checked against those sources in December 2026. The code snippets are illustrative and were not run against a live system; I did not benchmark any of the patterns described.

## 1. The agent loop

Most agent implementations share the same skeleton. The application sends the model a system prompt, the conversation so far and a list of **tool definitions** (a name, a description and a JSON schema for the arguments). The model replies either with a final answer or with one or more **tool calls**. The application executes those calls, appends the results to the conversation and calls the model again.

```python
# Illustrative pseudocode, not a specific SDK
def run_agent(goal, tools, max_steps=20):
    messages = [system_prompt(), user(goal)]
    for _ in range(max_steps):
        reply = model.generate(messages, tools=tools.schemas())
        messages.append(reply)
        if not reply.tool_calls:
            return reply.text                      # model decided it is done
        for call in reply.tool_calls:
            check_policy(call)                     # allow / deny / ask a human
            result = tools.execute(call)
            messages.append(tool_result(call.id, result))
    raise StepBudgetExceeded()
```

Three details matter more than they look: the **step budget** bounds cost and runaway loops; the **policy check** is where authorization and human approval live (section 8); and the `messages` list is the agent's entire working memory (section 5).

## 2. Workflows vs agents

Anthropic's December 2024 guide *Building effective agents* draws a distinction that has since become common vocabulary. **Workflows** are "systems where LLMs and tools are orchestrated through predefined code paths". **Agents** are systems where the model dynamically directs its own process and tool usage, keeping control over how it accomplishes the task.

The same guide lists five workflow patterns, which remain a useful catalogue:

| Pattern | What the code fixes in advance | Typical use |
|---|---|---|
| Prompt chaining | A sequence of LLM calls, each consuming the previous output | Draft, then check, then translate |
| Routing | A classifier step that picks one of several specialised paths | Support tickets by category |
| Parallelization | Independent calls run at once, results aggregated or voted on | Several reviewers on one document |
| Orchestrator-workers | A central LLM splits the task and delegates sub-tasks | Changes across many files |
| Evaluator-optimizer | One call generates, another critiques, in a loop | Iterative refinement against criteria |

Its main advice is to "find the simplest solution possible" and add complexity only when it improves results. Many production "agents" are workflows with one or two autonomous steps, which is often right: a fixed path is easier to test, cheaper to run and easier to audit.

The OpenTelemetry GenAI conventions encode the same split: `invoke_agent` "when an LLM drives the control flow through tool calls", `invoke_workflow` "when the application defines the control flow".

## 3. Multi-agent patterns

When one agent with many tools becomes hard to steer, the usual next step is to split the work across several agents. Two patterns dominate the published guidance.

### 3.1 Orchestrator and workers (agents as tools)

A lead agent plans the task and calls specialised sub-agents as if they were tools. Each sub-agent gets a narrow instruction and a clean context window, does its piece and returns a condensed result. The lead keeps ownership of the final answer.

Anthropic described its research feature in these terms in June 2025: a lead agent spawns sub-agents that search in parallel, and a separate step attributes claims to sources. Anthropic reports that this multi-agent setup outperformed a single agent by 90.2% on its internal research evaluation. The same post gives the cost side: agents used about 4 times more tokens than chat interactions, and multi-agent systems about 15 times more. The figures are specific to Anthropic's system, but the trade-off is general: parallel sub-agents buy breadth with tokens.

### 3.2 Handoffs

In a handoff, one agent transfers control of the conversation to another, which then owns the next response. OpenAI's agent orchestration guide describes handoffs as "the clearest fit when a specialist should own the next response rather than merely helping behind the scenes", and recommends agents-as-tools when "the manager should synthesize the final answer" or the specialist does a bounded task such as summarisation or classification.

Handoffs suit clearly separated domains (billing vs technical support) where the specialist needs the whole conversation. And often the right number of extra agents is zero: each one adds latency, tokens, a prompt to maintain and a new place for errors to compound.

## 4. The protocol layer: MCP and A2A

Two open protocols now cover the two kinds of connection an agent needs. Both sit under the **Agentic AI Foundation (AAIF)**, a Linux Foundation project announced on 9 December 2025, whose site lists MCP, goose, AGENTS.md, Agent2Agent (A2A) and agentgateway among its hosted projects.

The A2A documentation summarises the division of labour in one sentence: "A2A connects the agents to each other; MCP connects each agent to its own tools."

### 4.1 MCP: agent to tools

The Model Context Protocol standardises how an application (the *host*) connects to *servers* that expose **tools** (functions the model can call), **resources** (data) and **prompts** (templates), over JSON-RPC 2.0. As of December 2026, the latest specification is the version dated 2026-07-28. A separate post covers that version; architecturally, MCP turns each integration into a reusable server, and its security principles state that "hosts must obtain explicit user consent before invoking any tool" and that tool descriptions "should be considered untrusted, unless obtained from a trusted server".

### 4.2 A2A: agent to agent

The **Agent2Agent protocol (A2A)** targets a different problem: letting independent, "potentially opaque" agents built on different frameworks or by different vendors delegate work to each other without sharing their internal memory, tools or prompts. Google launched it in April 2025 and donated it to the Linux Foundation, which announced the project on 23 June 2025. Google's open source blog reports that A2A v1.0, "the first stable, fully production-ready version of the standard", was released in March 2026. As of December 2026, the specification lists **1.0.0** as the latest released version, with 0.3.0, 0.2.6 and 0.1.0 as previous versions.

The core concepts in the v1.0 specification:

- **Agent Card**: a JSON document describing an agent's identity, skills, endpoint, capabilities and authentication schemes. Clients can discover it at `https://{server_domain}/.well-known/agent-card.json`, through registries, or by configuration. A card can carry JSON Web Signatures (RFC 7515) so clients can verify who published it.
- **Task**: the unit of work, with a lifecycle of states such as `TASK_STATE_SUBMITTED`, `TASK_STATE_WORKING`, `TASK_STATE_INPUT_REQUIRED`, `TASK_STATE_AUTH_REQUIRED`, and terminal states `COMPLETED`, `FAILED`, `CANCELED` and `REJECTED`.
- **Message** and **Part**: a message has a role (`ROLE_USER` or `ROLE_AGENT`) and parts holding text, file references or structured data.
- **Artifact**: an output produced by a task, also made of parts.
- **Context**: a `contextId` groups related tasks and messages into one conversation.

The specification defines three bindings (JSON-RPC, gRPC and HTTP+JSON/REST), streaming over Server-Sent Events, and push notifications to a client webhook for long-running tasks. Authentication reuses standard schemes declared in the card: API keys, HTTP auth, OAuth 2.0, OpenID Connect and mutual TLS. A basic exchange over the REST binding, adapted from section 6.1 of the specification:

```http
POST /message:send HTTP/1.1
Host: agent.example.com
Content-Type: application/a2a+json
Authorization: Bearer token

{"message": {"role": "ROLE_USER", "parts": [{"text": "What is the weather today?"}], "messageId": "msg-uuid"}}
```

The response contains either a direct `message` or a `task` with an `id`, a `contextId`, a `status.state` and any `artifacts`. Note that v1.0 is a breaking change from 0.3: the specification's migration appendix lists, among others, the removal of the inline `kind` discriminator on parts and streaming events, so code written against 0.3 SDKs needs updating.

In short: MCP for capabilities the model calls directly; A2A when the other side is a full agent owned by another team, with its own model, state and long-running tasks.

## 5. Context and memory

Because the message list is the agent's working memory, long tasks run into the limits of the context window. Anthropic's September 2025 post on **context engineering** defines it as "the set of strategies for curating and maintaining the optimal set of tokens" during inference, and describes "context rot": as the number of tokens grows, the model's ability to recall information from the context decreases. Context is therefore a finite budget, not free storage.

The techniques it describes map well to architecture decisions:

- **Just-in-time retrieval**: keep lightweight references (file paths, queries, IDs) in context and load content through tools when needed, instead of stuffing everything in up front.
- **Compaction**: when the context nears its limit, summarise it and continue from the summary. Clearing old tool results is the lightest form.
- **Structured note-taking**: the agent writes notes to storage outside the context window (a file, a database) and reads them back later. This is the simplest form of long-term memory.
- **Sub-agents**: delegate focused work to agents with clean contexts and keep only their condensed results.

Whatever an agent writes to memory and later reads back becomes part of its instructions, which is why OWASP lists memory poisoning as a distinct risk (section 8).

## 6. Evaluation

Agents are non-deterministic and take multi-step paths, so evaluating them differs from testing a function. Anthropic's January 2026 post on agent evals gives a useful vocabulary:

- A **task** is "a single test with defined inputs and success criteria"; each attempt is a **trial**.
- The **transcript** (or trace) is "the complete record of a trial", including tool calls.
- The **outcome** is "the final state in the environment at the end of the trial", for example whether a booking really exists in the database, not whether the agent said it does.
- **Graders** can be code-based (deterministic checks), model-based (an LLM scoring against a rubric) or human. Model-based graders need calibrating against human judgement.

Two metrics capture the difference between capability and reliability. **pass@k** "measures the likelihood that an agent gets at least one correct solution in *k* attempts"; **pass^k** "measures the probability that *all k* trials succeed". For a user-facing agent, pass^k is usually the honest number. The post also separates **capability evals**, which should start with a low pass rate and give a target, from **regression evals**, which should stay near 100% and guard against backsliding.

To get started, Anthropic's research-system post reports beginning with about 20 queries from real usage, since early changes have large effects that small samples can detect.

## 7. Observability

An agent failure is usually a sequence (a wrong tool choice, a misread result, a loop), so tracing each step as a span is the baseline. The **OpenTelemetry GenAI semantic conventions** are the vendor-neutral way to name those spans and attributes.

As of December 2026, the GenAI conventions have moved out of the main semantic conventions repository into a dedicated one (`open-telemetry/semantic-conventions-genai`), and the documents I checked (agent spans, tool execution, A2A) are all marked **Status: Development**, meaning they can still change in breaking ways. Key elements:

- Agent and workflow spans with `gen_ai.operation.name` set to `invoke_agent`, `invoke_workflow` or `create_agent`, plus a client-side span for calling a remote agent.
- Tool spans with `gen_ai.operation.name` = `execute_tool` and a span name of the form `{gen_ai.operation.name} {gen_ai.tool.name}`, for example `execute_tool get_weather`.
- Usage attributes such as `gen_ai.usage.input_tokens` and `gen_ai.usage.output_tokens`, and request attributes such as `gen_ai.request.model`.
- Dedicated conventions for MCP and for A2A (client and server spans, task lifecycle, `contextId` correlation).

Pin the instrumentation version and expect attribute names to move. Decide early what goes into traces: prompts and tool results often contain personal data, which puts the tracing backend in your data protection scope.

## 8. Security

Two OWASP lists frame the risks. The **OWASP Top 10 for LLM Applications 2025** starts with **LLM01: Prompt Injection** and includes **LLM06: Excessive Agency**. In December 2025, OWASP published a separate **Top 10 for Agentic Applications for 2026**, with entries from ASI01 to ASI10: Agent Goal Hijack, Tool Misuse, Identity & Privilege Abuse, Agentic Supply Chain Vulnerabilities, Unexpected Code Execution, Memory & Context Poisoning, Insecure Inter-Agent Communication, Cascading Failures, Human-Agent Trust Exploitation and Rogue Agents.

The core problem: a model cannot reliably separate instructions from data, so any text it reads (a web page, an email, a tool description, another agent's output) can try to redirect it. Simon Willison's "lethal trifecta" (June 2025) gives a practical test: an agent that combines "access to your private data", "exposure to untrusted content" and "the ability to externally communicate" can be made to leak data, and his advice is to avoid that combination entirely. No prompt-level filter is currently a dependable fix, so the defences are architectural:

- **Least-privilege tools.** Give each agent only the tools its task needs, scoped to the narrowest credentials (read-only where possible, per-user tokens instead of a shared service account).
- **Break the trifecta.** If an agent reads untrusted content, remove its outbound channels or its access to sensitive data, or split the work between agents with different permissions.
- **Human approval for consequential actions.** Payments, deletions, external messages and production changes should pause for confirmation. A2A's `TASK_STATE_INPUT_REQUIRED` and MCP's consent principle both give protocol-level hooks for this.
- **Sandbox code execution.** Run generated code in isolated environments without ambient credentials.
- **Treat other agents as untrusted input.** Authenticate A2A peers, verify signed Agent Cards where available, and validate what comes back.
- **Bound everything.** Step budgets, token budgets, timeouts and rate limits limit both cost and blast radius.

## 9. Practical guidance

**When an agent fits:** the path to the goal cannot be written down in advance, the task tolerates some latency and cost, success can be checked (tests pass, record exists), and mistakes are recoverable or gated by a human.

**When it does not:** the steps are known (write a workflow), the action is irreversible and high-stakes without review, or there is no way to evaluate the result.

**Adoption checklist:**

1. Start with one agent or a workflow; add agents only when evals show a gain worth the tokens.
2. Write a few dozen eval tasks from real usage before tuning prompts; grade outcomes.
3. Inventory every tool: data read, state changed, credential used.
4. Check each agent against the lethal trifecta and the OWASP agentic list.
5. Gate irreversible actions behind approval and log who approved what.
6. Instrument with the OpenTelemetry GenAI conventions from day one, pinned, with a policy on sensitive data in traces.
7. Use MCP for tools, and A2A only at real organisational boundaries.

**Open questions and limits:** the OpenTelemetry GenAI conventions are still in development; A2A v1.0 is recent and cross-implementation interoperability is still being proven; prompt injection has no general solution; and published multi-agent performance figures come from the vendors that built the systems, on their own evaluations.

## Sources

- [Agent2Agent (A2A) Protocol Specification, latest (1.0.0)](https://a2a-protocol.org/latest/specification/)
- [A2A Protocol: home page](https://a2a-protocol.org/latest/)
- [A2A and MCP (A2A documentation)](https://a2a-protocol.org/latest/topics/a2a-and-mcp/)
- [Model Context Protocol Specification, latest (2026-07-28)](https://modelcontextprotocol.io/specification/latest)
- [OpenTelemetry: GenAI semantic conventions (moved notice)](https://opentelemetry.io/docs/specs/semconv/gen-ai/)
- [open-telemetry/semantic-conventions-genai repository](https://github.com/open-telemetry/semantic-conventions-genai)
- [OpenTelemetry GenAI agent and framework spans](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/gen-ai-agent-spans.md)
- [OpenTelemetry GenAI execute tool spans](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/execute-tool.md)
- [OpenTelemetry semantic conventions for A2A](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/a2a.md)
- [OWASP Top 10 for LLM Applications 2025](https://genai.owasp.org/llm-top-10/)
- [OWASP Top 10 for Agentic Applications (announcement, 9 December 2025)](https://genai.owasp.org/2025/12/09/owasp-top-10-for-agentic-applications-the-benchmark-for-agent)
- [Linux Foundation: Agent2Agent Protocol Project launch (23 June 2025)](https://linuxfoundation.org/press/linux-foundation-launches-the-agent2agent-protocol-project-to-enable-secure-intelligent-communication-between-ai-agents)
- [Linux Foundation: formation of the Agentic AI Foundation](https://linuxfoundation.org/press/linux-foundation-announces-the-formation-of-the-agentic-ai-foundation)
- [Agentic AI Foundation: About](https://aaif.io/about)
- [Google Open Source Blog: A year of open collaboration, the anniversary of A2A (April 2026)](https://opensource.googleblog.com/2026/04/a-year-of-open-collaboration-celebrating-the-anniversary-of-a2a.html)
- [Anthropic: Building effective agents (December 2024)](https://www.anthropic.com/engineering/building-effective-agents)
- [Anthropic: How we built our multi-agent research system (June 2025)](https://www.anthropic.com/engineering/multi-agent-research-system)
- [Anthropic: Effective context engineering for AI agents (September 2025)](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
- [Anthropic: Demystifying evals for AI agents (January 2026)](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)
- [OpenAI: Agent orchestration and handoffs](https://developers.openai.com/api/docs/guides/agents/orchestration)
- [Simon Willison: The lethal trifecta for AI agents (June 2025)](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/)
