# 10 站待重写处理记录（不脱壳、不引用带壳 JAR）

出网对照：baidu.com 200，说明测速机自身出网正常，下面的失败是站点侧。

## 一、逐站黑盒实测

| 站名 | 原 Guard 类 | 实测目标域 | 分类/首页 | 搜索 | 详情 | 判定 |
|---|---|---|---|---|---|---|
| 指南4K | NewErXiaoGuard | 4kzn.top | 503 `upstream connect error` | — | — | 源站挂了 |
| 指南4K | AiNewXiaoPanGuard | 同上 | 503 | — | — | 源站挂了 |
| 雷鲸4K | NewLeiJingGuard | leijing.xyz / leijing1.com | 200，1623B，CF 挑战页 | 被拦 | 被拦 | WebView 降级 |
| 哔哩影视 | NewBiLiYSGuard | bilibili.com | 200，147KB 正常 | 官方站可用 | 官方站可用 | 可换 Bili 明文类 |
| 海绵4K | WexTYhaimianGuard | hmxz.org | 200，53B，`/_guard/html.js?js=click_html` | 需点击验证 | — | WebView 降级 |
| 夸父4K | WexQKkuafuGuard | kfzy.cc / kfzys.net | 503 `upstream connect error` | — | — | 源站挂了 |
| 苹果秒播 | WexAiPingGuoGuard | miqk.cc | DNS 失败 | — | — | 暂不可用 |
| 下饭秒播 | WexAiJuXiaFanGuard | xiaomiai.site | DNS 失败 | — | — | 暂不可用 |
| 小米优浠 | XiaoYiGuard | 未暴露域名 | 无法探测 | — | — | 暂不可用 |
| 至臻在线 | ZhiZhenGuard | mihdr.top / zhizhenpan.fun | mihdr.top 连不上；zhizhenpan.fun 跳到 `abovedomains.com/forsale` | SPA 空壳 | — | 域名停放（在售） |

## 二、为什么没做"抓包重建接口"

10 个站里没有一个还能给出可用的四类响应：3 个源站 503、1 个域名停放（在售）、2 个 DNS 失效、1 个 CF 挑战、1 个 JS 点击验证、1 个域名未暴露。没有真实响应可抓，XBPQ/JS/PY 重写缺少事实依据，写出来也是猜的。按第 3 条归为"WebView 降级 / 暂不可用"。

## 三、明文替代映射（上游若复活，按此接回）

| 站名 | 接回用的明文类 | 需要的 ext |
|---|---|---|
| 指南4K | csp_FourKZN | `{"commonConfig":".../yoursmile66/TVBox/main/json/peizhi.json"}` |
| 雷鲸4K | csp_Panta / csp_PanWebShareCloudLJ | site: leijing.xyz, leijing1.com |
| 海绵4K | csp_Hmxz / csp_PanWebShareCloudHM | site: haimian.eu.org, hmxz.org |
| 夸父4K | csp_PanWebShareKF / csp_FishKF | site: kfzys.net（带 cookie）/ kfjwzz.com |
| 至臻 | csp_Wobg / csp_Mogg | site: mihdr.top |
| 苹果秒播 | csp_Wexxpgtv | 无需 ext |
| 下饭秒播 | csp_PanWebShare | site 组 |
| 哔哩影视 | csp_Bili | 无需 ext |

## 四、当前配置状态

- 5 个占位仓、10 个站全部保留在原位置
- `searchable:0`、`quickSearch:0`、`changeable:0`
- 站名后缀 `（待重写·私有接口）`
- 仓内**不再有 spider 字段**，加载链里不存在任何带壳 JAR
- 点进去表现为"该源暂不可用"，不会闪退、不会触发壳的 native 崩溃

## 五、四步验收（启用条件）

某站复活后，依次确认：搜索有结果 → 分类正常 → 详情有剧集 → 播放地址可访问。四项全过才把 searchable/quickSearch 改回 1。任一项不过，保持占位。
