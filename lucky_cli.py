#!/usr/bin/env python3
"""lucky_cli — CLI for the Lucky (gdy666) admin API (v3.x, e.g. 3.8.1).

Copyright (C) 2026 lrvy. Released under MITNC-1.0 (LicenseRef-MITNC-1.0).

Reverse-engineered from Lucky's own Vue3 admin frontend bundles; every endpoint
and payload shape below matches what the web UI itself calls.

Auth: GET /api/login/challenge -> RSA(PKCS#1 v1.5) encrypt JSON payload
(chunked at 120 utf-8 bytes, '.'-joined, JSEncrypt-compatible) ->
POST /api/login with Lucky-Login-Session header -> JWT token used as
'Lucky-Admin-Token' header.

Requires: python3, requests, cryptography (`pip install requests cryptography`).
"""
import argparse
import base64
import getpass
import json
import os
import secrets
import socket
import subprocess
import sys
import time

try:
    import requests
except ImportError:
    requests = None

try:
    from cryptography.hazmat.primitives.asymmetric import padding
    from cryptography.hazmat.primitives.serialization import load_pem_public_key
except ImportError:
    padding = load_pem_public_key = None

DEFAULT_BASE = "http://127.0.0.1:16601"


def _default_config_dir():
    """Config dir: $LUCKY_CONFIG_DIR > legacy /opt/data/.lucky-cli (if present)
    > XDG ~/.config/lucky-cli."""
    legacy = "/opt/data/.lucky-cli"
    if os.path.isdir(legacy):
        return legacy
    return os.path.join(
        os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")),
        "lucky-cli",
    )


CONFIG_DIR = os.environ.get("LUCKY_CONFIG_DIR") or _default_config_dir()
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")
TOKEN_PATH = os.path.join(CONFIG_DIR, "token.json")

DEFAULT_CONFIG = {
    "base_url": DEFAULT_BASE,
    "ssh_host": "",
    "ssh_port": "22",
    "ssh_key": "",
    "open_token": "",
    "user": "",
    "password": "",
}


def die(msg, code=1):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(code)


def load_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return None


def save_json(path, data, private=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
    if private:
        os.chmod(path, 0o600)


def get_config():
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(load_json(CONFIG_PATH) or {})
    return cfg


def save_config(cfg):
    save_json(CONFIG_PATH, cfg, private=True)


# ---------------------------------------------------------------- HTTP ----
def http(method, path, base, token=None, params=None, body=None, timeout=20,
         headers_hint=None, body_hint=None):
    """Return (status_code, parsed_json_or_None, raw_text).
    token: JWT str → 'Lucky-Admin-Token' header; dict → merged as headers
    (e.g. {'openToken': ...})."""
    url = base.rstrip("/") + path
    headers = {"Content-Type": "application/json"}
    if isinstance(token, dict):
        headers.update(token)
    elif token:
        headers["Lucky-Admin-Token"] = token
    if headers_hint:
        headers.update(headers_hint)
    body = body if body is not None else body_hint
    kwargs = dict(params=params, timeout=timeout, headers=headers)
    if body is not None:
        kwargs["json"] = body
    if requests is not None:
        r = requests.request(method, url, **kwargs)
        try:
            return r.status_code, r.json(), r.text
        except Exception:
            return r.status_code, None, r.text
    # urllib fallback
    import urllib.request
    import urllib.error
    data = None
    if body is not None:
        data = json.dumps(body).encode()
    if params:
        import urllib.parse
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            try:
                return resp.status, json.loads(raw), raw
            except Exception:
                return resp.status, None, raw
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw), raw
        except Exception:
            return e.code, None, raw


# --------------------------------------------------------------- tunnel ---
def port_open(host, port):
    try:
        with socket.create_connection((host, port), timeout=2):
            return True
    except OSError:
        return False


def ensure_tunnel(base_url, cfg):
    """Lucky blocks non-LAN IPs by default; when configured, reach the web UI
    through an SSH local forward. Skipped unless ssh_host is set in config."""
    if not (cfg.get("ssh_host") and cfg.get("ssh_key")):
        return
    host, port = "127.0.0.1", 16601
    try:
        from urllib.parse import urlparse
        p = urlparse(base_url)
        if p.hostname in ("127.0.0.1", "localhost"):
            host, port = p.hostname, p.port or 16601
    except Exception:
        pass
    if port_open(host, port):
        return
    cmd = [
        "ssh", "-f", "-N",
        "-L", f"{port}:127.0.0.1:16601",
        "-p", str(cfg.get("ssh_port") or 22),
        "-i", cfg.get("ssh_key"),
        "-o", "ExitOnForwardFailure=yes",
        "-o", "ConnectTimeout=8",
        f"root@{cfg.get('ssh_host')}",
    ]
    subprocess.run(cmd, check=False, capture_output=True)
    for _ in range(15):
        if port_open(host, port):
            return
        time.sleep(1)
    die(f"SSH tunnel to {host}:{port} failed to come up (cmd: {' '.join(cmd)})")


# ----------------------------------------------------------------- auth ---
def _rsa_chunks(pub, msg: str, zi: int = 120) -> str:
    """Replicate JS: chunk by characters at <=Zi utf-8 bytes, PKCS#1v15 each,
    base64, join with '.' (the JS `_c` constant)."""
    def enc(data: bytes) -> str:
        return base64.b64encode(pub.encrypt(data, padding.PKCS1v15())).decode()

    raw = msg.encode("utf-8")
    if len(raw) <= zi:
        return enc(raw)
    chunks, cur, curlen = [], "", 0
    for ch in msg:
        blen = len(ch.encode("utf-8"))
        if cur and curlen + blen > zi:
            chunks.append(cur)
            cur, curlen = "", 0
        cur += ch
        curlen += blen
    if cur:
        chunks.append(cur)
    return ".".join(enc(c.encode("utf-8")) for c in chunks)


def login(base, user, password, twofa=""):
    if padding is None:
        die("cryptography package required for login (pip install cryptography)")
    session_hdr = secrets.token_hex(32)
    status, ch, _ = http("GET", "/api/login/challenge", base,
                         headers_hint={"Lucky-Login-Session": session_hdr})
    if status != 200 or not ch or ch.get("ret") != 0:
        die(f"login challenge failed: {ch}")
    pub = load_pem_public_key(ch["publicKey"].encode())
    msg = json.dumps({
        "account": user, "password": password, "twoFA": twofa,
        "challengeId": ch["challengeId"], "nonce": ch["nonce"],
    }, separators=(",", ":"))
    cipher = _rsa_chunks(pub, msg)
    hdr = {"Lucky-Login-Session": session_hdr, "Content-Type": "application/json"}
    status, resp, _ = http("POST", "/api/login", base, headers_hint=hdr,
                          body_hint={"challengeId": ch["challengeId"], "cipherText": cipher})
    if status != 200 or not resp or resp.get("ret") != 0:
        die(f"login failed: {resp}")
    return resp.get("token") or ""


def resolve_auth(base, cfg, args):
    """Auth precedence: --token JWT > openToken (static, preferred) > JWT login."""
    if args.token:
        return args.token
    ot = os.environ.get("LUCKY_OPEN_TOKEN") or cfg.get("open_token")
    if ot:
        return {"openToken": ot}
    return get_token(base, cfg)


def get_token(base, cfg, force=False):
    env_token = os.environ.get("LUCKY_TOKEN")
    if env_token:
        return env_token
    cached = load_json(TOKEN_PATH) or {}
    if not force and cached.get("token") and cached.get("base") == base:
        return cached["token"]
    user = os.environ.get("LUCKY_USER") or cfg.get("user")
    password = os.environ.get("LUCKY_PASS") or cfg.get("password")
    if not user or not password:
        die("no cached token and no credentials; run 'login' or set "
            "LUCKY_USER/LUCKY_PASS / config.json")
    token = login(base, user, password)
    if not token:
        die("login returned no token")
    save_json(TOKEN_PATH, {"token": token, "base": base}, private=True)
    return token


def call(method, path, base, cfg, token, params=None, body=None, timeout=20,
         force_login=True):
    status, data, _ = http(method, path, base, token=token, params=params,
                           body=body, timeout=timeout)
    auth_broken = (status == 401) or (isinstance(data, dict) and data.get("ret") == -1)
    if auth_broken and force_login:
        # openToken rejected (disabled/rotated) → fall back to JWT login once
        token = get_token(base, cfg, force=True)
        return call(method, path, base, cfg, token, params, body, timeout,
                    force_login=False)
    return status, data


# ------------------------------------------------------------- helpers ---
def print_out(data, as_json):
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(data, ensure_ascii=False))


def need_yes(args, label):
    if args.yes:
        return
    if not sys.stdin.isatty():
        die(f"write op '{label}' requires -y/--yes (non-interactive session)")
    ans = input(f"Really {label}? [y/N] ").strip().lower()
    if ans not in ("y", "yes"):
        die("aborted by user")


def require_ok(status, data, label):
    if status != 200 or not data or data.get("ret") not in (0, None):
        die(f"{label}: HTTP {status} {json.dumps(data, ensure_ascii=False)[:300]}")


def rows_of(data):
    """Extract a list of item dicts from a Lucky module response."""
    if not isinstance(data, dict):
        return []
    for k in ("ruleList", "list", "data"):
        if isinstance(data.get(k), list):
            return data[k]
    return []


def item_key(item):
    for k in ("RuleKey", "TaskKey", "Key", "key", "ID", "id"):
        if k in item:
            return item[k]
    return None


def item_name(item):
    for k in ("RuleName", "TaskName", "Name", "Remark", "name"):
        if k in item:
            return item[k]
    return None


def print_table(items, cols, as_json=False):
    if as_json:
        print(json.dumps(items, ensure_ascii=False, indent=2))
        return
    if not items:
        print("(empty)")
        return
    rows = []
    for it in items:
        row = []
        for c in cols:
            v = it.get(c, "")
            if isinstance(v, (dict, list)):
                v = json.dumps(v, ensure_ascii=False)[:40]
            row.append("" if v is None else str(v)[:60])
        rows.append(row)
    widths = [max(len(r[i]) for r in rows) for i in range(len(cols))]
    header = "  ".join(c.ljust(w) for c, w in zip(cols, widths))
    print(header)
    print("  ".join("-" * w for w in widths))
    for r in rows:
        print("  ".join(c.ljust(w) for c, w in zip(r, widths)))


# ------------------------------------------------------------ commands ---
def cmd_info(base, cfg, args):
    ot = os.environ.get("LUCKY_OPEN_TOKEN") or cfg.get("open_token")
    if ot:
        status, data, _ = http("GET", "/api/info", base, token={"openToken": ot})
        return print_out(data, args.json)
    token = os.environ.get("LUCKY_TOKEN") or (load_json(TOKEN_PATH) or {}).get("token")
    if not args.token and not token:
        # try without auth (older builds allowed it); newer require a token
        status, data, _ = http("GET", "/api/info", base)
        if status == 200 and data and data.get("ret") not in (-1,):
            return print_out(data, args.json)
    token = args.token or get_token(base, cfg)
    status, data, _ = http("GET", "/api/info", base, token=token)
    print_out(data or f"HTTP {status}", args.json)


def cmd_login(base, cfg, args):
    user = args.user or os.environ.get("LUCKY_USER")
    password = args.password or os.environ.get("LUCKY_PASS")
    if not user:
        user = input("user: ").strip()
    if not password:
        password = getpass.getpass("password: ")
    if not user or not password:
        die("user/password required")
    token = login(base, user, password)
    save_json(TOKEN_PATH, {"token": token, "base": base}, private=True)
    cfg["user"], cfg["password"] = user, password
    save_config(cfg)
    print(f"login ok, token cached at {TOKEN_PATH}")


def cmd_modules(base, cfg, args):
    token = resolve_auth(base, cfg, args)
    status, data = call("GET", "/api/modules/list", base, cfg, token)
    if status != 200 or not data or data.get("ret") != 0:
        die(f"modules: HTTP {status} {data}")
    mods = data.get("Modules") or []
    if args.json:
        print_out(data, True)
    else:
        print(" ".join(mods))


HIDDEN_SUB_FIELDS = ("LocationInsecureSkipVerify", "UseTargetHost")
ALNUM = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


def sub_table_rows(rule):
    """Flatten a rule's ProxyList into one row per sub-rule (domain->backend)."""
    out = []
    for s in (rule.get("ProxyList") or []):
        hidden = ",".join(k for k in HIDDEN_SUB_FIELDS if s.get(k))
        out.append({
            "Domain": ",".join(s.get("Domains") or []),
            "Locations": ",".join(s.get("Locations") or []),
            "Enable": s.get("Enable"),
            "BasicAuth": s.get("EnableBasicAuth"),
            "Hidden": hidden,
            "LastErrMsg": (s.get("LastErrMsg") or "")[:60],
            "Key": s.get("Key", ""),
        })
    return out


def find_rule_key(base, cfg, token):
    """Return the RuleKey of the single webservice rule (or None)."""
    status, data = call("GET", "/api/webservice/rules", base, cfg, token)
    require_ok(status, data, "rules")
    items = rows_of(data)
    return items[0].get("RuleKey") if items else None


def cmd_rp(base, cfg, args, token):
    if args.action == "list":
        status, data = call("GET", "/api/webservice/rules", base, cfg, token)
        require_ok(status, data, "rp list")
        items = rows_of(data)
        print_table(items, ["RuleKey", "RuleName", "ListenIP", "ListenPort",
                            "Network", "EnableTLS", "Enable"], args.json)
    elif args.action == "subs":
        status, data = call("GET", "/api/webservice/rules", base, cfg, token)
        require_ok(status, data, "rp subs")
        rows = []
        for rule in rows_of(data):
            if args.key and rule.get("RuleKey") != args.key:
                continue
            for r in sub_table_rows(rule):
                r["Rule"] = rule.get("RuleKey", "")
                rows.append(r)
        print_table(rows, ["Rule", "Domain", "Locations", "Enable", "BasicAuth",
                           "Hidden", "LastErrMsg"], args.json)
    elif args.action == "sub-add":
        need_yes(args, f"rp sub-add {args.domain}")
        if not args.domain or not args.locations:
            die("rp sub-add needs --domain and at least one --location")
        rkey = args.key or find_rule_key(base, cfg, token)
        if not rkey:
            die("no webservice rule found")
        status, data = call("GET", "/api/webservice/rules", base, cfg, token)
        require_ok(status, data, "rules")
        rule = next((r for r in rows_of(data) if r.get("RuleKey") == rkey), None)
        if rule is None:
            die(f"rule {rkey} not found")
        subs = rule.get("ProxyList") or []
        if any(args.domain in (s.get("Domains") or []) for s in subs):
            die(f"domain {args.domain} already exists")
        if not subs:
            die("rule has no existing sub-rule to use as a template")
        tmpl = json.loads(json.dumps(subs[-1]))
        tmpl["Key"] = "".join(secrets.choice(ALNUM) for _ in range(16))
        tmpl["Domains"] = [args.domain]
        tmpl["Locations"] = list(args.locations)
        tmpl["Remark"] = args.remark or args.domain.split(".")[0]
        tmpl["Enable"] = True
        tmpl["EnableBasicAuth"] = False
        tmpl["BasicAuthUserList"] = ""
        if args.skip_verify:
            tmpl["LocationInsecureSkipVerify"] = True
        if args.use_target_host:
            tmpl["UseTargetHost"] = True
        subs.append(tmpl)
        rule["ProxyList"] = subs
        status, data = call("PUT", f"/api/webservice/rule/{rkey}", base, cfg, token,
                            body=rule, timeout=30)
        require_ok(status, data, "rp sub-add")
        print(f"added {args.domain} -> {','.join(args.locations)} (sub key {tmpl['Key']})")
    elif args.action == "sub-set":
        need_yes(args, f"rp sub-set {args.domain}")
        if not args.domain:
            die("rp sub-set needs --domain")
        rkey = args.key or find_rule_key(base, cfg, token)
        status, data = call("GET", "/api/webservice/rules", base, cfg, token)
        require_ok(status, data, "rules")
        rule = next((r for r in rows_of(data) if r.get("RuleKey") == rkey), None)
        if rule is None:
            die(f"rule {rkey} not found")
        subs = rule.get("ProxyList") or []
        target = next((s for s in subs if args.domain in (s.get("Domains") or [])), None)
        if target is None:
            die(f"domain {args.domain} not found")
        changed = []
        # The two hidden per-sub-rule TLS/Host switches are absent from GET
        # responses, so they must be written on PUT.  --skip-verify /
        # --no-skip-verify set and clear LocationInsecureSkipVerify (a
        # self-signed HTTPS backend without IP SAN fails x509 validation
        # until this is on); --use-target-host / --no-use-target-host do the
        # same for UseTargetHost.
        for flag, field in (("skip_verify", "LocationInsecureSkipVerify"),
                            ("use_target_host", "UseTargetHost")):
            val = getattr(args, flag, None)
            if val is True:
                target[field] = True
                changed.append(f"{field}=true")
            elif val is False:
                target.pop(field, None)
                changed.append(f"{field}=off")
        if args.locations:
            target["Locations"] = list(args.locations)
            changed.append("Locations=" + ",".join(args.locations))
        if args.enable is not None:
            target["Enable"] = bool(args.enable)
            changed.append(f"Enable={bool(args.enable)}")
        if not changed:
            die("rp sub-set needs at least one of --skip-verify/--no-skip-verify/"
                "--use-target-host/--no-use-target-host/--location/--enable/--disable")
        status, data = call("PUT", f"/api/webservice/rule/{rkey}", base, cfg, token,
                            body=rule, timeout=30)
        require_ok(status, data, "rp sub-set")
        print(f"updated {args.domain}: {' '.join(changed)}")
        print("note: Lucky only loads a changed rule on restart — run `docker restart lucky`")
    elif args.action == "sub-rm":
        need_yes(args, f"rp sub-rm {args.domain}")
        if not args.domain:
            die("rp sub-rm needs --domain")
        rkey = args.key or find_rule_key(base, cfg, token)
        status, data = call("GET", "/api/webservice/rules", base, cfg, token)
        require_ok(status, data, "rules")
        rule = next((r for r in rows_of(data) if r.get("RuleKey") == rkey), None)
        if rule is None:
            die(f"rule {rkey} not found")
        subs = rule.get("ProxyList") or []
        kept = [s for s in subs if args.domain not in (s.get("Domains") or [])]
        if len(kept) == len(subs):
            die(f"domain {args.domain} not found")
        rule["ProxyList"] = kept
        status, data = call("PUT", f"/api/webservice/rule/{rkey}", base, cfg, token,
                            body=rule, timeout=30)
        require_ok(status, data, "rp sub-rm")
        print(f"removed {args.domain}")
    elif args.action in ("enable", "disable"):
        need_yes(args, f"rp {args.action} {args.key}")
        group = args.group
        if not group:
            status, data = call("GET", "/api/webservice/rules", base, cfg, token)
            for it in rows_of(data):
                if item_key(it) == args.key:
                    group = it.get("GroupKey") or it.get("Group") or ""
                    break
        flag = "true" if args.action == "enable" else "false"
        status, data = call("GET", f"/api/webservice/rule/{args.key}/{group or ''}/{flag}",
                            base, cfg, token, timeout=30)
        require_ok(status, data, f"rp {args.action}")
        print(json.dumps(data, ensure_ascii=False))
    elif args.action == "delete":
        need_yes(args, f"rp delete {args.key}")
        status, data = call("DELETE", f"/api/webservice/rule/{args.key}", base, cfg, token)
        require_ok(status, data, "rp delete")
        print(json.dumps(data, ensure_ascii=False))
    elif args.action == "logs":
        status, data = call("GET", "/api/webservice/lastlogs", base, cfg, token)
        print_out(data, args.json)


def cmd_pf(base, cfg, args, token):
    if args.action == "list":
        status, data = call("GET", "/api/portforwards", base, cfg, token)
        require_ok(status, data, "pf list")
        items = rows_of(data)
        print_table(items, ["Key", "Name", "ListenPort", "TargetAddr",
                            "TargetPort", "Enable"], args.json)
    elif args.action in ("enable", "disable"):
        need_yes(args, f"pf {args.action} {args.key}")
        status, data = call("GET", "/api/portforward/enable", base, cfg, token,
                            params={"enable": args.action == "enable", "key": args.key})
        require_ok(status, data, f"pf {args.action}")
        print(json.dumps(data, ensure_ascii=False))
    elif args.action == "delete":
        need_yes(args, f"pf delete {args.key}")
        status, data = call("DELETE", "/api/portforward", base, cfg, token,
                            params={"key": args.key})
        require_ok(status, data, "pf delete")
        print(json.dumps(data, ensure_ascii=False))
    elif args.action == "logs":
        status, data = call("GET", f"/api/portforward/{args.key}/logs", base, cfg, token)
        print_out(data, args.json)


def cmd_ddns(base, cfg, args, token):
    if args.action == "list":
        status, data = call("GET", "/api/ddnstasklist", base, cfg, token)
        require_ok(status, data, "ddns list")
        items = rows_of(data)
        print_table(items, ["TaskKey", "TaskName", "TaskType", "Enable",
                            "Ipv4Addr", "Ipv6Addr"], args.json)
    elif args.action in ("enable", "disable"):
        need_yes(args, f"ddns {args.action} {args.key}")
        status, data = call("GET", "/api/ddns/enable", base, cfg, token,
                            params={"enable": args.action == "enable", "key": args.key})
        require_ok(status, data, f"ddns {args.action}")
        print(json.dumps(data, ensure_ascii=False))
    elif args.action == "delete":
        need_yes(args, f"ddns delete {args.key}")
        status, data = call("DELETE", "/api/ddns", base, cfg, token,
                            params={"key": args.key})
        require_ok(status, data, "ddns delete")
        print(json.dumps(data, ensure_ascii=False))
    elif args.action == "sync":
        need_yes(args, f"ddns manual sync {args.key or 'ALL'}")
        params = {"key": args.key} if args.key else {}
        status, data = call("GET", "/api/ddns/manualSync", base, cfg, token,
                            params=params, timeout=120)
        require_ok(status, data, "ddns sync")
        print(json.dumps(data, ensure_ascii=False))


def cmd_ssl(base, cfg, args, token):
    if args.action == "list":
        status, data = call("GET", "/api/ssl", base, cfg, token)
        require_ok(status, data, "ssl list")
        items = rows_of(data)
        if args.json:
            print_out(items, True)
        else:
            for it in items:
                ci = it.get("CertsInfo") or {}
                print(f"{item_key(it)}  {item_name(it)}  enable={it.get('Enable')}  "
                      f"domains={','.join(ci.get('SANs') or [])}  notAfter={ci.get('NotAfterTime')}")
    elif args.action == "sync":
        need_yes(args, f"ssl manualsync {args.key or 'ALL'}")
        params = {"key": args.key} if args.key else {}
        status, data = call("GET", "/api/ssl/manualsync", base, cfg, token,
                            params=params, timeout=180)
        require_ok(status, data, "ssl sync")
        print(json.dumps(data, ensure_ascii=False))
    elif args.action == "enable" or args.action == "disable":
        need_yes(args, f"ssl {args.action} {args.key}")
        status, data = call("PUT", f"/api/ssl/{args.key}", base, cfg, token,
                            params={"enable": args.action == "enable"})
        require_ok(status, data, f"ssl {args.action}")
        print(json.dumps(data, ensure_ascii=False))


def cmd_wol(base, cfg, args, token):
    if args.action == "list":
        status, data = call("GET", "/api/wol/devices", base, cfg, token)
        require_ok(status, data, "wol list")
        items = rows_of(data)
        print_table(items, ["Key", "Name", "Mac", "Enable"], args.json)
    elif args.action == "wake":
        need_yes(args, f"wol wake {args.key}")
        status, data = call("GET", "/api/wol/device/wakeup", base, cfg, token,
                            params={"key": args.key}, timeout=130)
        require_ok(status, data, "wol wake")
        print(json.dumps(data, ensure_ascii=False))
    elif args.action == "shutdown":
        need_yes(args, f"wol shutdown {args.key}")
        status, data = call("POST", "/api/wol/device/shutdown", base, cfg, token,
                            params={"key": args.key}, timeout=130)
        require_ok(status, data, "wol shutdown")
        print(json.dumps(data, ensure_ascii=False))


def cmd_cron(base, cfg, args, token):
    if args.action == "list":
        status, data = call("GET", "/api/cron/list", base, cfg, token)
        require_ok(status, data, "cron list")
        items = rows_of(data)
        print_table(items, ["Key", "Name", "Enable"], args.json)
    elif args.action == "trigger":
        need_yes(args, f"cron trigger {args.key}")
        status, data = call("POST", "/api/cron/jobs/trigger", base, cfg, token,
                            params={"key": args.key})
        require_ok(status, data, "cron trigger")
        print(json.dumps(data, ensure_ascii=False))
    elif args.action in ("enable", "disable"):
        need_yes(args, f"cron {args.action} {args.key}")
        status, data = call("GET", "/api/cron/enable", base, cfg, token,
                            params={"enable": args.action == "enable", "key": args.key})
        require_ok(status, data, f"cron {args.action}")
        print(json.dumps(data, ensure_ascii=False))


def cmd_stun(base, cfg, args, token):
    if args.action == "list":
        status, data = call("GET", "/api/stunrulelist", base, cfg, token)
        require_ok(status, data, "stun list")
        items = rows_of(data)
        print_table(items, ["Key", "Name", "Enable"], args.json)
    elif args.action in ("enable", "disable"):
        need_yes(args, f"stun {args.action} {args.key}")
        status, data = call("GET", "/api/stunrule/enable", base, cfg, token,
                            params={"enable": args.action == "enable", "key": args.key})
        require_ok(status, data, f"stun {args.action}")
        print(json.dumps(data, ensure_ascii=False))


def cmd_logs(base, cfg, args, token):
    lastlogs = {
        "rp": "/api/webservice/lastlogs",
        "pf": None,  # per-rule logs need a key
        "ddns": "/api/ddns/lastlogs",
        "ssl": "/api/ssl/lastlogs",
        "wol": "/api/wol/lastlogs",
        "cron": "/api/cron/lastlogs",
    }
    m = args.module
    if m not in lastlogs:
        die(f"unknown module '{m}'; one of {sorted(lastlogs)}")
    path = lastlogs[m]
    if path is None:
        die("pf logs need a rule key: use 'raw GET /api/portforward/<key>/logs'")
    status, data = call("GET", path, base, cfg, token)
    require_ok(status, data, f"{m} logs")
    print_out(data, args.json)


def cmd_raw(base, cfg, args, token):
    method = args.method.upper()
    path = args.path if args.path.startswith("/") else "/" + args.path
    body = None
    if args.raw_body:
        try:
            body = json.loads(args.raw_body)
        except json.JSONDecodeError as e:
            die(f"body is not valid JSON: {e}")
    if method != "GET":
        need_yes(args, f"raw {method} {path}")
    status, data = call(method, path, base, cfg, token, body=body, timeout=args.timeout)
    print_out(data if data is not None else f"HTTP {status}", args.json)


def cmd_config(args):
    cfg = get_config()
    if args.cfg_action == "show":
        redacted = dict(cfg)
        if redacted.get("password"):
            redacted["password"] = "***"
        print(json.dumps(redacted, indent=2))
    elif args.cfg_action == "set":
        if args.cfg_key not in DEFAULT_CONFIG:
            die(f"unknown config key '{args.cfg_key}' "
                f"(one of {sorted(DEFAULT_CONFIG)})")
        cfg[args.cfg_key] = args.cfg_value
        save_config(cfg)
        print(f"set {args.cfg_key} = {args.cfg_value if args.cfg_key != 'password' else '***'}")


def build_parser():
    p = argparse.ArgumentParser(prog="lucky_cli", description=__doc__.splitlines()[0])
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-j", "--json", action="store_true", help="raw JSON output")
    common.add_argument("-y", "--yes", action="store_true", help="skip write confirmation")
    p.add_argument("--base-url", default=None)
    p.add_argument("--token", default=None)
    p.add_argument("--no-tunnel", action="store_true")
    p.add_argument("-j", "--json", action="store_true", help="raw JSON output")
    p.add_argument("-y", "--yes", action="store_true", help="skip write confirmation")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("info", parents=[common])
    sp = sub.add_parser("login", parents=[common])
    sp.add_argument("--user")
    sp.add_argument("--password")
    sub.add_parser("modules", parents=[common])

    for name in ("rp", "pf", "ddns", "ssl", "wol", "cron", "stun"):
        s = sub.add_parser(name, parents=[common])
        s.add_argument("action", choices=["list", "enable", "disable", "delete",
                                          "sync", "wake", "shutdown", "trigger",
                                          "logs"] + (["subs", "sub-add", "sub-set", "sub-rm"] if name == "rp" else []))
        s.add_argument("key", nargs="?")
        s.add_argument("--group")
        if name == "rp":
            s.add_argument("--domain", help="sub-rule domain (e.g. music.bitflip.top)")
            s.add_argument("--location", action="append", dest="locations",
                           help="backend URL; repeatable")
            s.add_argument("--remark")
            s.add_argument("--skip-verify", action="store_true", default=None,
                           help="set LocationInsecureSkipVerify")
            s.add_argument("--no-skip-verify", action="store_false", dest="skip_verify",
                           help="clear LocationInsecureSkipVerify")
            s.add_argument("--use-target-host", action="store_true", default=None,
                           help="set UseTargetHost")
            s.add_argument("--no-use-target-host", action="store_false", dest="use_target_host",
                           help="clear UseTargetHost")
            s.add_argument("--enable", action="store_true", default=None,
                           help="sub-set: enable the sub-rule")
            s.add_argument("--disable", action="store_false", dest="enable",
                           help="sub-set: disable the sub-rule")
        s.set_defaults(_module=name)

    sp = sub.add_parser("logs", parents=[common])
    sp.add_argument("module", choices=["rp", "pf", "ddns", "ssl", "wol", "cron"])

    sp = sub.add_parser("raw", parents=[common])
    sp.add_argument("method")
    sp.add_argument("path")
    sp.add_argument("raw_body", nargs="?")
    sp.add_argument("--timeout", type=int, default=20)

    sp = sub.add_parser("config", parents=[common])
    sp.add_argument("cfg_action", choices=["show", "set"])
    sp.add_argument("cfg_key", nargs="?")
    sp.add_argument("cfg_value", nargs="?")
    return p


def main():
    args = build_parser().parse_args()
    cfg = get_config()
    base = args.base_url or cfg.get("base_url") or DEFAULT_BASE
    if not args.no_tunnel:
        ensure_tunnel(base, cfg)

    if args.command == "info":
        return cmd_info(base, cfg, args)
    if args.command == "login":
        return cmd_login(base, cfg, args)
    if args.command == "config":
        return cmd_config(args)

    token = resolve_auth(base, cfg, args)
    if args.command == "modules":
        return cmd_modules(base, cfg, args)
    if args.command == "raw":
        return cmd_raw(base, cfg, args, token)
    if args.command == "logs":
        return cmd_logs(base, cfg, args, token)
    handlers = {
        "rp": cmd_rp, "pf": cmd_pf, "ddns": cmd_ddns, "ssl": cmd_ssl,
        "wol": cmd_wol, "cron": cmd_cron, "stun": cmd_stun,
    }
    mod = getattr(args, "_module", None)
    if mod in handlers:
        return handlers[mod](base, cfg, args, token)
    die(f"unknown command {args.command}")


if __name__ == "__main__":
    main()
