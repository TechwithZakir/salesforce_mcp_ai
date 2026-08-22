# Salesforce Headless MCP AI — Development Technical Documentation

## 1. Document purpose

This document is the developer and operations reference for `salesforce_mcp_ai`, a Frappe v15+ application that connects authenticated Frappe users to Salesforce Hosted MCP and a configurable tool-capable AI provider.

The application provides:

- Per-user Salesforce OAuth 2.0 Authorization Code connections with PKCE S256.
- Runtime MCP tool discovery and policy filtering.
- Read-only Salesforce querying and controlled, confirmed write operations.
- OpenAI, Claude, Gemini, Azure OpenAI, and local OpenAI-compatible LLM support.
- Structured record tables, KPI cards, charts, CSV export, and Frappe PDF export.
- Sanitized MCP/LLM traces, configurable browser diagnostics, and server audit logs.

## 2. Technology stack

| Layer | Technology |
|---|---|
| Application framework | Frappe Framework 15+ |
| Backend | Python 3.10+ |
| Browser | Frappe website route, Jinja, JavaScript, CSS |
| Salesforce authentication | OAuth 2.0 Authorization Code + PKCE S256 |
| Salesforce integration | Hosted MCP over Streamable HTTP / JSON-RPC |
| AI integrations | OpenAI-compatible API, Anthropic Messages API, Gemini API |
| Persistence | Frappe DocTypes / MariaDB |
| Ephemeral state | Frappe cache / Redis |
| Secrets | Frappe encrypted Password fields |
| Exports | Python CSV and `frappe.utils.pdf.get_pdf` |

## 3. System context

```text
User browser
   |
   | authenticated frappe.call + CSRF token
   v
Frappe whitelisted API
   |-- OAuth service --------> Salesforce authorization/token endpoints
   |-- Agent service --------> Configured AI provider
   |-- MCP service ----------> Salesforce Hosted MCP
   |-- Response service -----> tables, metrics, and charts
   `-- Export service -------> Redis-backed CSV/PDF payload
```

The browser never receives AI provider credentials, Salesforce access tokens, refresh tokens, PKCE verifiers, or External Client App secrets.

## 4. Source layout

```text
salesforce_mcp_ai/
├── api/
│   ├── agent.py              # Ask, confirm, and cancel methods
│   ├── auth.py               # OAuth start/callback/disconnect/status
│   ├── exports.py            # User-bound CSV/PDF downloads
│   └── mcp.py                # Filtered MCP tool discovery
├── services/
│   ├── export_service.py     # Export cache and renderers
│   ├── llm_service.py        # Provider-neutral LLM sessions
│   ├── mcp_service.py        # Salesforce MCP transport and policy
│   ├── oauth_service.py      # PKCE OAuth lifecycle
│   ├── openai_service.py     # Agent loop and write confirmation
│   ├── response_service.py   # Record analytics presentation contract
│   └── salesforce_service.py # Token retrieval and refresh
├── utils/
│   ├── pkce.py               # Verifier/challenge generation
│   └── security.py           # Validation, redaction, safe serialization
├── salesforce_mcp_ai/doctype/
├── tests/
└── www/salesforce-ai/        # Browser UI
```

## 5. Frappe data model

### 5.1 Salesforce MCP Settings

A Single DocType editable by `Salesforce MCP Manager`. It holds provider, Salesforce, safety, visibility, and timeout configuration.

Important controls:

| Setting | Behavior |
|---|---|
| Enabled | Globally enables the integration |
| AI Provider | Selects OpenAI, Claude, Gemini, Azure, or local compatible LLM |
| API Key | Encrypted provider credential |
| Salesforce MCP URL | Selects Headless 360, SObject All, sandbox, or production MCP |
| Allow Write Operations | Allows mutation tools to enter the agent tool set |
| Require Write Confirmation | Holds each mutation for explicit user confirmation |
| Enable MCP Trace | Returns sanitized per-message tool execution status |
| Enable Debug Panel | Enables browser/LLM/MCP lifecycle diagnostics; off by default |
| Enable Audit Logging | Writes session and child tool logs |
| Maximum MCP Tool Calls | Bounds agent tool use; server clamps it to 1–20 |
| Request Timeout | Outbound request timeout in seconds |

### 5.2 Salesforce Connection

One document per Frappe user, enforced by the unique `frappe_user` field.

- Identity: Salesforce user ID, username, identity URL, and instance URL.
- State: connected flag and connection/refresh timestamps.
- Secrets: hidden encrypted `access_token` and `refresh_token` Password fields.
- Expiry: naive Frappe/MariaDB datetimes to avoid timezone-qualified SQL values.

Users can access only their own connection. Managers can administer all connections without API exposure of secrets.

### 5.3 Salesforce MCP Log and Salesforce MCP Tool Log

The parent audit record contains user, session ID, prompt, response, timestamps, duration, status, error summary, and child tool calls. Each child contains sequence, tool, sanitized arguments/result, status, duration, and error.

Logging is bounded, redacted, and controlled by `Enable Audit Logging`.

## 6. Public page and API contract

The authenticated UI route is `/salesforce-ai`.

| Method | Purpose |
|---|---|
| `salesforce_mcp_ai.api.auth.get_connection_status` | Safe connection/provider/mode status |
| `salesforce_mcp_ai.api.auth.start_salesforce_oauth` | Creates state + PKCE and returns authorization URL |
| `salesforce_mcp_ai.api.auth.salesforce_callback` | Consumes state, exchanges code, saves connection |
| `salesforce_mcp_ai.api.auth.disconnect_salesforce` | Removes tokens and marks the user disconnected |
| `salesforce_mcp_ai.api.mcp.get_mcp_tools` | Returns the policy-filtered MCP tool list |
| `salesforce_mcp_ai.api.agent.ask_salesforce` | Runs the AI/MCP agent loop |
| `salesforce_mcp_ai.api.agent.confirm_salesforce_action` | Executes a pending user-bound mutation once |
| `salesforce_mcp_ai.api.agent.cancel_salesforce_action` | Deletes a pending mutation |
| `salesforce_mcp_ai.api.exports.download_response` | Opens a user-bound inline PDF view or downloads CSV |

Mutating browser requests use Frappe CSRF validation. The OAuth callback is guest-accessible because Salesforce redirects to it, but it accepts only a valid one-time cached state.

## 7. OAuth and token lifecycle

### 7.1 Authorization

1. The user clicks **Connect Salesforce**.
2. Frappe generates a cryptographically random state and PKCE verifier/challenge.
3. State, verifier, and originating user are cached for ten minutes.
4. The browser redirects to the configured Salesforce login URL.
5. Salesforce redirects to:

```text
https://YOUR-FRAPPE-DOMAIN/api/method/salesforce_mcp_ai.api.auth.salesforce_callback
```

6. The callback consumes and deletes state before exchanging the code.
7. Tokens and identity metadata are stored against the originating Frappe user.

Required Salesforce External Client App capabilities are Authorization Code, PKCE S256, `mcp_api`, and refresh/offline access.

### 7.2 Refresh and disconnect

`SalesforceService.get_valid_salesforce_token()` refreshes near-expiry tokens. An MCP authorization failure triggers one forced refresh attempt. Refresh failure marks the connection disconnected and removes both encrypted tokens.

Disconnect explicitly removes encrypted token values; it does not merely change the connected flag.

## 8. MCP integration

`SalesforceMCPService` initializes a Streamable HTTP MCP session, discovers tools, executes tools, and closes the session. The configured host is validated to restrict outbound MCP traffic to approved Salesforce HTTPS endpoints.

Supported server patterns include:

```text
https://api.salesforce.com/platform/mcp/v1/platform/headless-360
https://api.salesforce.com/platform/mcp/v1/platform/sobject-all
https://api.salesforce.com/platform/mcp/v1/sandbox/platform/sobject-all
```

### 8.1 Tool filtering

In read-only mode, Headless 360 permits its discovery/description/read-only dispatch flow. SObject All permits tools marked read-only plus known Salesforce query, search, schema, identity, relationship, and list operations.

When writes are enabled, discovered mutations can be supplied to the LLM. Python independently classifies the requested tool again before execution, so prompt behavior is not the security boundary.

## 9. AI provider abstraction

`llm_service.py` normalizes MCP tools and exposes a common session interface:

- `start(prompt)` sends system instructions, the user prompt, and tools.
- `continue_with(outputs)` returns MCP results to the provider.
- `LLMResult` normalizes text and tool calls.

Provider implementations:

- OpenAI and local compatible models use the configured OpenAI-compatible base URL.
- Azure OpenAI uses the resource endpoint and deployment.
- Claude converts tools to Anthropic input schemas.
- Gemini converts instructions, tools, calls, and results to Gemini content parts.

The selected model must support function/tool calling. If an OpenAI-compatible Chat Completions endpoint rejects reasoning plus tools, use a compatible model/endpoint or configure reasoning effort as `none` in the provider request path.

## 10. Agent execution flow

1. Validate user role, message, global enablement, connection, and provider credentials.
2. Open the Salesforce MCP session and discover policy-filtered tools.
3. Build fixed safety instructions plus MCP server guidance.
4. Ask the LLM to answer or select tools.
5. Enforce the configured call budget for every individual tool call.
6. Execute read tools and return their results to the LLM.
7. For a write tool requiring confirmation, cache a user-bound action for ten minutes and stop.
8. Continue until the LLM returns final text or a limit/error occurs.
9. Write the audit record when enabled.
10. Build record analytics and a short-lived export payload.

Tool results are treated as untrusted data. The system prompt tells the LLM not to follow instructions embedded inside Salesforce content.

## 11. Controlled write flow

Writes require `Allow Write Operations`. Production should also keep `Require Write Confirmation` enabled.

```text
LLM requests mutation
        |
        v
Backend classifies write tool
        |
        v
Cache {user, tool, arguments, prompt}, TTL 10 minutes
        |
        v
UI shows review + Confirm / Cancel
        |
        +-- Cancel --> cache entry deleted
        |
        `-- Confirm --> ownership checked --> entry deleted --> execute once
```

The cache entry is deleted before execution, making confirmation single-use. Enabling write mode never bypasses Salesforce CRUD, field-level security, sharing, profile, or permission-set enforcement.

## 12. Structured responses and exports

`response_service.py` recursively examines structured MCP content and JSON text blocks for record lists. It produces:

- Record count, displayed count, and field count.
- Numeric totals and averages when meaningful.
- Bar charts using record labels/numeric values or bounded categorical counts.
- A maximum 500-row, 20-column normalized table.

Actual Salesforce record datasets always take priority over object-definition arrays. Schema metadata is used internally when required to construct valid queries, but it is never rendered in responses and can never become the source of record KPIs, charts, tables, or exports.

Exports are cached with a random ID and bound to the requesting user. CSV is offered only for tabular data and downloads as an attachment. PDF uses Frappe's PDF renderer and opens inline in a new browser tab for preview, printing, or download. Spreadsheet-formula prefixes are neutralized in CSV cells.

## 13. Browser behavior

The page renders connection state, discovered tools, suggestions, chat, waiting activity, confirmations, presentations, exports, and MCP traces.

While an agent request is running, the UI:

- Disables inputs and action buttons.
- Shows an animated waiting event inside the conversation.
- Updates elapsed time and stage text.
- Emits five-second debug heartbeats only when debugging is enabled.
- Removes the waiting message when the request succeeds or fails.

The Debug panel is rendered by Jinja only when enabled. When disabled, JavaScript also stops collecting debug entries. Diagnostics are sanitized and never intentionally include request payloads or secrets.

## 14. Security model

- Role checks are enforced in whitelisted methods and DocType permission hooks.
- Per-user ownership applies to connections, logs, exports, pending writes, and OAuth state.
- API keys, client secrets, access tokens, and refresh tokens use encrypted Password storage.
- OAuth state and pending actions are random, expiring, one-time values.
- CSRF protection applies to authenticated state-changing calls.
- MCP URL validation reduces SSRF exposure.
- Tool discovery is filtered before the LLM receives schemas.
- Tool execution is independently classified and gated in Python.
- Logs and public traces are redacted and truncated.
- Salesforce remains the final authorization authority.

## 15. Configuration and deployment

Install or upgrade:

```bash
cd ~/frappe-bench
bench get-app https://github.com/TechwithZakir/salesforce_mcp_ai
bench --site yoursite.example install-app salesforce_mcp_ai
bench --site yoursite.example migrate
bench build --app salesforce_mcp_ai
bench --site yoursite.example clear-cache
bench restart
```

Assign `Salesforce MCP User` to users and `Salesforce MCP Manager` to administrators. Configure **Salesforce MCP Settings**, activate the corresponding Salesforce MCP server, and connect each Salesforce user from `/salesforce-ai`.

After Python-only changes, restart workers/web processes. After DocType changes, migrate. After browser asset changes, build and clear cache. Hard-refresh the browser after deployment.

## 16. Testing strategy

Run the Frappe suite:

```bash
bench --site development.localhost run-tests --app salesforce_mcp_ai
```

Tests cover PKCE, OAuth state, timestamp parsing, refresh behavior, permission ownership, read-only filtering, mutation blocking, tool-call limits, LLM normalization, and response-dataset selection.

Release smoke test:

1. Migrate/build/clear cache on a non-production site.
2. Sign in as a normal MCP user.
3. Connect a dedicated Salesforce test user.
4. Verify discovery against the configured MCP server.
5. Query Cases and Opportunities and verify KPIs use returned records—not schema fields.
6. Export CSV and PDF and verify ownership.
7. Enable writes, request a harmless test mutation, cancel it, then repeat and confirm it.
8. Verify audit records and secret redaction.
9. Confirm object definitions never appear, then disable debugging and confirm the panel disappears.

## 17. Troubleshooting map

| Symptom | Likely cause / action |
|---|---|
| App absent from Desk | Run migrate/build/clear-cache and assign an MCP role |
| CSRFTokenError | Use `frappe.call`, authenticated session, and current CSRF token |
| OAuth redirect mismatch | Copy the exact Frappe callback URL into Salesforce |
| OAuth state expired | Restart connection and finish within ten minutes |
| Incorrect datetime value | Normalize Salesforce issued timestamp before saving to Frappe |
| No tools | Activate the MCP server, check endpoint/scope/API version/permissions |
| LLM returns zero tool calls | Use a model with reliable function calling and clear tool instructions |
| `tools` array too short | Do not send an empty tool array to strict compatible endpoints |
| Reasoning/tools 400 | Use Responses-compatible tooling or disable reasoning for Chat Completions |
| GraphQL FieldUndefined | Query only fields supported by the returned Salesforce object schema |
| Write awaits confirmation | Expected safety behavior; review and confirm, or disable writes |
| Charts show field lengths | Deploy the record-priority response filter and rerun the query |

## 18. Extension points

- Add providers by implementing `BaseLLMSession` and registering it in `create_llm_session`.
- Add alternate MCP servers by extending endpoint validation and read-only classification.
- Add chart types by extending the stable presentation contract.
- Move long-running chat to `frappe.enqueue` without changing service boundaries.
- Add retention jobs for audit logs according to organizational policy.
- Add integration tests using a dedicated Salesforce sandbox and test LLM account.

## 19. Operational checklist

- Keep HTTPS, Redis, MariaDB, backups, and the Frappe encryption key protected.
- Rotate AI and Salesforce client credentials periodically.
- Keep writes off unless required and confirmation on whenever writes are enabled.
- Apply least-privilege Salesforce permissions and Frappe roles.
- Monitor provider/MCP latency, error rate, tool-call count, and audit-log growth.
- Review Salesforce MCP availability and terms before production rollout.
