"""Optional loopback OpenSSH qualification. Requires an sshd that can run as the current user."""

import asyncio
from contextlib import asynccontextmanager
import getpass
from pathlib import Path
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from skill_calculators import FILES, SCRIPT, SKILL, TEXT, call, cli, denied


@asynccontextmanager
async def connect(config, alias):
    params = StdioServerParameters(command="ssh", args=["-F", str(config), "-T", alias])
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        await session.initialize()
        yield session


async def exercise(path, keys, commands):
    config = path / "client-config"
    async with connect(config, "author") as author, connect(config, "reader") as reader:
        draft = await call(author, "create_skill_draft", text=TEXT, files=FILES)
        assert draft["member"] == "schedule-author" and draft["audience"] == "review"
        await denied(reader, "create_skill_draft", "unknown tool", text=TEXT)
        cli(path / "team.db", "publish-skill-draft", "--member", "schedule-author", "--audience",
            "review", "--id", SKILL, "--expected-digest", draft["digest"])
        invocation = dict(skill_id=SKILL, revision=1, path=SCRIPT, input={"minutes":24, "exposure":5})
        assert (await call(reader, "run_skill_script", **invocation))["output"] == 4
    # The operator closes old sessions and reduces the same reader key's forced-command grant.
    keys.write_text(commands.replace("--audience review --member schedule-reader",
                                     "--audience field --member schedule-reader"))
    async with connect(config, "reader") as reader:
        assert not (await call(reader, "list_skills", query=SKILL))["items"]
        await denied(reader, "run_skill_script", "unavailable", **invocation)
    print("Verified named author, read-only peer and audience downgrade on the same SSH key and alias.")


def main():
    daemon = shutil.which("sshd") or "/usr/sbin/sshd"
    with tempfile.TemporaryDirectory(prefix="ledger-ssh-") as directory:
        path = Path(directory).resolve()
        cli(path / "team.db", "init")
        for identity in ["host", "author", "reader"]:
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(path / identity)], check=True)
        with socket.socket() as available:
            available.bind(("127.0.0.1", 0))
            port = available.getsockname()[1]
        keys = path / "authorized"
        commands = ""
        config = ""
        for label in ["author", "reader"]:
            command = shlex.join([sys.executable, "-I", "-m", "knowledge_ledger.mcp_server", "--db",
                                  str(path / "team.db"), "--audience", "review", "--member",
                                  f"schedule-{label}"] + (["--allow-skill-authoring"] if label == "author" else []))
            key = (path / (label + ".pub")).read_text().strip()
            commands += f'restrict,command="exec {command}" {key}\n'
            config += f"""Host {label}
  HostName 127.0.0.1
  Port {port}
  User {getpass.getuser()}
  IdentityFile "{path / label}"
  IdentitiesOnly yes
  BatchMode yes
  ControlPath none
  StrictHostKeyChecking yes
  UserKnownHostsFile "{path / 'known_hosts'}"
  HostKeyAlias ledger-evaluation
"""
        keys.write_text(commands)
        keys.chmod(0o600)
        (path / "client-config").write_text(config)
        host_key = (path / "host.pub").read_text()
        (path / "known_hosts").write_text("ledger-evaluation " + host_key)
        config = path / "server-config"
        config.write_text(f"""ListenAddress 127.0.0.1
Port {port}
HostKey "{path / 'host'}"
AuthorizedKeysFile "{keys}"
PidFile "{path / 'pid'}"
AuthenticationMethods publickey
PasswordAuthentication no
KbdInteractiveAuthentication no
UsePAM no
StrictModes no
PermitUserEnvironment no
""")
        # This test does not modify the running system's sshd or the user's keys.
        log = path / "daemon.log"
        with log.open("wb") as errors:
            proc = subprocess.Popen([daemon, "-D", "-e", "-f", str(config)], stderr=errors)
        try:
            for _ in range(100):
                if proc.poll() is not None:
                    raise SystemExit(log.read_text())
                if (path / "pid").exists():
                    break
                time.sleep(0.05)
            asyncio.run(exercise(path, keys, commands))
        except Exception:
            print(log.read_text()[-2500:], file=sys.stderr)
            raise
        finally:
            proc.terminate()
            proc.wait(timeout=5)


if __name__ == "__main__":
    main()
