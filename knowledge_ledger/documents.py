"""Turn an operator's selected file or entered text into a citable source revision."""

from __future__ import annotations

import base64
import binascii
import hashlib
import html
import io
import json
import re
import secrets
import uuid
import zipfile
import zlib
from email import policy
from email.parser import BytesParser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlsplit
from xml.etree import ElementTree

MAX_UPLOAD_BYTES = 4 * 1024 * 1024
MAX_XML_BYTES = 8 * 1024 * 1024
MAX_CHARS = 64_000
FORM_LIMIT = MAX_UPLOAD_BYTES + 128 * 1024
FILE_CHUNK = 64 * 1024
FORMATS = {".txt": "text", ".md": "markdown", ".markdown": "markdown", ".docx": "docx"}
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
SKIP = {W + key for key in ("del", "drawing", "pict", "txbxContent", "moveFrom")}


def label(value, limit, *, required=False):
    if (not isinstance(value, str) or len(value) > limit or (required and not value.strip())
            or any(ord(ch) < 32 or ord(ch) == 127 for ch in value)):
        raise ValueError("document metadata contains an invalid label")
    return value.strip()


def validate_metadata(value):
    fields = {"origin", "format", "filename", "author", "bytes", "sha256"}
    if not isinstance(value, dict) or value.keys() != fields:
        raise ValueError("document metadata must describe its origin, format, filename, author, bytes and sha256")
    origin, fmt = value["origin"], value["format"]
    if origin not in ("upload", "entered") or fmt not in ("text", "markdown", "docx"):
        raise ValueError("unsupported document origin or format")
    name = label(value["filename"], 180, required=origin == "upload")
    if ("/" in name or "\\" in name or (origin == "entered" and (name or fmt == "docx"))
            or (origin == "upload" and FORMATS.get(Path(name).suffix.lower()) != fmt)):
        raise ValueError("filename must match the document origin and format")
    size, digest = value["bytes"], value["sha256"]
    if type(size) is not int or not 1 <= size <= MAX_UPLOAD_BYTES:
        raise ValueError("document input must be between 1 byte and 4 MiB")
    if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("document input needs a SHA-256 digest")
    return {**value, "filename": name, "author": label(value["author"], 180)}


def utf8(data):
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError("text must be UTF-8 encoded") from error


def word_text(data):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            infos = package.infolist()
            if (len(infos) > 2048 or "[Content_Types].xml" not in package.namelist()
                    or sum(item.filename == "word/document.xml" for item in infos) != 1):
                raise ValueError("expected a DOCX package with one main document")
            main = package.getinfo("word/document.xml")
            if main.file_size > MAX_XML_BYTES:
                raise ValueError("DOCX main body exceeds the 8 MiB extraction limit")
            with package.open(main) as source:
                xml = source.read(MAX_XML_BYTES + 1)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError, zlib.error) as error:
        raise ValueError("unable to read the DOCX container") from error
    if len(xml) > MAX_XML_BYTES:
        raise ValueError("DOCX main body exceeds the 8 MiB extraction limit")
    content = utf8(xml)
    if re.search(r"<!\s*(?:doctype|entity)\b", content, re.IGNORECASE):
        raise ValueError("DOCX document type declarations are unsupported")
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as error:
        raise ValueError("invalid WordprocessingML") from error
    body = root.find(W + "body")
    if root.tag != W + "document" or body is None:
        raise ValueError("expected a WordprocessingML main body")

    # Only read main-body text. Drawings, tracked deletions and external parts can
    # contain different versions or representations of the same visible paragraph.
    chunks = []
    stack = [(body, False)]
    while stack:
        node, closing = stack.pop()
        if closing:
            chunks.append("\n")
        elif node.tag in SKIP:
            continue
        elif node.tag == W + "t":
            chunks.append(node.text or "")
        elif node.tag in (W + "br", W + "cr"):
            chunks.append("\n")
        elif node.tag == W + "tab":
            chunks.append("\t")
        else:
            if node.tag == W + "p":
                stack.append((node, True))
            stack.extend((child, False) for child in reversed(node))
    return "".join(chunks).removesuffix("\n")


def save(ledger, *, record_id, revision, title, audience, tags, body, metadata, uploaded_bytes=None):
    from .store import checksum, source_record

    if not body.strip() or "\0" in body or len(body) > MAX_CHARS:
        raise ValueError("document needs readable text of at most 64,000 characters")
    metadata = validate_metadata(metadata)
    source = metadata["filename"] or metadata["author"] or "Entered document"
    raw = {"record_id": record_id, "revision": revision, "kind": "document",
           "status": "provided", "title": title, "body": body, "audience": audience,
           "tags": tags, "source": source, "document": metadata}
    record = source_record(raw)
    if ledger.apply([record], uploaded_bytes=uploaded_bytes)["withdrawn"]:
        raise ValueError("this document has been withdrawn")
    observed = ledger.read(record["record_id"], checksum(record))
    return {k: observed[k] for k in ("record_id", "title", "revision", "digest", "status", "audience", "document")}


def upload(ledger, *, filename, data, author="", **fields):
    if not isinstance(data, bytes) or not 1 <= len(data) <= MAX_UPLOAD_BYTES:
        raise ValueError("choose a nonempty file of at most 4 MiB")
    name = re.split(r"[/\\]", filename)[-1]
    fmt = FORMATS.get(Path(name).suffix.lower())
    if not fmt:
        raise ValueError("choose a .txt, .md, .markdown or .docx file")
    meta = {"origin": "upload", "format": fmt, "filename": name, "author": author,
            "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    body = word_text(data) if fmt == "docx" else utf8(data)
    return save(ledger, **fields, body=body, metadata=meta, uploaded_bytes=data)


def enter(ledger, *, text, format="text", author="", **fields):
    if not isinstance(text, str) or format not in ("text", "markdown"):
        raise ValueError("entered documents support text and markdown")
    if len(text) > MAX_CHARS:
        raise ValueError("entered document exceeds 64,000 characters")
    data = text.encode("utf-8")
    meta = {"origin": "entered", "format": format, "filename": "", "author": author,
            "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    return save(ledger, **fields, body=text, metadata=meta)



def list_documents(ledger, query="", origin=None, limit=20, after=""):
    """Read one keyset page of current, visible document metadata."""
    from .store import page_limit

    limit = page_limit(limit)
    query = label(query, 240)
    after = label(after, 80)
    if origin not in (None, "upload", "entered"):
        raise ValueError("origin must be upload or entered")
    with ledger.transaction() as db:
        rows = db.execute("""
            SELECT h.* FROM live_heads h
            WHERE kind='document' AND audience IN (?,?) AND record_id>?
            AND (? IS NULL OR json_extract(payload, '$.document.origin')=?)
            AND (instr(lower(record_id),lower(?))
                 OR instr(lower(json_extract(payload,'$.title')),lower(?))
                 OR instr(lower(json_extract(payload,'$.document.filename')),lower(?))
                 OR instr(lower(json_extract(payload,'$.document.author')),lower(?)))
            ORDER BY record_id LIMIT ?
        """, (*ledger.visible, after, origin, origin, query, query, query, query, limit+1)).fetchall()
    items = []
    for row in rows[:limit]:
        data = json.loads(row["payload"])
        item = {key: data[key] for key in ("record_id", "title", "audience", "revision", "tags", "status", "document")}
        items.append({**item, "digest": row["digest"]})
    more = len(rows) > limit
    return {"items": items, "has_more": more, "next_after": items[-1]["record_id"] if more else None}


def read_document_file(ledger, record_id, digest=None, offset=0, limit=FILE_CHUNK):
    """Read a bounded slice from the exact file after checking current visibility."""
    if type(offset) is not int or not 0 <= offset <= MAX_UPLOAD_BYTES:
        raise ValueError("invalid byte offset")
    if type(limit) is not int or not 1 <= limit <= FILE_CHUNK:
        raise ValueError("limit must be from 1 to 65536 bytes")
    with ledger.transaction() as db:
        head = ledger._head(db, record_id)
        selected = head["digest"] if digest is None else digest
        row = db.execute("""
            SELECT v.payload, length(f.content) AS size, substr(f.content,?,?) AS chunk
            FROM document_files f JOIN revisions v ON v.record_id=f.record_id AND v.digest=f.digest
            WHERE f.record_id=? AND f.digest=?
        """, (offset + 1, limit, record_id, selected)).fetchone()
        if row is None:
            raise ValueError("uploaded file unavailable at this revision")
        if offset > row["size"]:
            raise ValueError("offset is beyond the end of this file")
        payload = json.loads(row["payload"])
    metadata = payload["document"]
    if row["size"] != metadata["bytes"]:
        raise ValueError("stored file size differs from its source fingerprint")
    end = offset + len(row["chunk"])
    return {"record_id": record_id, "revision": payload["revision"], "digest": selected,
            "filename": metadata["filename"], "sha256": metadata["sha256"], "size_bytes": row["size"],
            "offset": offset, "next_offset": end if end < row["size"] else None,
            "content_base64": base64.b64encode(row["chunk"]).decode("ascii")}


def original_bytes(ledger, record_id, digest=None):
    """Collect one pinned file for an operator download and check its input hash."""
    page = read_document_file(ledger, record_id, digest)
    info = {key: page[key] for key in ("record_id", "revision", "digest", "filename", "sha256", "size_bytes")}
    data = bytearray()
    while True:
        data.extend(base64.b64decode(page["content_base64"]))
        if page["next_offset"] is None:
            break
        page = read_document_file(ledger, record_id, info["digest"], page["next_offset"])
    if len(data) != info["size_bytes"] or hashlib.sha256(data).hexdigest() != info["sha256"]:
        raise ValueError("stored file differs from its source fingerprint")
    return info, bytes(data)


def register_document_reader(server, ledger):
    from mcp.types import ToolAnnotations

    @server.tool(name="list_documents", annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
    def browse(query: str = "", origin: str | None = None, limit: int = 20, after: str = "") -> dict[str, Any]:
        """Browse visible documents. Search titles, filenames, authors and IDs; filter origin by upload or entered."""
        return list_documents(ledger, query=query, origin=origin, limit=limit, after=after)


    @server.tool(name="read_document_file", annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
    def file_chunk(record_id: str, digest: str | None = None, offset: int = 0,
                   limit: int = FILE_CHUNK) -> dict[str, Any]:
        """Fetch original uploaded bytes as base64. Pass the returned revision digest and next_offset to continue."""
        return read_document_file(ledger, record_id, digest, offset, limit)


def register_document_tools(server, ledger):
    from mcp.types import ToolAnnotations
    from .store import checksum

    member = label(ledger.member, 180, required=True)
    edit = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False)

    def fields(doc_key, revision, title, tags):
        key = label(doc_key, 180, required=True)
        # Team clients can reuse familiar keys without colliding with other contributors.
        ident = "doc-" + checksum([ledger.audience, member, key])[:40]
        return dict(record_id=ident, revision=revision, title=title, audience=ledger.audience,
                    author=member, tags=tags or [])

    @server.tool(annotations=edit)
    def add_input_doc(doc_key: str, title: str, text: str, format: str = "text",
                      revision: int = 1, tags: list[str] | None = None) -> dict[str, Any]:
        """Share entered text or Markdown with this connection's audience. Reuse doc_key for updates."""
        return enter(ledger, text=text, format=format, **fields(doc_key, revision, title, tags))

    @server.tool(annotations=edit)
    def upload_doc(doc_key: str, title: str, filename: str, content_base64: str,
                   revision: int = 1, tags: list[str] | None = None) -> dict[str, Any]:
        """Share one selected .txt, .md or .docx file and its original bytes with this audience. Pass standard base64, up to 4 MiB decoded."""
        if len(content_base64) > 4 * ((MAX_UPLOAD_BYTES + 2) // 3):
            raise ValueError("document exceeds the 4 MiB input limit")
        try:
            data = base64.b64decode(content_base64, validate=True)
        except (ValueError, binascii.Error) as error:
            raise ValueError("expected standard base64 for the selected file") from error
        return upload(ledger, filename=filename, data=data, **fields(doc_key, revision, title, tags))

def page(title, fragment):
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>:root{{color-scheme:light dark;font:1em/1.5 "Inter","Roboto",system-ui,sans-serif}}body{{margin:3rem auto;max-width:39rem;padding:0 1rem}}
label,summary{{display:block;margin-top:1rem;font-weight:600}}input,textarea,select,button{{font:inherit;padding:.4rem}}
input:not([type=file]),textarea,select{{box-sizing:border-box;width:100%}}button{{margin:1.2rem 0}}code{{overflow-wrap:anywhere}}
a{{color:LinkText}}summary,button{{cursor:pointer}}</style><main><h1>{title}</h1>{fragment}</main></html>"""


def form(token, record=None):
    esc = lambda text: html.escape(str(text), quote=True)
    record = record or {}
    rid = record.get("record_id", "doc-" + uuid.uuid4().hex)
    version = record.get("revision", 0) + 1
    current = record.get("audience", "field")
    choices = "".join(f'<option value="{val}"{" selected" if val == current else ""}>{caption}</option>'
                      for val, caption in [("field", "Field and review"), ("review", "Review only")])
    title = "Share a new revision" if record else "Share a document"
    description = (f'<p>Revision {version} of <strong>{esc(record["title"])}</strong></p>' if record
                   else '<p>This local operator form shares a document with the selected audience. Choose a file whose full contents can be shared. Readers can download the original, including comments and metadata.</p>')
    audience_control = (f'<input type="hidden" name="audience" value="{esc(current)}"><p>Audience: '
                        f'{"Field and review" if current == "field" else "Review only"}</p>'
                        if record else f'<label for="aud">Audience</label><select id="aud" name="audience">{choices}</select>')
    return page(title, f"""{description}<form method="post" action="/share" enctype="multipart/form-data">
<input type="hidden" name="token" value="{esc(token)}"><input type="hidden" name="id" value="{esc(rid)}">
<input type="hidden" name="revision" value="{version}"><label for="file">Upload a file</label>
<input type="file" id="file" name="file" accept=".txt,.md,.markdown,.docx">
<label for="text">Or enter document text</label><textarea id="text" name="text" rows="7"></textarea>
<label for="title">Title</label><input id="title" name="title" maxlength="240" value="{esc(record.get('title',''))}" placeholder="Defaults to the filename or first line">
{audience_control}
<details><summary>Source details</summary><label for="author">Contributor or source label</label>
<input id="author" name="author" maxlength="180" value="{esc(record.get('document',{}).get('author',''))}">
<label for="tags">Tags (comma-separated)</label><input id="tags" name="tags" value="{esc(', '.join(record.get('tags',[])))}" placeholder="calibration, weather">
<label for="format">Entered text format</label><select id="format" name="format"><option value="text">Plain text</option>
<option value="markdown"{" selected" if record.get("document",{}).get("format") == "markdown" else ""}>Markdown</option></select></details>
<button type="submit">Share this revision</button></form>""")


def parts(content_type, body):
    if "\n" in content_type or "\r" in content_type:
        raise ValueError("invalid form encoding")
    message = BytesParser(policy=policy.default).parsebytes(
        b"MIME-Version: 1.0\r\nContent-Type: " + content_type.encode("ascii") + b"\r\n\r\n" + body)
    if message.get_content_type() != "multipart/form-data" or not message.is_multipart() or message.defects:
        raise ValueError("expected a multipart form")
    allowed = {"token", "id", "revision", "file", "text", "title", "audience", "author", "tags", "format"}
    values = {}
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if (part.get_content_disposition() != "form-data" or part.is_multipart()
                or name not in allowed or name in values):
            raise ValueError("unexpected form field")
        data = part.get_payload(decode=True)
        if name == "file":
            values[name] = (part.get_filename() or "", data)
        else:
            values[name] = utf8(data)
    return values


def serve(db, port=0):
    """Serve only the trusted operator's local form, with host and per-process CSRF checks."""
    from .store import Ledger

    operator = Ledger(db, "review")
    token = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def send_page(self, status, document):
            data = document.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def allowed_host(self):
            if self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}":
                return True
            self.send_error(HTTPStatus.FORBIDDEN, "Local operator only")
            return False

        def do_GET(self):
            if not self.allowed_host():
                return
            url = urlsplit(self.path)
            if url.path == "/download":
                query = parse_qs(url.query)
                try:
                    info, data = original_bytes(operator, query.get("id", [""])[0], query.get("digest", [""])[0])
                except ValueError:
                    self.send_error(HTTPStatus.NOT_FOUND, "Original file unavailable")
                    return
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(info["filename"], safe=""))
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(data)
                return
            if url.path != "/":
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            try:
                rid = parse_qs(url.query).get("revise", [""])[0]
                prior = operator.read(rid) if rid else None
                if prior and prior["kind"] != "document":
                    raise ValueError("select a shared document")
                self.send_page(HTTPStatus.OK, form(token, prior))
            except ValueError as error:
                self.send_error(HTTPStatus.BAD_REQUEST, str(error))

        def do_POST(self):
            if not self.allowed_host():
                return
            if self.path != "/share":
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            origin = self.headers.get("Origin")
            if origin is not None and origin != "http://" + self.headers["Host"]:
                self.send_error(HTTPStatus.FORBIDDEN, "Invalid form origin")
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= FORM_LIMIT:
                    self.send_error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                    return
                values = parts(self.headers.get("Content-Type", ""), self.rfile.read(size))
                if not secrets.compare_digest(values.get("token", "").encode(), token.encode()):
                    self.send_error(HTTPStatus.FORBIDDEN, "Invalid form token")
                    return
                name, data = values.get("file", ("", b""))
                text = values.get("text", "")
                if bool(name) == bool(text.strip()):
                    raise ValueError("choose one file or enter one document")
                fallback = Path(re.split(r"[/\\]", name)[-1]).stem if name else text.strip().splitlines()[0]
                fields = dict(record_id=values["id"], revision=int(values["revision"]),
                              title=values.get("title", "").strip() or fallback[:240],
                              audience=values["audience"], author=values.get("author", ""),
                              tags=[s.strip() for s in values.get("tags", "").split(",") if s.strip()])
                if name:
                    result = upload(operator, filename=name, data=data, **fields)
                else:
                    result = enter(operator, text=text, format=values.get("format", "text"), **fields)
                rid, digest = result["record_id"], result["digest"]
                fragment = (f'<p>{html.escape(result["title"])} · revision {result["revision"]} · '
                            f'{"Field and review" if result["audience"] == "field" else "Review only"}</p>'
                            f'<p>Citation<br><code>{rid}@{digest}</code></p>'
                            f'<p><a href="/?revise={quote(rid)}">Add the next revision</a> · '
                            '<a href="/">Share another document</a></p>')
                if result["document"]["origin"] == "upload":
                    fragment += f'<p><a href="/download?id={quote(rid)}&amp;digest={digest}">Download original file</a></p>'
                self.send_page(HTTPStatus.OK, page("Document shared", fragment))
            except (ValueError, KeyError) as error:
                self.send_page(HTTPStatus.BAD_REQUEST, page("Couldn’t share this document",
                               f'<p>{html.escape(str(error))}</p><p>Use your browser’s Back button to edit the form.</p>'))

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
