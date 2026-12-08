---
name: lucky-cli
description: "Use when managing Lucky (gdy666) via its admin API."
version: 1.1.0
author: lrvy
license: GPL-3.0
metadata:
  hermes:
    tags: [unraid, lucky, reverse-proxy, ddns, api, cli]
    related_skills: [unraid-server-ops]
---

# Lucky CLI (gdy666/lucky admin API)

Lucky 没有官方管理 CLI —— 本 skill 提供自研 CLI `scripts/lucky_cli.py`,
直接调用 Lucky 3.x 管理后台的 REST API(与 Web UI 前端完全同源的端点,
逆向自 3.8.1 前端打包产物)。

上游仓库: https://github.com/lrvy/lucky-cli (本 skill 为仓库的打包副本;
代码改动以仓库为准,然后同步回本目录)。

## 安装

把整个 `lucky-cli/` 目录复制到 Hermes profile 的 `skills/` 目录(如
`~/.hermes/skills/lucky-cli/`),或按 Hermes 文档用 skill_manage 注册。

## When to Use
- 查看/开关/删除 Lucky 的反代规则、端口转发、DDNS 任务、WOL 设备、
  Cron 任务、STUN 规则、SSL 证书(不打开 Web UI 的情况下)。
- 查询模块日志、手动触发 DDNS 同步/SSL 续期。
- 任意其他 API 调用:`raw` 子命令(端点见 references/api-endpoints.md)。

## 访问路径与鉴权(必读)
- Lucky 后台端口 16601;默认**拒绝外网/非局域网访问**(AllowInternetaccess=false)。
- 若 Hermes 无法直连 16601:在配置里设 `ssh_host`/`ssh_port`/`ssh_key`,
  CLI 会自动建本地隧道 `127.0.0.1:16601`(端口已通时跳过;`--no-tunnel` 禁用)。
- 配置目录解析顺序:`$LUCKY_CONFIG_DIR` > `/opt/data/.lucky-cli`(若存在)>
  `~/.config/lucky-cli`。凭据文件 `config.json`/`token.json` 均为 0600。
- 认证(优先 **OpenToken** 静态 token,Lucky 官方为第三方 API 设计):
  Lucky 设置→高级→OpenToken 开启后,把 32 位 token 写入
  `config.json` 的 `open_token` 字段或环境变量 `LUCKY_OPEN_TOKEN`;
  请求自动带 `openToken` 头。**不存密码**。
- 回退链:openToken 被拒(ret=-1)→ 自动改用账号密码(账号 **root**)登录 JWT。
  若 Lucky 侧旋转/禁用了 OpenToken:重跑 `lucky_cli login --user root`
  (交互输入密码,写入 config.json)或直接用 `--token <JWT>` 参数。

## 快速上手
```bash
python3 scripts/lucky_cli.py info                    # 版本/模块(自动带鉴权)
python3 scripts/lucky_cli.py modules                 # 模块列表
python3 scripts/lucky_cli.py rp list                 # 反代规则
python3 scripts/lucky_cli.py ddns list               # DDNS 任务
python3 scripts/lucky_cli.py ssl list                # 证书
python3 scripts/lucky_cli.py raw GET /api/webservice/rules   # 任意只读调用
```

## 常用命令
| 命令 | 说明 |
|---|---|
| `rp list / rp enable\|disable KEY [GROUP] / rp delete KEY / rp logs` | 反代(webservice)规则 |
| `pf list / pf enable\|disable KEY / pf delete KEY` | 端口转发 |
| `ddns list / ddns enable\|disable KEY / ddns sync KEY` | DDNS(手动同步=manualSync,超时 120s) |
| `ssl list / ssl sync [KEY]` | ACME 证书(手动续期超时 180s) |
| `wol list / wol wake KEY / wol shutdown KEY` | 网络唤醒(超时 130s) |
| `cron list / cron trigger KEY / cron enable\|disable KEY` | 计划任务 |
| `stun list / stun enable\|disable KEY` | STUN 规则 |
| `logs MODULE` | rp/pf/ddns/ssl/wol/cron 的 lastlogs |
| `raw METHOD PATH [JSON]` | 万能逃生舱,配合 -j |
| `config show / config set KEY VALUE` | 本地配置管理 |
| `login` | 凭据登录换取缓存 JWT(仅回退模式需要) |

全局参数:`-j/--json` 原始 JSON 输出、`--base-url`、`--token`、
`--no-tunnel`、`-y/--yes` 跳过写操作确认。

## 查询反代映射 / 状态
- `rp list -j` 输出 ruleList 数组:主规则含 ListenIP/ListenPort/Network/EnableTLS;
  子规则在每项的 `ProxyList` 数组里,每条含 `Domains`(SNI 域名)+
  `Locations`(后端)+ `Enable` —— 域名→服务映射表由此两字段拼出。
- `raw GET /api/status/module-overview` 给各模块健康度(ddns/webservice/ssl/docker)。
- 后端端口→容器归属用 unraid-agent `list_containers` 的 port_mappings 对照
  (host 网络容器无映射,需 SSH `ss -tlnp` 查监听进程)。
- `info` 在 3.8.1 需鉴权(无 token 返 ret:-1);CLI 已自动带 openToken。

## 安全红线
- 所有写操作(enable/disable/delete/sync/raw 的非 GET)默认要求 `-y`;
  未加 -y 且非 TTY 时直接拒绝。
- 删除/停用规则前必须向用户确认。
- 反代规则完整对象结构复杂 —— 新增/修改先 `rp list -j` 取现有 JSON 作模板,
  改字段后 `raw POST /api/webservice/rules <json>` 提交;不要凭空编造字段。

## 维护
- Lucky 前端升级会改 JS 包名/端点,CLI 报 404 时重新抓
  `http://<host>:16601/` 的 JS 分包,`grep -o '/api/[a-z_/]*'` 比对
  references/api-endpoints.md。
- Lucky 自身部署与应急手段(加密配置 .lkcf、-rResetUser 重置口令、SSH 隧道)
  见 unraid-server-ops skill 的 `references/lucky.md`(若有该 skill)。
