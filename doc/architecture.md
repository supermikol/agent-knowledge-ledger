# Designing shared memory an agent can cite

Two teammates can use different AI assistants and still build on the same work. Each assistant opens its own connection, reads what its user can see, and leaves a separate contribution tied to the original evidence. A colleague can discover that contribution from a fresh chat. The shared state lives in the ledger.

A search for “calibration cadence” can find a draft experiment, an operating decision and a cold-weather exception. All three mention intervals. Ranking answers which records match the words. The shift lead needs to know which record has authority under tonight's conditions.

In the larger knowledge system I built, the agent chooses how to investigate and the service enforces which evidence it can read and cite. I kept that division in this public implementation. It leaves the reasoning visible in a tool trace, and lets a reviewer test the storage guarantees without paying for a model call.

```mermaid
flowchart LR
    P["Outgoing operator"] --> A["First AI agent"]
    Q["Incoming shift lead"] --> B["Second AI agent · fresh chat"]
    A -->|"Record open question + citations"| M["MCP tools · session audience"]
    B -->|"Find prior handoff, verify sources, contribute follow-up"| M
    O["Source owner"] -->|"Import adopted decision"| L[("Shared records + revisions")]
    M -->|"Read / capture"| L
    L -->|"Index current visible records"| I["Audience-specific search"]
    M -->|"Find relevant records"| I
```

### A result carries enough information to challenge it

Search uses SQLite FTS5 with BM25 ranking. A natural-language query becomes a set of literal search terms; title matches receive more weight than body matches. Tag discovery matches an exact label and works even if a record uses different words. Both return current visible records, a bounded result list and a `has_more` signal. A caller can narrow the search or raise the limit up to 50. Neither tool promises semantic recall.

The agent can open any lead by ID and SHA-256 digest. The digest identifies a canonical serialization that includes the full text, source label, status, tags, revision and audience. A citation can survive a title edit and still point to the original revision. A current read identifies the head, and history gives older digests. The digest detects a mismatch. Trust in the source's origin comes from the operator's import process.

### Authority travels with the source

The local operator imports adopted decisions, adopted exceptions, draft proposals and observations. The agent can save its own interpretation only as a recorded handoff. There is no promotion tool in the agent interface. A model can still misread evidence or write a bad summary; a valid citation establishes the exact record it cited. Evaluating whether the prose follows from that record is a separate task.

With the sample question, the draft adds context about a trial. Only the adopted decision and the frost exception set the interval. At the first shift change, an observation reports a tracking interruption during rain and omits a calibration interval. A grounded answer can tell the reader precisely what is missing.

### Retrying a write preserves its meaning

1. The client chooses a request ID and passes the note and its source digests.
2. SQLite reserves a write transaction. Each source must be visible, current and independently managed by the operator. Handoffs cite original evidence directly.
3. The note, its source links and its search entries commit together. Concurrent identical retries return the same record; changing the payload under the same request ID fails.
4. A later source revision preserves the historical citation. Withdrawal hides the source and every dependent handoff from search, discovery, reads and history. Re-importing the withdrawn source leaves it hidden. Withdrawal retains bytes in the operator's local file.

### Two tradeoffs worth inspecting

**Separate indexes for two audiences.** A single global index followed by filtering could let a restricted hit consume the first result slot. It could also let hidden text influence ranking statistics. The field index contains field records, while the review index contains field and review records. Updating both in one transaction makes the guarantee easy to inspect. Duplicated indexing becomes expensive with many overlapping permission sets.

**Exact revisions with lexical discovery.** The fork works offline and every source revision can be checked from a terminal. A synonym absent from the corpus can still yield an empty search. A semantic retriever could propose candidates behind the search interface. It would still need to enforce visibility before ranking and bind each returned passage to a readable source revision.

### How this relates to the system I built

| Engineering concern | Shared system | Public implementation a reviewer can run |
| --- | --- | --- |
| Agent-led investigation | Permission-scoped metadata lookup, text search, canonical reads and history | Independent search, discover, read and history over synthetic records |
| Contributions from different teammates | Each authenticated contributor appends their own work record. The service records the employee, agent client and source lineage. | Each agent can discover a colleague’s note in the shared audience, open its citations and append a separate follow-up. The local launch supplies the audience. |
| Source lifecycle | Selected imports, version history and withdrawal-sensitive retrieval | Atomic JSON imports, immutable revisions and withdrawal of dependent handoffs |
| Client access | Authenticated employee connections across multiple agent clients | A local MCP server with a fixed audience, plus an optional shared host with per-key SSH commands |
| Qualification | End-to-end checks at the client, permission and storage boundaries | Public CLI journeys, real SDK transport checks and inspectable agent handoffs |

The fork is suitable for local experimentation and tool integration. Hosted identity, external document synchronization, a shared web workspace and release management are part of the larger system; this repository ships the local evidence lifecycle.
