# lucky-cli

**English** | [中文](README.zh-CN.md)

Command-line interface for the [Lucky (gdy666)](https://github.com/gdy666/lucky) admin API (v3.x).

Lucky has **no official CLI** — its admin UI is a Vue3 web app talking to a REST API on port `16601`. This tool was reverse-engineered from Lucky's own frontend bundles (v3.8.1) and wraps the same endpoints the web UI calls: reverse proxy rules, port forwards, DDNS, SSL/ACME, WOL, Cron, STUN rules and more.

> **Disclaimer**: not affiliated with or endorsed by the Lucky project. The API is undocumented and internal — it may change between Lucky versions. Use write operations with care.

## Features

- **Read + write** management of: reverse proxy (`rp`), port forwards (`pf`), DDNS, SSL/ACME, WOL, Cron, STUN rules
- **Three auth modes**: static OpenToken (recommended), cached JWT, or interactive `login` (RSA-encrypted credential exchange, replicated from the web UI)
- **Write-op safety gate**: destructive actions require `-y/--yes`; non-interactive sessions refuse without it
- **SSH tunnel helper**: Lucky blocks non-LAN IPs by default; the CLI can auto-establish an SSH local forward to reach it
- **`raw` command**: call any `/api/...` endpoint directly with JSON body support
- Single-file, stdlib-first: only `requests` and `cryptography` needed

## Install

```bash
# dependencies
pip install requests cryptography

# the CLI itself (single file)
curl -O https://raw.githubusercontent.com/<owner>/lucky-cli/main/lucky_cli.py
chmod +x lucky_cli.py
./lucky_cli.py info
```

Or clone the repo and run `./lucky_cli.py` directly.

## Quick start

```bash
# 1. point the CLI at your Lucky instance (default http://127.0.0.1:16601)
./lucky_cli.py config set base_url http://192.168.1.10:16601

# 2a. recommended auth: OpenToken (Lucky settings → Advanced → OpenToken)
./lucky_cli.py config set open_token <your-32-char-open-token>
#    (or: export LUCKY_OPEN_TOKEN=...)

# 2b. or log in with credentials (exchanges them for a cached JWT)
./lucky_cli.py login --user root
#     prompted for password interactively; token cached in the config dir

# 3. use it
./lucky_cli.py info
./lucky_cli.py rp list
./lucky_cli.py ddns list
```

### Reaching Lucky through SSH (non-LAN hosts)

Lucky's web UI refuses non-LAN IPs by default. If the CLI runs on another host, configure an SSH tunnel once:

```bash
./lucky_cli.py config set ssh_host 192.168.1.10
./lucky_cli.py config set ssh_port 30022        # optional, default 22
./lucky_cli.py config set ssh_key ~/.ssh/id_ed25519
```

The CLI then auto-starts `ssh -f -N -L 16601:127.0.0.1:16601` when needed (disable with `--no-tunnel`).

## Commands

| Command | Actions | Description |
|---|---|---|
| `info` | — | Version / OS / module status |
| `modules` | — | Enabled module list |
| `rp` | `list` `enable` `disable` `delete` `logs` | Reverse proxy rules |
| `pf` | `list` `enable` `disable` `delete` `logs` | Port forwards |
| `ddns` | `list` `enable` `disable` `delete` `sync` | DDNS tasks (incl. manual sync) |
| `ssl` | `list` `enable` `disable` `sync` | SSL/ACME certs (incl. manual renew) |
| `wol` | `list` `wake` `shutdown` | Wake-on-LAN devices |
| `cron` | `list` `enable` `disable` `trigger` | Scheduled tasks |
| `stun` | `list` `enable` `disable` | STUN rules |
| `logs` | `rp` `ddns` `ssl` `wol` `cron` | Module logs |
| `raw` | `GET/POST/PUT/DELETE <path> [body]` | Any API endpoint, JSON body |
| `config` | `show` `set <key> <value>` | Manage local config |
| `login` | — | Credentials → cached JWT |

Global flags: `-j/--json` (raw JSON output), `--base-url`, `--token`, `--no-tunnel`, `-y/--yes` (skip write confirmation).

Examples:

```bash
./lucky_cli.py rp list                          # reverse proxy rules
./lucky_cli.py rp list -j                       # raw JSON
./lucky_cli.py rp subs                          # sub-rules: domain -> backend, hidden flags, LastErrMsg
./lucky_cli.py rp sub-add --domain x.example.top --location http://127.0.0.1:8080 -y
./lucky_cli.py rp sub-rm --domain x.example.top -y
./lucky_cli.py rp disable <RuleKey> -y             # disable a rule
./lucky_cli.py ddns sync <TaskKey> -y              # force DDNS update
./lucky_cli.py ssl list                         # certs + expiry
./lucky_cli.py raw GET /api/status/module-overview
```

## Configuration

The CLI keeps its state in one directory:

- `$LUCKY_CONFIG_DIR` if set, else
- `/opt/data/.lucky-cli` if it exists (legacy deployment), else
- `~/.config/lucky-cli` (XDG)

Files: `config.json` (base URL, SSH tunnel, auth — written `0600`), `token.json` (cached JWT, `0600`). Environment overrides: `LUCKY_OPEN_TOKEN`, `LUCKY_TOKEN`, `LUCKY_USER`, `LUCKY_PASS`, `LUCKY_CONFIG_DIR`.

## Security notes

- **Never commit `config.json` / `token.json`** — they contain your credentials.
- Credentials are only ever stored locally (`0600`) or read from env vars; nothing is transmitted anywhere except to your Lucky instance.
- Auth precedence: `--token <JWT>` → `LUCKY_OPEN_TOKEN`/config OpenToken → cached JWT → credential login.
- Write operations confirm interactively and refuse in non-interactive sessions without `-y`.

## API documentation

See [docs/api-endpoints.md](docs/api-endpoints.md) for the reverse-engineered endpoint map (auth flow, reverse proxy, port forwards, DDNS, SSL, WOL, Cron, STUN, Docker module).

## Hermes Agent skill

A ready-to-install [Hermes Agent](https://hermes-agent.nousresearch.com/docs) skill ships in [`skills/lucky-cli/`](skills/lucky-cli/) — copy that directory into your profile's `skills/` folder and the agent gains Lucky management capabilities through this CLI. See its `SKILL.md` for setup.

## License

MITNC-1.0 (MIT + NO CLAUDE), Copyright © 2026 lrvy — see [LICENSE](LICENSE).
