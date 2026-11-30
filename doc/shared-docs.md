# Share a document with your agents

A teammate can submit a file or enter an original note. The ledger gives the document an ID and immutable revision, indexes its readable text, and lets teammates in the same audience find and cite it.

## From a connected agent

The host operator enables document contributions on a member's MCP connection. The client receives two tools, `upload_doc` for selected file bytes and `add_input_doc` for entered text. The server assigns the contributor and audience from that connection. The `document.author` label on an agent contribution identifies its submitter. The document itself may name a different original author. For an existing shared SSH host, put the member and contribution flag in the operator-controlled forced command. [Shared-host setup](shared-host.md)

For example, attach a Markdown notebook in an agent app that can read the attachment and ask:

> Share this alignment notebook with our ledger. Use the document key `alignment-notebook` and tag it `optics`. Give me the document citation.

Someone else on the team can use the read-only `list_documents` tool to browse visible shared documents before searching their bodies. A new chat can start with this request:

> Find the alignment notebook. Read the passage about the fiducial and cite the revision before recording a shift handoff.

For a directly entered document, give the agent the text and ask it to share a new document. A contributor can reuse their document key with the next revision number to make an update. The server namespaces that key by member and audience. Identical retries return the original receipt. Reusing a revision number with different content is rejected.

### MCP example

The operator can start a field connection for a fictional contributor with this command:

```sh
.venv/bin/python -m knowledge_ledger.mcp_server --db team.sqlite --audience field --member observer --allow-documents
```

To contribute text, call `add_input_doc` with the following arguments:

```json
{
  "doc_key": "alignment-notebook",
  "title": "Alignment notebook",
  "text": "Use the copper fiducial when measuring the grid.",
  "format": "text",
  "tags": ["optics"]
}
```

To contribute a file, call `upload_doc` with `doc_key`, `title`, a basename in `filename` and its actual bytes encoded in `content_base64`. The client reads the specifically selected file. The server accepts no filesystem path from the tool. A successful receipt includes the document ID, revision, digest, audience and provenance. A read-only connection can still retrieve shared documents within its audience.

## From the operator’s browser

The form runs on the trusted operator’s computer, binds to loopback and writes to the selected database. Local access to that computer is the operator boundary. From the checkout, start the form and open the URL it prints:

```sh
.venv/bin/knowledge-ledger document serve --db team.sqlite
```

Choose a file or type text, select the audience and choose **Share this revision**. Pick a file whose entire contents are suitable for that audience, including embedded images, comments and metadata. The receipt displays a full citation. Choose **Add the next revision** to replace the current searchable version while preserving its earlier citation. The local operator can also reopen that form at `/?revise=DOCUMENT_ID` on the printed URL. The default field audience includes field and review readers. **Review only** restricts the document to review connections.

## Browse from the CLI

```sh
.venv/bin/knowledge-ledger document list --db team.sqlite --audience field
.venv/bin/knowledge-ledger document list --db team.sqlite --audience review --origin upload --query alignment
```

Choose `--origin upload` for uploaded files or `--origin entered` for entered text. Browse returns current titles, provenance, IDs, revisions and digests. The optional query matches the title, filename, author or document ID. Use `--limit` to set the page size and pass the returned `next_after` value to `--after` for the next page.

## What the document preserves

| Input | Saved in the revision |
| --- | --- |
| UTF-8 plain text or Markdown | Searchable text, document format, byte count and SHA-256 digest of the supplied input. Uploaded files include the basename and original bytes; entered text is labeled as entered. |
| DOCX | Text runs from the main document body, including paragraphs in tables, with paragraph and line breaks. Readers can download the exact Word file, including its original layout, comments and embedded content. |
| Every document | Title, submitter or operator-provided source label, audience, tags, revision, and a separate digest for the complete ledger record. The status is `provided`. An adopted decision must come from the operator’s decision records. |

The input limit is 4 MiB. The DOCX main body must contain UTF-8 WordprocessingML and fit within 8 MiB when expanded. Extracted text must contain 1 to 64,000 characters. The reader omits layout, images, headers, footers, notes and tracked deletions. Scans and PDF files require conversion to a supported format. Empty, unsupported and oversized inputs return an error before a revision is written.

## Retrieve the original file

The upload, searchable text and file fingerprint commit together in one SQLite transaction. The operator form offers **Download original file** after an upload. From a terminal, use the citation returned when the file was shared:

```sh
.venv/bin/knowledge-ledger document download --db team.sqlite --audience field \
    --id DOCUMENT_ID --digest REVISION_DIGEST --out original.docx
```

A connected reader can call `read_document_file(record_id, digest)`. Each response includes the original filename, input SHA-256, total size and a base64 chunk. Decode each chunk independently, concatenate the bytes and compare the complete SHA-256. If `next_offset` is present, use it with the returned revision digest for the next request. Each chunk rechecks the connection's visibility. The maximum chunk is 65,536 bytes. Entered text is directly available from `read`; the file download applies to uploaded revisions.

Search returns current visible revisions. Exact reads and history recover earlier revisions until the source is withdrawn. A new handoff must cite the current revision.

## Verify from a checkout

After installing the [quickstart environment](../README.md#quickstart), run the document checks.

```sh
.venv/bin/python evals/documents.py
```

The evaluation submits a real DOCX byte stream to the form and revises the document with entered text. It also runs distinct member MCP clients to upload Markdown, contribute text, find a colleague's document, append a cited handoff and check access after reconnecting. It compares the submitted Word file byte-for-byte with downloads through HTTP, the CLI and paged MCP reads. The browser portion exercises the real form and HTTP routes using a protocol client.

## Acceptance checks

| Failure | Observable check |
| --- | --- |
| A file upload or pasted note is silently dropped or becomes an adopted decision | Submit a real multipart file and entered text, then find the resulting documents and inspect their text, status and provenance from a separate MCP client. |
| Two submissions overwrite the same revision | Replay identical input, try conflicting input at that revision, then share a new revision. Recover both exact versions from the second client. |
| An upload shows the wrong audience, format or fingerprint | Open a field document from a review client, confirm a review-only document is unavailable in field, and compare the stored source hash with the uploaded bytes. |
| The original file cannot be recovered, or a caller uses its digest outside the permitted record | Reassemble an uploaded DOCX over the reader’s MCP connection and compare all bytes against the submitted file. Try another record ID, an entered revision and the same pin after withdrawal. |
| An unreadable or oversized upload leaves a misleading search record | Reject malformed uploads, then inspect the ledger for the attempted document ID. |
| The UI accepts a write without the local form token | Submit a real HTTP request missing the token and inspect the store for side effects. |
