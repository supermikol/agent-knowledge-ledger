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
