# lucky-cli

[English](README.md) | **中文**

[Lucky (gdy666)](https://github.com/gdy666/lucky) 管理面板的第三方命令行工具(支持 v3.x)。

Lucky **没有官方 CLI** —— 它的管理界面是运行在 `16601` 端口上的 Vue3 Web 应用,背后是一套 REST API。本项目从 Lucky 前端打包产物(v3.8.1)逆向出这套 API,封装了 Web UI 实际调用的端点:反向代理规则、端口转发、DDNS、SSL/ACME、WOL、Cron、STUN 规则等。

> **免责声明**:本项目与 Lucky 官方无关,未获其认可。API 属于未公开的内部接口,Lucky 版本升级后可能变化。请谨慎使用写操作。

## 特性

- 对以下模块的**读写管理**:反向代理(`rp`)、端口转发(`pf`)、DDNS、SSL/ACME、WOL、Cron、STUN 规则
- **三种鉴权方式**:静态 OpenToken(推荐)、缓存 JWT、交互式 `login`(RSA 加密凭据交换,与 Web UI 同款流程)
- **写操作安全闸**:破坏性操作必须带 `-y/--yes`;非交互会话无此参数直接拒绝
- **SSH 隧道助手**:Lucky 默认拒绝非局域网 IP,CLI 可自动建立 SSH 本地转发访问
- **`raw` 命令**:直接调用任意 `/api/...` 端点,支持 JSON body
- 单文件、依赖极简:仅需 `requests` 和 `cryptography`

## 安装

```bash
# 依赖
pip install requests cryptography

# CLI 本体(单文件)
curl -O https://raw.githubusercontent.com/<owner>/lucky-cli/main/lucky_cli.py
chmod +x lucky_cli.py
./lucky_cli.py info
```

或直接 clone 仓库运行 `./lucky_cli.py`。

## 快速上手

```bash
# 1. 指向你的 Lucky 实例(默认 http://127.0.0.1:16601)
./lucky_cli.py config set base_url http://192.168.1.10:16601

# 2a. 推荐鉴权:OpenToken(Lucky 设置 → 高级 → OpenToken)
./lucky_cli.py config set open_token <你的32位open-token>
#    (或:export LUCKY_OPEN_TOKEN=...)

# 2b. 或用账号密码登录(换取缓存 JWT)
./lucky_cli.py login --user root
#     交互式输入密码;token 缓存于配置目录

# 3. 使用
./lucky_cli.py info
./lucky_cli.py rp list
./lucky_cli.py ddns list
```

### 通过 SSH 访问 Lucky(非局域网主机)

Lucky 的 Web UI 默认拒绝非局域网 IP。若 CLI 运行在其他主机上,一次性配置 SSH 隧道:

```bash
./lucky_cli.py config set ssh_host 192.168.1.10
./lucky_cli.py config set ssh_port 30022        # 可选,默认 22
./lucky_cli.py config set ssh_key ~/.ssh/id_ed25519
```

需要时 CLI 会自动启动 `ssh -f -N -L 16601:127.0.0.1:16601`(用 `--no-tunnel` 禁用)。

## 命令

| 命令 | 动作 | 说明 |
|---|---|---|
| `info` | — | 版本/OS/模块状态 |
| `modules` | — | 已启用模块列表 |
| `rp` | `list` `enable` `disable` `delete` `logs` | 反向代理规则 |
| `pf` | `list` `enable` `disable` `delete` `logs` | 端口转发 |
| `ddns` | `list` `enable` `disable` `delete` `sync` | DDNS 任务(含手动同步) |
| `ssl` | `list` `enable` `disable` `sync` | SSL/ACME 证书(含手动续期) |
| `wol` | `list` `wake` `shutdown` | 网络唤醒设备 |
| `cron` | `list` `enable` `disable` `trigger` | 计划任务 |
| `stun` | `list` `enable` `disable` | STUN 规则 |
| `logs` | `rp` `ddns` `ssl` `wol` `cron` | 模块日志 |
| `raw` | `GET/POST/PUT/DELETE <path> [body]` | 任意 API 端点,JSON body |
| `config` | `show` `set <key> <value>` | 管理本地配置 |
| `login` | — | 凭据 → 缓存 JWT |

全局参数:`-j/--json`(原始 JSON 输出)、`--base-url`、`--token`、`--no-tunnel`、`-y/--yes`(跳过写操作确认)。

示例:

```bash
./lucky_cli.py rp list                          # 反向代理规则列表
./lucky_cli.py rp list -j                       # 原始 JSON
./lucky_cli.py rp subs                          # 子规则：域名 -> 后端、隐藏字段、LastErrMsg
./lucky_cli.py rp sub-add --domain x.example.top --location http://127.0.0.1:8080 -y
./lucky_cli.py rp sub-rm --domain x.example.top -y
./lucky_cli.py rp disable <RuleKey> -y          # 停用一条规则
./lucky_cli.py ddns sync <TaskKey> -y           # 强制 DDNS 更新
./lucky_cli.py ssl list                         # 证书及到期时间
./lucky_cli.py raw GET /api/status/module-overview
```

## 配置

CLI 的状态保存在单一目录,按以下顺序解析:

- `$LUCKY_CONFIG_DIR`(若设置)
- `/opt/data/.lucky-cli`(若存在,旧部署兼容)
- `~/.config/lucky-cli`(XDG)

文件:`config.json`(base URL、SSH 隧道、鉴权,以 `0600` 权限写入)、`token.json`(缓存 JWT,`0600`)。环境变量覆盖:`LUCKY_OPEN_TOKEN`、`LUCKY_TOKEN`、`LUCKY_USER`、`LUCKY_PASS`、`LUCKY_CONFIG_DIR`。

## 安全说明

- **切勿提交 `config.json` / `token.json`** —— 它们包含你的凭据。
- 凭据仅存本地(`0600`)或从环境变量读取;除你的 Lucky 实例外,不会传输到任何地方。
- 鉴权优先级:`--token <JWT>` → `LUCKY_OPEN_TOKEN`/配置中的 OpenToken → 缓存 JWT → 账号密码登录。
- 写操作默认交互确认,非交互会话无 `-y` 直接拒绝。

## API 文档

逆向出的端点图见 [docs/api-endpoints.md](docs/api-endpoints.md)(认证流程、反向代理、端口转发、DDNS、SSL、WOL、Cron、STUN、Docker 模块)。

## Hermes Agent 技能

仓库内 [`skills/lucky-cli/`](skills/lucky-cli/) 附带可直接安装的 [Hermes Agent](https://hermes-agent.nousresearch.com/docs) 技能——把该目录复制到你的 profile 的 `skills/` 目录下,Agent 即可通过本 CLI 获得 Lucky 管理能力。安装说明见该目录的 `SKILL.md`。

## 许可证

MITNC-1.0（MIT + NO CLAUDE），Copyright © 2026 lrvy —— 见 [LICENSE](LICENSE)。
