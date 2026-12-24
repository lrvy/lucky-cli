---
name: lucky-cli
description: "Use when managing Lucky on Unraid via its admin API."
version: 1.1.0
author: Hermes Agent (lrvy)
license: LicenseRef-MITNC-1.0
metadata:
  hermes:
    tags: [unraid, lucky, reverse-proxy, ddns, api, cli]
    related_skills: [unraid-server-ops]
---

# Lucky CLI (gdy666/lucky admin API)

Lucky 没有官方管理 CLI —— 本 skill 提供自研 CLI `scripts/lucky_cli.py`,
直接调用 Lucky 3.x 管理后台的 REST API(与 Web UI 前端完全同源的端点)。

**上游仓库(公开): https://github.com/lrvy/lucky-cli**(单一真相源)。
本 skill 的脚本是仓库版本的部署副本;代码改动应先在仓库提交,再同步到本 skill
(三个副本:仓库根 / skills/lucky-cli/scripts / 本 skill,同步时三处都复制)。
发版:git tag vX.Y.Z + GitHub Release,把 lucky_cli.py 作为 release 资产上传。
本地部署与同步由 agent 自行完成,无需询问用户。

## When to Use
- 查看/开关/删除 Unraid 上 Lucky 的反代规则、端口转发、DDNS 任务、WOL 设备、
  Cron 任务、STUN 规则、SSL 证书(不打开 Web UI 的情况下)。
- 查询模块日志、手动触发 DDNS 同步。
- 任意其他 API 调用:`raw` 子命令(端点为前端 JS 包反编译所得,见 references/api-endpoints.md)。

## 访问路径(必读)
- Lucky 容器:`gdy666/lucky:latest`,host 网络,后台端口 16601。
- **外网访问被禁止**(AllowInternetaccess=false)。hermes 容器目前是 host 网络,可直接连
  127.0.0.1:16601;若改回桥接则无法直连 —— CLI 会自动通过 SSH(<unraid-host>:<ssh-port>,
  key=~/.ssh/id_ed25519)建立本地隧道 127.0.0.1:16601。端口已通时跳过。
- 认证(优先 **OpenToken** 静态 token,Lucky 官方为第三方 API 设计):
  实例已启用(设置→高级→OpenToken 开关),32 位 token 存于
  `/opt/data/.lucky-cli/config.json`(0600)的 `open_token` 字段或环境变量
  `LUCKY_OPEN_TOKEN`;请求自动带 `openToken` 头。**不存密码**。
  回退链:openToken 被拒(ret=-1)→ 自动改用账号密码(账号 root)登录 JWT。
  若 Lucky 侧旋转/禁用了 OpenToken:重跑 `lucky_cli login --user root --password ...`
  (会重新写入密码)或直接用 `--token <JWT>` 参数。

## 快速上手
```bash
python3 /opt/data/skills/devops/lucky-cli/scripts/lucky_cli.py info          # 无需登录
python3 ... login                                                            # 仅回退模式需要(凭据自动缓存)
python3 ... modules                                                          # 模块列表
python3 ... rp list                                                          # 反代规则
python3 ... ddns list                                                        # DDNS 任务
python3 ... ssl list                                                         # 证书
python3 ... raw GET /api/webservice/rules                                    # 任意只读调用
```

## 常用命令
| 命令 | 说明 |
|---|---|
| `rp list / rp enable|disable KEY [GROUP] / rp delete KEY / rp logs` | 反代(webservice)规则（主规则字段） |
| `rp subs [RULEKEY]` | 列出子规则：Domain → Locations、Enable、BasicAuth、隐藏字段、**LastErrMsg** |
| `rp sub-add --domain D --location URL [--skip-verify] [--use-target-host] -y` | 新增子规则（深拷贝现有子规则为模板，新 Key，自动去重） |
| `rp sub-set --domain D [--skip-verify\|--no-skip-verify] [--use-target-host\|--no-use-target-host] [--location URL] [--enable\|--disable] -y` | 改已有子规则的隐藏字段/Locations/Enable（PUT 整条规则，需重启 lucky 生效） |
| `rp sub-rm --domain D -y` | 删除子规则 |
| `pf list / pf enable|disable KEY / pf delete KEY` | 端口转发 |
| `ddns list / ddns enable|disable KEY / ddns sync KEY` | DDNS(手动同步=`manualSync`) |
| `ssl list / ssl sync [KEY]` | ACME 证书 |
| `wol list / wol wake KEY / wol shutdown KEY` | 网络唤醒(wake 超时 130s) |
| `cron list / cron trigger KEY / cron enable|disable KEY` | 计划任务 |
| `stun list / stun enable|disable KEY` | STUN 规则 |
| `logs MODULE` | rp/pf/ddns/ssl/wol/cron 的 lastlogs |
| `raw METHOD PATH [JSON]` | 万能逃生舱,配合 -j |

全局参数:`-j/--json` 原始 JSON 输出、`--base-url`、`--token`、`-y/--yes` 跳过写操作确认。

## 查询反代映射 / 状态(用户问"反代映射/lucky状态"时)
- `rp list -j` 输出的**是 ruleList 数组**(不是完整响应):主规则含 ListenIP/ListenPort/Network/EnableTLS;子规则在每项的 `ProxyList` 数组里,每条含 `Domains`(SNI 域名)+ `Locations`(后端)+ `Enable`——域名→服务映射表由此两字段拼出。
- `raw GET /api/status/module-overview` 给各模块健康度(ddns/webservice/ssl/docker)。
- 后端端口→容器归属用 unraid-agent `list_containers` 的 port_mappings 对照(host 网络容器无映射,需 SSH `ss -tlnp` 查监听进程)。
- `info` 在 3.8.1 需鉴权(无 token 返 `ret:-1 login invalid`);CLI 已自动带 openToken。

## 查询 DDNS 状态(用户问「哪些服务在跑 DDNS / 最近跑了吗」)
- 本机唯一在跑的 DDNS 更新器是 **Lucky 的 DDNS 模块**;确认完整性再查三处:
  `grep -E "USE_DDNS|DDNS_" /boot/config/ident.cfg`(Unraid 自带 DDNS,空=未启用)、
  `ps aux | grep -iE "ddns|inadyn"`、`ls /boot/config/plugins`(有无 ddns-go 类插件)。
  `cloudflared` 是出站隧道,不需要 DDNS,不算。
- `ddns list -j` 返回任务数组,关键字段:TaskName、TaskType(IPv4/IPv6)、DNS.Name(提供商,
  如 cloudflare)、Enable、LastSyncTime/NextSyncTime(轮询间隔≈两者差)、`Records[]` 里
  SubDomain/DomainName、Type(AAAA/A)、UpdateStatus(`SYNC_PROVIDER_IP_SAME` = IP 未变、
  无需写入;只有别的状态才代表实际更新)、LastUpdateStatusTime、DesiredValues;另有
  SyncTimeHistroy 给最近十轮同步时间。回答「最近跑没跑」直接用 NextSyncTime + 历史最新项。

## 排障后全量体检(用户要求「举一反三」)
修好一条反代规则后,顺手把全部兄弟规则体检一遍再回报:
1. `rp list -j` 遍历所有子规则,过滤非空 `LastErrMsg` —— 同类配置错误往往不止一处。
2. 逐域名经 Lucky 实测:`curl -skL --max-time 12 -o /dev/null -w "%{http_code}" --resolve <d>.example.com:54321:[::1] https://<d>.example.com:54321/`
3. 401/403 先直连后端对比同码(`curl -s http://127.0.0.1:<port>/`):同码 = 应用自身行为(正常),不同码 = 反代配置问题。
实例:lab 502 修完后全检,顺带发现 fn 同款自签证书 502(`LocationInsecureSkipVerify`)和 pt 的 Host 头 401(`UseTargetHost`)。

## 安全红线
- 所有写操作(enable/disable/delete/sync/raw 的非 GET)默认要求 `-y`;未加 -y 且非 TTY 时直接拒绝。
- 删除规则、停用规则前必须向用户确认(Unraid 运维红线同样适用)。
- **后端是 Unraid WebGUI(30443)时必须用 `http://127.0.0.1:30443`,不要用 `https://<unraid-host>:30443`**:
  Unraid 自签证书(tower_unraid_bundle.pem)没有 IP SAN,Lucky(Go TLS)会校验失败并在规则里报
  `x509: cannot validate certificate ... doesn't contain any IP SANs`,表现是 502。
  若必须走 https,需在子规则里开启跳过证书校验;但最简做法是回环明文口(nginx servers.conf 为
  localhost 提供 `127.0.0.1:30080/30443` 明文监听)。排查时先看子规则 JSON 的 `LastErrMsg` 字段。
- **子规则两个隐藏布尔字段**(UI「定制模式」里才有,默认 false;GET 对**所有**子规则都不回显这两个字段,
  即使已生效 —— 不要用 GET 空值判断没设置成功,PUT 时带上即可,生效与否只能靠实测请求):
  - `LocationInsecureSkipVerify: true` —— 忽略后端 TLS 证书验证(后端是自签 HTTPS 时必开,否则 502)。
  - `UseTargetHost: true` —— 用目标地址作为 Host 头发给后端;qBittorrent 等开了 HostHeaderValidation 的
    后端靠它解决经反代访问 401/403。
- **规则保存≠生效**:PUT 后运行中的监听可能仍持旧内存配置,`docker restart lucky` 才加载新配置。
  反直觉事故:旧规则里的错配置“潜伏”着,某次重启后被激活,看起来像“今天突然坏了”——排查时先看
  LastErrMsg + 最近重启时间。
- 反代规则的完整对象结构复杂 —— 新增/修改规则先 `rp list -j` 取现有规则 JSON 作模板。
  **修改已有规则用 `raw PUT /api/webservice/rule/<RuleKey> <完整规则JSON>`**;
  `POST /api/webservice/rules` 是「新增」,对已存在的规则返回 `WebServiceScopeKeyConflict`。不要凭空编造字段。
- **新增子规则(API)**:深拷贝一条已有子规则作模板(保留 OtherParams 超时等默认)→ `Key` 换成新的
  16 位字母数字(重复会冲突)→ 设 Domains/Locations/Remark/Enable → append 进主规则 ProxyList →
  `raw PUT /api/webservice/rule/<主RuleKey>`;PUT 后回读确认新 Key 已入库。
- **子规则的 `Locations` 是负载均衡目标,不是路径匹配**:一个子规则挂多个 Locations 会把请求
  轮流分给各后端(webapp 与 API server 互相污染,表现为随机 404/302)。路径分流必须另加前置路由
  (方案与现成脚本见 hermes-agent skill 的 `references/mobile-app-api-server.md` + `scripts/route_proxy.py`)。
- Lucky 正常以 HTTP/1.1 常规请求行转发上游;若自建上游要解析请求行,同时兼容绝对 URL 形式
  (`GET http://ip:port/path HTTP/1.1`),用 `urlsplit(...).path` 取路径。
- **Lucky 会复用上游 keep-alive 连接**:一条连接上只有第一个请求决定去哪个后端,后续请求
  沿用它 —— 自建的路径分流代理必须对非 `Upgrade` 请求改写成 `Connection: close`(现成实现见
  hermes-agent skill 的 `scripts/route_proxy.py`),否则表现为随机 404/302。
  排查配套认知:分流代理若只按「每连接首请求」打日志,日志里查不到某请求 **≠** 它没进来
  (可能搭了 keep-alive 顺风车);要用唯一路径探测(`?probeXYZ`)并 `docker logs <proxy> 2>&1 | grep probeXYZ` 查**全量**日志,别用 `--tail` 截断窗口。
- **判定 Lucky 是否真在转发**:临时 `docker stop` 上游容器 —— 外部入口应立刻变 502;若仍有
  别的响应,说明规则还指着别处(规则 PUT 后跑 `docker restart lucky` 强制重载再验)。

## 暴露新服务的约定(用户偏好)
- **用户说「DDNS」时默认指 Lucky**(不是另装 ddns-go):新服务默认在现有 54321 主规则里加子规则
  `<name>.example.com` → 新后端,**复用 `*.example.com` 通配证书和现有 DDNS 通配记录** ——
  不新建 DDNS 任务、不单独申请证书;新增子域名通常已能被通配记录解析。
- 同一个 hostname:port 要服务两个后端时,不要靠多 Locations(见上),用前置路由代理。
- **SafeLine(雷池)WAF 拓扑**:Lucky(54321 边缘 TLS)→ SafeLine tengine(127.0.0.1:18080,
  站点按域名匹配)→ 各后端;控制台 mgt 在 127.0.0.1:9443,经 Lucky 子规则 `waf.example.com`
  暴露(后端 https://127.0.0.1:9443 + "LocationInsecureSkipVerify: true")。

## 维护
- Lucky 前端每次升级会改 JS 包名/端点,若 CLI 报 404:重新抓
  `http://<host>:16601/` 的 JS 分包,`grep -o '/api/[a-z_/]*'` 比对 references/api-endpoints.md。
- 部署事实与应急手段(加密配置 .lkcf、-rResetUser 重置口令、SSH 隧道)见
  **unraid-server-ops** skill 的 `references/lucky.md`。
