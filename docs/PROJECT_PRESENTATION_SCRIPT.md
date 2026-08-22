# Salesforce Headless MCP AI — Presentation Script

**Recommended duration:** 18–25 minutes plus questions  
**Audience:** technical leadership, Frappe developers, Salesforce administrators, security reviewers, and business stakeholders

---

## Slide 1 — Title

**On screen**

- Salesforce Headless MCP AI
- Secure Salesforce intelligence and controlled actions inside Frappe
- Presenter, organization, and date

**Speaker script**

“Today I’ll demonstrate Salesforce Headless MCP AI, a Frappe application that lets an authorized user ask natural-language questions about Salesforce and perform carefully controlled actions. The important point is that this is not a browser-side API mashup. Frappe is the secure control plane: it owns authentication, provider configuration, MCP policy, confirmations, logging, and response rendering.”

---

## Slide 2 — Business problem

**On screen**

- CRM data is valuable but difficult to explore quickly.
- Users switch between ERP, CRM, reports, and AI tools.
- Generic AI lacks live Salesforce context and safe action controls.
- Direct integrations often expose credentials or over-broad permissions.

**Speaker script**

“Teams want quick answers such as which opportunities need attention or which cases are still open. Traditional reporting is powerful, but every new question can require filters, report changes, or context switching. A generic chatbot cannot safely see live CRM data. This project solves that gap while preserving Salesforce permissions and adding server-side safety controls.”

---

## Slide 3 — What the application delivers

**On screen**

- Conversational Salesforce search and analysis
- Live Hosted MCP tool discovery
- Read-only mode and confirmed write mode
- Multiple cloud and local AI providers
- Tables, KPI cards, charts, CSV, and PDF
- Auditing, traces, waiting events, and configurable diagnostics

**Speaker script**

“The result is a complete working application rather than a proof-of-concept prompt. It connects each user through Salesforce OAuth, discovers the capabilities Salesforce exposes, lets a tool-capable model select operations, and presents returned records as usable analytics. Administrators can choose whether schemas and debug information are visible.”

---

## Slide 4 — High-level architecture

**On screen**

```text
Frappe Browser UI
       |
       v
Authenticated Frappe APIs
   /                \
AI Provider      Salesforce Hosted MCP
                       |
                       v
                  Salesforce Org
```

**Speaker script**

“The browser talks only to authenticated Frappe methods. Frappe talks separately to the selected AI provider and Salesforce Hosted MCP. Credentials remain on the backend. MCP provides standardized tool discovery and execution, while Salesforce continues to enforce the connected user’s permissions and sharing rules.”

---

## Slide 5 — Why Salesforce Hosted MCP

**On screen**

- Runtime tool discovery
- Machine-readable input schemas
- Headless 360 workflow tools
- SObject All record/schema/query tools
- Salesforce-native authorization context

**Speaker script**

“MCP removes hard-coded assumptions about every Salesforce operation. The app discovers available tools at runtime. We support both Headless 360 and SObject All patterns. For broad record queries such as Cases and Opportunities, SObject All exposes useful query, schema, relationship, identity, and record tools.”

---

## Slide 6 — Salesforce connection flow

**On screen**

1. User clicks Connect Salesforce.
2. Frappe creates state and PKCE S256 values.
3. Salesforce authenticates and asks for consent.
4. Callback validates one-time state.
5. Frappe encrypts tokens per user.

**Speaker script**

“Authentication uses OAuth Authorization Code with PKCE S256. The callback is derived from the Frappe site URL. State and verifier data expire after ten minutes and are consumed once. Access and refresh tokens are encrypted in a per-user Frappe document. A refresh failure disconnects the account and removes token values.”

**Demo cue**

Show the green Salesforce Connected badge and the connected username or instance URL.

---

## Slide 7 — AI provider flexibility

**On screen**

- OpenAI
- Claude
- Gemini
- Azure OpenAI
- Local LLM through an OpenAI-compatible endpoint

**Speaker script**

“The orchestration layer is provider-neutral. Administrators can use OpenAI, Claude, Gemini, Azure OpenAI, or a local compatible server such as Ollama, LM Studio, LiteLLM, or vLLM. The model must support tool calling. This lets organizations balance quality, data policy, latency, and cost without rewriting the Salesforce integration.”

---

## Slide 8 — The agent loop

**On screen**

```text
Question -> LLM -> Tool call -> MCP -> Salesforce result
              ^                         |
              `-------------------------'
                       final answer
```

**Speaker script**

“The model receives fixed safety instructions and only the tools allowed by current settings. A request may require several discovery, schema, query, or relationship calls. Each individual call counts against the configured budget. Results return to the model until it produces the final response or reaches a limit.”

---

## Slide 9 — Read-only safety

**On screen**

- Mutation tools excluded from the model
- Tool classification checked again before execution
- Maximum tool-call budget
- Salesforce CRUD/FLS/sharing still enforced

**Speaker script**

“Read-only mode is more than a prompt instruction. The server filters tools before the model sees them, and Python checks the operation again before execution. The model is not the security boundary. Salesforce then applies its own CRUD, field-level security, sharing, profile, and permission-set controls.”

---

## Slide 10 — Writable MCP with confirmation

**On screen**

- Administrator enables writes.
- AI proposes a specific tool and arguments.
- User reviews Confirm or Cancel.
- Pending action is user-bound, single-use, and expires in ten minutes.

**Speaker script**

“Write capability is deliberately separate. When the model proposes a mutation, the backend stores a pending action and stops. Nothing is executed yet. The user reviews the operation and arguments. Confirmation checks ownership, deletes the one-time cache entry, revalidates the tool, and executes it exactly once.”

**Demo cue**

If safe test data is available, propose a harmless update, cancel it first, then repeat and confirm.

---

## Slide 11 — Structured response experience

**On screen**

- Concise narrative from the LLM
- KPI cards derived from returned records
- Record tables and analytical charts
- Expandable MCP execution trace

**Speaker script**

“The response is not limited to chat text. The backend reads structured MCP results and builds a stable presentation contract. Cards show counts and meaningful numeric summaries. Charts use actual returned record fields. Tables preserve record detail, and the trace shows which MCP operations ran and how long they took.”

**Demo cue**

Ask: “Show my top five open opportunities.” Point out the five-record count, Amount totals, chart, table, and trace.

---

## Slide 12 — Record data versus object definitions

**On screen**

- Record datasets always drive KPIs and charts.
- Field schemas never create fake record counts.
- Object definitions are never rendered to users.
- Schemas remain available internally for valid query construction.

**Speaker script**

“Salesforce tool responses may include both object schemas and records. Schema lists can be much larger and contain numeric lengths, which can look like business analytics if selected incorrectly. The application explicitly detects definitions and always prioritizes actual Salesforce records. Definitions are shown only as an enabled fallback when no record dataset exists.”

---

## Slide 13 — Export and reporting

**On screen**

- CSV for tabular responses
- Frappe-rendered PDF opened in the browser viewer
- Short-lived random export IDs
- Export ownership enforced by Frappe user

**Speaker script**

“A useful answer can immediately become a CSV or PDF. The PDF opens in the browser viewer for review, printing, or download, while CSV downloads directly. Export payloads are short-lived and stored in cache rather than exposed in a URL. The random export ID is bound to the requesting user. CSV formula prefixes are neutralized to reduce spreadsheet injection risk.”

---

## Slide 14 — Waiting and diagnostic experience

**On screen**

- In-chat animated waiting event
- Elapsed-time and processing-stage messages
- MCP execution trace
- Optional sanitized Debug Steps panel

**Speaker script**

“Multi-tool requests can take longer than a normal chat response, so the interface visibly shows that work is ongoing. It updates elapsed time and stage information. For support sessions, an administrator can enable the Debug panel. When disabled, it is not rendered and browser debug events are not collected.”

---

## Slide 15 — Security controls

**On screen**

- Encrypted secrets and tokens
- PKCE, expiring state, CSRF protection
- Per-user ownership and Frappe roles
- MCP host validation
- Redacted and truncated logs
- Server-side write and tool-call enforcement

**Speaker script**

“Security is layered. Secrets stay encrypted on the server. OAuth state and pending actions are expiring and one-time. Frappe roles and ownership protect every connection and log. Outbound MCP URLs are constrained. Traces and audit payloads are sanitized. Most importantly, tool and write policies are enforced by backend code.”

---

## Slide 16 — Settings and governance

**On screen**

- Provider/model/endpoint selection
- Read versus write mode
- Confirmation policy
- Trace, audit, schema, and debug visibility
- Tool-call and request-time limits

**Speaker script**

“Governance is settings-driven. A Salesforce MCP Manager can change the provider, endpoint, safety mode, debug visibility, limits, and logging without code changes. The safest production baseline is read-only, write confirmation on, audit logging on, and debugging off. Object definitions are always excluded from user-facing responses.”

---

## Slide 17 — Testing and quality

**On screen**

- Unit tests with mocked external services
- OAuth/PKCE and token refresh tests
- Tool filtering and write-blocking tests
- Ownership and permissions tests
- LLM normalization and response-selection tests

**Speaker script**

“The suite is designed to test policy and transformation behavior without requiring live Salesforce or paid AI calls. Release verification adds a browser smoke test against a dedicated Salesforce sandbox user, including a read query, exports, a canceled write, and a confirmed test write.”

---

## Slide 18 — Deployment and operations

**On screen**

```bash
bench --site SITE migrate
bench build --app salesforce_mcp_ai
bench --site SITE clear-cache
bench restart
```

- HTTPS and protected Redis/MariaDB are required.
- Rotate credentials and back up the encryption key.
- Monitor latency, errors, call count, and log growth.

**Speaker script**

“Deployment follows the normal Frappe lifecycle. DocType changes require migrate, browser assets require build, and backend changes require restart. Operations should protect Redis, MariaDB, backups, and the Frappe encryption key, and should monitor provider and MCP performance.”

---

## Slide 19 — Live demonstration sequence

**On screen**

1. Open the Frappe workspace and assistant.
2. Show settings and read-only mode.
3. Connect Salesforce.
4. Query open Cases.
5. Query top Opportunities.
6. Show cards, chart, table, trace, CSV, and PDF.
7. Enable debug briefly.
8. Demonstrate a proposed write and confirmation.

**Speaker script**

“I’ll now walk through the complete user journey. Watch how the tools are discovered from Salesforce, how returned records become analytics, and how the system pauses before any write. I’ll also show that schemas and debugging remain hidden unless an administrator enables them.”

---

## Slide 20 — Roadmap

**On screen**

- Asynchronous jobs for very long requests
- Additional visualization types and dashboards
- Scheduled reports and saved prompts
- Configurable audit retention
- Sandbox integration tests and evaluation datasets
- More MCP servers and AI providers

**Speaker script**

“The current services are intentionally isolated, so the next steps are straightforward. Long requests can move to background jobs, the response contract can support richer charts, and saved prompts or scheduled reporting can build on the same secure connection and policy model.”

---

## Slide 21 — Closing

**On screen**

- Natural-language Salesforce access
- Frappe-controlled security and governance
- Provider flexibility
- Useful analytics and exports
- Human confirmation for change

**Speaker script**

“Salesforce Headless MCP AI combines conversational access with practical enterprise controls. Frappe owns identity, configuration, safety, diagnostics, and auditability; Salesforce owns record authorization; and the selected AI provider supplies reasoning and tool selection. The result is a flexible assistant that can answer useful questions and take action without giving up control.”

---

## Questions and backup talking points

### Does the AI bypass Salesforce permissions?

“No. MCP calls use the connected Salesforce user. Salesforce applies that user’s CRUD, field-level security, sharing rules, profile, and permission sets.”

### Can we keep data on-premises?

“The app supports a local OpenAI-compatible LLM. Salesforce requests still go to Salesforce Hosted MCP, while the LLM endpoint can be controlled by the organization.”

### Why is confirmation necessary if Salesforce already has permissions?

“Salesforce permissions answer whether the user may perform an operation. Confirmation answers whether the user intended this specific AI-proposed operation now.”

### Can administrators see user tokens?

“Tokens and secrets use encrypted Password fields and are never returned by the application APIs. Backend services retrieve them only when needed.”

### What happens when an access token expires?

“The backend refreshes it using the encrypted refresh token. If refresh fails, it removes token material and requires reconnection.”

### Why not render the LLM’s Markdown table?

“Structured MCP data is more reliable than parsing generated prose. The backend creates deterministic tables, metrics, charts, and exports from tool results.”

### Presenter preflight checklist

- Use a dedicated Salesforce demo user and non-sensitive records.
- Confirm MCP server status and External Client App scopes.
- Confirm the AI model supports tool calling.
- Keep the first demonstration in read-only mode.
- Pre-create one harmless record suitable for a write demo.
- Test CSV/PDF downloads in the presentation browser.
- Confirm object definitions are absent; keep Debug off initially and enable it only to explain diagnostics.
- Have screenshots available in case an external service is unavailable.
