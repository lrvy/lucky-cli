# Lucky 3.x Admin API — 核心端点 (reverse-engineered from frontend JS)

来源: Lucky 3.8.1 (wanji_docker) 前端打包产物。与 Web UI 实际调用完全一致。
基础路径: `http://<host>:16601`。所有响应 JSON 带 `ret` (0=成功)。

## 认证
**主路径(OpenToken,静态 32 位,推荐)**:请求头 `openToken: <32位>` 或 URL
`?openToken=<32位>`。开启开关:设置→高级→OpenToken;也可 API 操作:PUT
`/api/baseconfigure`(完整对象)改 `EnableOpenToken=true`、`OpenToken=<32位>`、
`OpenTokenConfirmed=true`。本实例已启用,token 在 `/opt/data/.lucky-cli/config.json`。

**回退路径(账号密码 → JWT)**:账号是 **root**(不是 admin)。
1. `GET /api/login/challenge` 请求头必须带 `Lucky-Login-Session: <32字节随机hex>`
   → `{ret, binding, challengeId, expiresIn, nonce, publicKey(PEM)}`
2. 明文 `{"account","password","twoFA","challengeId","nonce"}` JSON 序列化后
   用 RSA **PKCS#1 v1.5** 公钥加密(JSEncrypt 兼容):utf-8 字节 >120 时按字符分块
   (每块 ≤120 字节),各自 base64 后用 **`.`** 连接。
3. `POST /api/login`(同一 `Lucky-Login-Session` 头)body `{challengeId, cipherText}`
   → `{ret:0, token, safeURL, frontendsetting}`。
4. 后续请求头 `Lucky-Admin-Token: <token>`;401 → 重新登录。

## 通用
| 端点 | 方法 | 说明 |
|---|---|---|
| `/api/info` | GET | 版本/OS/模块(需 token) |
| `/api/modules/list` | GET | 模块列表+隐藏状态 |
| `/api/baseconfigure` | GET/PUT | 基础配置(含 AllowInternetaccess 等) |
| `/api/logout` | PUT | 注销 |
| `/api/reboot_program` | GET | 重启 Lucky |
| `/api/v2l` | POST | 版本日志转换 |

## 反向代理 (webservice)
| 端点 | 方法 | 说明 |
|---|---|---|
| `/api/webservice/rules` | GET | 规则列表 `{ruleList:[...]}` |
| `/api/webservice/rules` | POST | 新增/整体保存(完整规则对象) |
| `/api/webservice/rules_lite` | GET | 精简列表 |
| `/api/webservice/rule/{RuleKey}` | PUT/DELETE | 更新(可带 ExpectedVersion)/删除 |
| `/api/webservice/rule/{RuleKey}/{GroupKey}/{true|false}` | GET | 启用/停用 |
| `/api/webservice/groups` | GET/POST/PUT/DELETE | 规则组 |
| `/api/webservice/{GroupKey}/{RuleKey}/config` | PUT | 子规则配置 |
| `/api/webservice/settings` | GET/PUT | 模块设置 |
| `/api/webservice/lastlogs` `/api/webservice/logs?pageSize=&page=` | GET | 日志 |
| `/api/webservice/statistics` `/api/webservice/statistics/summary` | GET | 统计 |

规则对象字段(来自 ruleList): RuleKey, RuleName, IPFilterRule, Network,
ListenIP, ListenPort, EnableTLS, Enable, Http3, CorazaWAF, ...(以 `rp list -j` 输出为准)。

## 端口转发
| 端点 | 方法 | 说明 |
|---|---|---|
| `/api/portforwards` `/api/portforwards_lite` | GET | 列表 |
| `/api/portforward` | POST/PUT/DELETE(`?key=`) | 增/改/删 |
| `/api/portforward/enable?enable=&key=` | GET | 开关 |
| `/api/portforward/configure` | GET/PUT | 模块配置 |
| `/api/portforward/{key}/logs` | GET | 单规则日志 |

## DDNS
| 端点 | 方法 | 说明 |
|---|---|---|
| `/api/ddnstasklist` | GET | 任务列表 `{data:[...]}` |
| `/api/ddns` | POST/PUT(`?key=`)/DELETE(`?key=`) | 增/改/删 |
| `/api/ddns/enable?enable=&key=` | GET | 开关 |
| `/api/ddns/manualSync?key=` | GET | **手动同步**(超时给 120s) |
| `/api/ddns/webhooktest` | POST | 测试 webhook |
| `/api/ddns/configure` `/api/ddns/credential-sources` | GET/PUT | 配置/DNS 凭据源 |
| `/api/ddns/logs` `/api/ddns/lastlogs` | GET | 日志 |

## SSL / ACME
| 端点 | 方法 | 说明 |
|---|---|---|
| `/api/ssl` | GET/POST/PUT/DELETE(`?key=`) | 证书列表/增改删 |
| `/api/ssl/{key}?enable=` | PUT | 开关 |
| `/api/ssl/manualsync?key=` | GET | 手动续期(超时给 180s) |
| `/api/ssl/setting` `/api/ssl/flush` | GET/PUT | 设置/刷盘 |
| `/api/ssl/logs` `/api/ssl/lastlogs` | GET | 日志 |

## WOL
| 端点 | 方法 | 说明 |
|---|---|---|
| `/api/wol/devices` `/api/wol/devices_lite` | GET | 设备列表 |
| `/api/wol/device` | POST/PUT/DELETE(`?key=`) | 增改删 |
| `/api/wol/device/wakeup?key=` | GET | 唤醒(超时 125s) |
| `/api/wol/device/shutdown?key=` | POST | 关机(超时 125s) |
| `/api/wol/logs` `/api/wol/lastlogs` | GET | 日志 |

## Cron
| 端点 | 方法 | 说明 |
|---|---|---|
| `/api/cron/list` | GET/POST/PUT/DELETE(`?key=`) | 任务增改删查 |
| `/api/cron/enable?enable=&key=` | GET | 开关 |
| `/api/cron/jobs/trigger?key=` | POST | 立即触发 |
| `/api/cron/dojobs` | GET | 执行(启动时) |
| `/api/cron/expressioncheck?expression=` | GET | 表达式校验 |
| `/api/cron/logs` `/api/cron/lastlogs` | GET | 日志 |

## STUN / IP过滤器 / 其他常用
| 端点 | 方法 | 说明 |
|---|---|---|
| `/api/stunrulelist` | GET | STUN 规则 |
| `/api/stunrule` | POST/PUT/DELETE(`?key=`) | 增改删 |
| `/api/stunrule/enable?enable=&key=` | GET | 开关 |
| `/api/ipfliter/list` (注意拼写 ipfliter) | GET | IP 过滤规则 |
| `/api/ipfliter/porttrap/blockedips` | GET | 端口诱捕黑名单 |
| `/api/frp/list` `/api/cloudflared/list` | GET/PUT | FRP/Cloudflared |
| `/api/status/host-overview` `/api/status/host-processes` | GET | 主机状态 |

## Coraza WAF(内置 WAF 模块)
模块清单确认存在 `coraza`(万吉 Docker 版自带);`GET /api/coraza/list` 返回 `{"list":null}` = 尚未创建实例。
| 端点 | 方法 | 说明 |
|---|---|---|
| `/api/coraza/list` | GET/POST/PUT | 实例列表 / 新建 / 更新(完整实例对象) |
| `/api/coraza/list/{key}` | GET/DELETE | 实例详情 / 删除 |
| `/api/coraza/instancelist` | GET | 简化列表(子规则里选实例用) |
| `/api/coraza/OWASPCoreRuleset` | GET | 内置 CRS 文件清单(27 个:`REQUEST-901-INITIALIZATION.conf` … `RESPONSE-980-CORRELATION.conf`) |
| `/api/coraza/logs?pageSize=&page=` | GET | WAF 拦截日志 |
| `/api/coraza/instanceorderadjustment` | PUT | 实例排序 |
- 实例对象字段(取自前端源码默认值):`{Key:"", Name:"", Enable:true, InboundScoreThreshold:6, OutboundScoreThreshold:4, CorazaWAFConfigList:[], RuleExclusions:[]}`;`CorazaWAFConfigList` 每项形如 `{Type:"str"|"file"|"OWASPCoreRuleset", Param:<规则文本|文件路径|CRS 文件名串>, Remark:""}`。
- 绑定:主规则 JSON 里 `CorazaWAF: true` + `CorazaWAFInstance: <实例 Key>`(两字段本来就在主规则对象里)。**实例创建/绑定流程尚未在本实例实测**,启用前先在 UI 或一条测试规则上验证,并注意 MtPhotos 大文件上传等误报源。
- 选型(用户问过 Coraza vs SafeLine 雷池社区版):Coraza 零新增容器、随 Lucky 升级、OWASP CRS 正则规则;SafeLine 语义引擎误报更少、有 CC/Bot 防护与可视化白名单,但要独立容器栈(~2GB 内存)、**社区版限 10 站点 + 单线程 + 禁商用**。家庭 NAS 场景先用 Coraza,确需防 CC/爬虫再叠 SafeLine。

## Docker(内置 docker 管理模块)
`/api/docker/*`:containers(CRUD/start/stop/restart/logs/stats/files)、images(pull/
build/push/upgrade-*)、compose(up/down/start/stop/backup/restore)、volumes、
networks、tasks、system-info。基本是 Docker API 的薄封装。

## 维护
Lucky 升级后端点可能变化;重新抓 `http://<host>:16601/` 首页引用的 JS(含懒加载
分包,文件名 `lucky_*.js`),`grep -oE '"/api/[a-z_/{}]+'` 比对更新本文件。
