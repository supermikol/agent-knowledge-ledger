"""Exercise browser file intake and member contributions across fresh MCP clients."""

import asyncio
import base64
import hashlib
import io
import json
from contextlib import asynccontextmanager
from html.parser import HTMLParser
from http.client import HTTPConnection
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
import zipfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


ROOT = Path(__file__).resolve().parents[1]


class Inputs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hidden = {}

    def handle_starttag(self, tag, attrs):
        info = dict(attrs)
        if tag == "input" and info.get("type") == "hidden":
            self.hidden[info["name"]] = info["value"]


def request(url, path="/", pairs=None, *, origin=None):
    address = urlsplit(url)
    conn = HTTPConnection(address.hostname, address.port, timeout=10)
    try:
        headers = {"Origin": origin} if origin is not None else {}
        payload = None
        if pairs is not None:
            segments = []
            for name, value in pairs.items():
                disposition = f'Content-Disposition: form-data; name="{name}"'
                if isinstance(value, tuple):
                    filename, data = value
                    disposition += f'; filename="{filename}"'
                else:
                    data = str(value).encode()
                segments += [b"--ledger-doc-boundary", disposition.encode(), b"", data]
            payload = b"\r\n".join(segments + [b"--ledger-doc-boundary--", b""])
            headers["Content-Type"] = "multipart/form-data; boundary=ledger-doc-boundary"
        conn.request("GET" if pairs is None else "POST", path, payload, headers)
        response = conn.getresponse()
        return response.status, response.read().decode()
    finally:
        conn.close()


def form(url, path="/"):
    status, body = request(url, path)
    assert status == 200
    inputs = Inputs()
    inputs.feed(body)
    return inputs.hidden


def fixture():
    word = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as archive:
        # Freeze the ZIP member dates so independent runs get the same input fingerprint.
        def write(name, content):
            archive.writestr(zipfile.ZipInfo(name), content, compress_type=zipfile.ZIP_DEFLATED)

        write("[Content_Types].xml", (
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
            'wordprocessingml.document.main+xml"/></Types>'))
        write("_rels/.rels", (
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
            'officeDocument" Target="word/document.xml"/></Relationships>'))
        write("word/document.xml", f'<w:document xmlns:w="{word}"><w:body>'
                         '<w:p><w:r><w:t>Glint alignment notebook</w:t></w:r></w:p>'
                         '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Use a copper fiducial.</w:t></w:r></w:p>'
                         '</w:tc></w:tr></w:tbl></w:body></w:document>')
    return raw.getvalue()


@asynccontextmanager
async def connect(db, audience, member, contributions=False):
    args = ["-m", "knowledge_ledger.mcp_server", "--db", str(db), "--audience", audience, "--member", member]
    if contributions:
        args.append("--allow-documents")
    params = StdioServerParameters(command=sys.executable, args=args, cwd=ROOT)
    async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as client:
        await client.initialize()
        yield client


async def call(client, tool, **args):
    result = await client.call_tool(tool, args)
    assert not result.isError and result.structuredContent is not None, result.content
    return result.structuredContent


async def exercise(db, url):
    data = fixture()
    first = {**form(url), "audience": "field", "file": ("alignment.docx", data), "author": "Fixture operator"}
    rid = first["id"]
    assert request(url, "/share", {**first, "token": ""})[0] == 403
    assert request(url, "/share", first, origin="https://unrelated.example")[0] == 403
    assert request(url, "/share", {**first, "file": ("too-long.txt", b"a" * 64_001)})[0] == 400
    assert request(url, "/share", {**first, "file": ("broken.docx", b"no document")})[0] == 400
    async with connect(db, "field", "reader") as client:
        assert (await client.call_tool("read", {"record_id": rid})).isError
    for _ in range(2):
        status, receipt = request(url, "/share", first)
        assert status == 200 and "Document shared" in receipt
    indented = "    Use an amber fiducial.\n"
    with_text = {**form(url, "/?revise=" + rid), "text": indented, "format": "markdown"}
    assert request(url, "/share", with_text)[0] == 200
    status, replay = request(url, "/share", first)
    assert status == 200 and "revision 1" in replay and "Download original file" in replay
    assert request(url, "/share", {**first, "file": ("conflict.txt", b"Different")})[0] == 400

    async with connect(db, "field", "writer", True) as client:
        version = await call(client, "history", record_id=rid)
        assert [row["revision"] for row in version["items"]] == [2, 1]
        old = await call(client, "read", record_id=rid, digest=version["items"][1]["digest"])
        assert old["body"] == "Glint alignment notebook\nUse a copper fiducial."
        assert old["document"]["sha256"] == hashlib.sha256(data).hexdigest()
        assert old["document"]["filename"] == "alignment.docx" and old["document"]["origin"] == "upload"
        offset, contents = 0, bytearray()
        while offset is not None:
            chunk = await call(client, "read_document_file", record_id=rid, digest=old["digest"], offset=offset, limit=137)
            assert chunk["offset"] == offset and chunk["sha256"] == hashlib.sha256(data).hexdigest()
            contents.extend(base64.b64decode(chunk["content_base64"], validate=True))
            offset = chunk["next_offset"]
        assert len(data) > 137 and bytes(contents) == data
        assert (await client.call_tool("read_document_file", {"record_id": rid})).isError
        address = urlsplit(url)
        download = HTTPConnection(address.hostname, address.port, timeout=10)
        try:
            download.request("GET", f"/download?id={rid}&digest={old['digest']}")
            response = download.getresponse()
            assert response.status == 200 and response.read() == data
            assert "alignment.docx" in response.getheader("Content-Disposition")
        finally:
            download.close()
        output_path = db.parent / "retrieved.docx"
        subprocess.run([sys.executable, "-m", "knowledge_ledger", "document", "download", "--db", str(db),
                        "--id", rid, "--digest", old["digest"], "--out", str(output_path)],
                       cwd=ROOT, check=True, capture_output=True)
        assert output_path.read_bytes() == data
        current = await call(client, "read", record_id=rid)
        assert current["body"] == indented, "exact document read changed Markdown indentation or terminal newline"
        assert current["document"]["origin"] == "entered"
        assert current["document"]["format"] == "markdown" and current["status"] == "provided"
        exported = {k: v for k, v in current.items() if k not in {"digest", "current"}}
        imported = {**exported, "revision": 3, "body": "New text with an old fingerprint."}
        batch = db.parent / "import.json"
        batch.write_text(json.dumps([imported]), encoding="utf-8")
        apply_args = [sys.executable, "-m", "knowledge_ledger", "apply", "--db", str(db), "--file", str(batch)]
        conflict = subprocess.run(apply_args, cwd=ROOT, capture_output=True)
        assert conflict.returncode != 0, "operator import accepted an inconsistent entered-text fingerprint"
        before = await call(client, "read", record_id=rid)
        assert before["digest"] == current["digest"]
        exact = imported["body"].encode("utf-8")
        imported["document"] = {**imported["document"], "bytes": len(exact),
                                "sha256": hashlib.sha256(exact).hexdigest()}
        batch.write_text(json.dumps([imported]), encoding="utf-8")
        subprocess.run(apply_args, cwd=ROOT, check=True, capture_output=True)
        assert (await call(client, "read", record_id=rid))["revision"] == 3

        file_bytes = "# Aperture note\nMeasure the iris at zenith.\n".encode()
        upload = dict(doc_key="notebook", title="Aperture note", filename="bench.md",
                      content_base64=base64.b64encode(file_bytes).decode(), tags=["optics"])
        shared = await call(client, "upload_doc", **upload)
        assert (await call(client, "upload_doc", **upload))["digest"] == shared["digest"]
        bad = {**upload, "doc_key": "bad-encoding", "content_base64": "not valid base64"}
        assert (await client.call_tool("upload_doc", bad)).isError

    async with connect(db, "review", "reviewer", True) as reviewer:
        hits = await call(reviewer, "search", query="iris")
        assert shared["record_id"] in [entry["record_id"] for entry in hits["items"]]
        opened = await call(reviewer, "read", record_id=shared["record_id"], digest=shared["digest"])
        assert opened["document"]["author"] == "writer" and "Measure the iris at zenith." in opened["body"]
        assert opened["document"]["sha256"] == hashlib.sha256(file_bytes).hexdigest()
        cite = {"record_id": opened["record_id"], "digest": opened["digest"]}
        note = await call(reviewer, "capture", title="Aperture handoff", request_id="new-shift",
                          body="The notebook records an iris measurement at zenith.", citations=[cite])
        private = await call(reviewer, "add_input_doc", doc_key="notebook", title="Unreviewed claim",
                             text="The author calls this an adopted procedure.", tags=["optics"])
        assert private["record_id"] != shared["record_id"] and private["status"] == "provided"
        secret_bytes = b"Synthetic review source."
        private_file = await call(reviewer, "upload_doc", doc_key="notebook", title="Review source",
                                  revision=2, filename="review.txt", content_base64=base64.b64encode(secret_bytes).decode())
        assert private_file["record_id"] == private["record_id"]

    async with connect(db, "review", "independent-reader") as reader:
        names = {t.name for t in (await reader.list_tools()).tools}
        assert {"list_documents", "read_document_file"} <= names and not {"upload_doc", "add_input_doc"} & names
        hidden_file = await call(reader, "read_document_file", record_id=private_file["record_id"])
        assert base64.b64decode(hidden_file["content_base64"]) == secret_bytes
        found = []
        after = ""
        while True:
            page = await call(reader, "list_documents", limit=1, after=after)
            found.extend(row["record_id"] for row in page["items"])
            if not page["has_more"]:
                assert page["next_after"] is None
                break
            assert not after or page["next_after"] > after
            after = page["next_after"]
        assert sorted(found) == sorted([rid, shared["record_id"], private["record_id"]])
        filtered = await call(reader, "list_documents", origin="upload", query="BENCH.MD")
        assert [item["digest"] for item in filtered["items"]] == [shared["digest"]]
        assert filtered["items"][0]["document"]["filename"] == "bench.md"
        saved = await call(reader, "read", record_id=note["record_id"])
        assert saved["citations"] == [cite]
        item = await call(reader, "read", record_id=private["record_id"])
        assert item["document"]["author"] == "reviewer" and item["audience"] == "review"
    async with connect(db, "field", "another-writer", True) as reader:
        assert (await reader.call_tool("read", {"record_id": private["record_id"]})).isError
        assert (await reader.call_tool("read_document_file", {"record_id": private_file["record_id"],
                                                              "digest": private_file["digest"]})).isError
        assert (await reader.call_tool("read_document_file", {"record_id": rid, "digest": shared["digest"]})).isError
        field_docs = await call(reader, "list_documents", origin="entered")
        assert [item["record_id"] for item in field_docs["items"]] == [rid]
        separate = await call(reader, "add_input_doc", doc_key="notebook", title="Another notebook", text="Different source.")
        assert separate["record_id"] != shared["record_id"]
    subprocess.run([sys.executable, "-m", "knowledge_ledger", "withdraw", "--db", str(db), "--id", rid],
                   cwd=ROOT, capture_output=True, check=True)
    async with connect(db, "review", "auditor") as reader:
        revoked = await reader.call_tool("read_document_file", {"record_id": rid, "digest": old["digest"]})
        assert revoked.isError and "record unavailable" in revoked.content[0].text
    print(json.dumps({"browser_document": {"id": rid, "revisions": [3, 2, 1], "previous_sha256": old["document"]["sha256"]},
                      "member_document": cite, "review_handoff": note["record_id"],
                      "restricted_document_denied": True}, indent=2))


def main():
    with tempfile.TemporaryDirectory() as directory:
        db = Path(directory) / "documents.sqlite"
        subprocess.run([sys.executable, "-m", "knowledge_ledger", "seed", "--db", str(db)],
                       cwd=ROOT, stdout=subprocess.DEVNULL, check=True)
        server = subprocess.Popen([sys.executable, "-m", "knowledge_ledger", "document", "serve", "--db", str(db)],
                                  cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        try:
            url = server.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:"), "document server did not start"
            asyncio.run(exercise(db, url))
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
