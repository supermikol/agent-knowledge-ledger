# Share one ledger over SSH

Two teammates can run different agent apps on their laptops and use one SQLite file on a host they already trust. Each app starts a local SSH client. The host authenticates the key, starts a ledger process with the assigned audience and participant labels, and carries MCP over standard input and output. A teammate can reconnect later and recover a handoff from the same database.

## On the existing SSH host

Install the fork with its MCP extra in an operator-controlled virtual environment. Create or seed the database on the host. Give the ledger's OS account read and write access to its database directory. Keep the key assignments, executable, environment and database under operator control. Direct shell or filesystem access to that account would allow a person to read the stored records.

Give each teammate or device its own key. In the ledger account's authorized keys file, bind each public key to one command. These are example paths and public-key placeholders. Replace them with the absolute paths on your host and the actual public keys. Keep each entry on one line.

```text
restrict,command="exec /srv/ledger/venv/bin/python -I -m knowledge_ledger.mcp_server --db /srv/ledger/state/team.sqlite --audience field --member outgoing-operator --client-label sender --allow-documents" ssh-ed25519 OUTGOING_PUBLIC_KEY
restrict,command="exec /srv/ledger/venv/bin/python -I -m knowledge_ledger.mcp_server --db /srv/ledger/state/team.sqlite --audience field --member incoming-lead --client-label receiver --allow-documents" ssh-ed25519 INCOMING_PUBLIC_KEY
```

Both keys use the field audience so both teammates can see each other’s documents and action logs.

The forced command fixes the database, audience, member and client label. Include `--allow-documents` for teammates who may share a selected file or entered document through their agent. The `restrict` option disables forwarding, terminal allocation and the SSH account's user rc file. Apply these entries to an account configured for key-only access. Each new action log entry stores the member and client set by that forced command. The operator controls which keys can use each connection and revokes them on the host. [OpenSSH authorized keys options](https://man.openbsd.org/sshd.8#AUTHORIZED_KEYS_FILE_FORMAT)

## On each laptop

Verify the host's key with the operator and install it in the laptop's known-hosts file. Configure an SSH alias with the laptop's own identity. The sample hostname uses a reserved example domain.

```sshconfig
Host team-ledger
    HostName ledger.example
    User ledger
    IdentityFile ~/.ssh/team-ledger
    IdentitiesOnly yes
    BatchMode yes
    StrictHostKeyChecking yes
    ControlPath none
```

The SSH keys stay on their respective laptops. `ControlPath none` gives each launch its own authenticated connection. Configure the agent's stdio MCP entry to use the alias. The host supplies the command that SSH runs. [OpenSSH client options](https://man.openbsd.org/ssh_config.5)

```json
{
  "mcpServers": {
    "knowledge-ledger": {
      "command": "ssh",
      "args": ["-T", "team-ledger"]
    }
  }
}
```

For an agent using the installable plugin, select the SSH alias once with `python3 plugins/team-knowledge/connect.py --ssh team-ledger`. The plugin installs the MCP entry for the client. Use the manual JSON entry above for other clients. [Install the plugin](shared-skills.md)

## Check both connections

For the optional review-only visibility exercise, use a separate reviewer key with `--audience review` and its own member and client labels. With a seeded ledger, have the field client read the clear-sky rule and save a note with its exact citation. Have the review client discover handoffs and read that note by its ID and digest. Then call `read` for `receiver-notes` from both clients. The field connection should receive `record unavailable`. The review connection should receive the instrument observation.

This sequence passed with an unprivileged OpenSSH daemon on loopback, two disposable Ed25519 identities, two MCP SDK client sessions and one SQLite file. The review client recovered the field client's exact body, digest and source citation after the first connection closed. A team's network reachability, host-key distribution and specific agent UI still need to be verified on its own devices.

## Upgrade the host

Use a single operator-controlled environment and SQLite file on the shared host. Take a consistent SQLite backup, note the running version, and drain existing ledger stdio processes before switching versions. This matters for withdrawals. A process still running the previous server understands the old revision table and can continue serving rows the new host has withdrawn.

Update the host checkout to the release you intend to run, preserving local changes using your usual Git workflow. Keep the same interpreter location that the forced commands select. From the updated checkout:

```sh
.venv/bin/python -m pip install --upgrade '.[mcp]'
.venv/bin/knowledge-ledger list-skills --db /srv/ledger/state/team.sqlite --limit 1
```

Opening the catalog adds the draft, package and withdrawal tables to the existing database. Check an existing text-only skill and its digest if one was previously published. Keep the host on the new version after withdrawals. A rollback requires an operator to account for subsequent publications and withdrawals before serving data with older software.

A new SSH session starts the updated host through the same forced command. Retain the existing key, audience, member, client label and document-sharing choices for every participant. To grant a specific author the ability to work on private drafts, add `--allow-skill-authoring` to that key's existing forced command. Publication and withdrawal remain operator CLI operations. To revoke a key or reduce an audience or author grant, end its active server sessions and apply the new binding before reconnecting. SSH authenticates at connection time; changing authorized keys alone leaves previously authenticated sessions alive. Published skill withdrawal takes effect on existing **upgraded** connections without a reconnect.

For a single-machine local installation, that machine acts as the host and its configured Python interpreter needs the updated package. For a remote installation, the employee keeps the existing Python 3 plugin bridge and SSH client. The JavaScript engine lives only on the shared host. An employee who uses the Codex plugin also updates its discovery instructions once. Later skill revisions require just another lookup. [Employee update steps](client-skill-upgrade.md)

Run `.venv/bin/python evals/skill_ssh.py` on a POSIX host with a locally runnable OpenSSH daemon, client and key generator to check the two-key path. It creates temporary keys and a pinned host key, listens only on loopback and uses its own configuration. The author saves a review-audience draft and the operator publishes it. A reader runs the calculator, then the same reader key reconnects under a narrower grant and the host rejects another run.
