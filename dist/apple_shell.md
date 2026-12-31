# 私有壳（苹果/小苹果/XPG）到底有没有“密钥”

结论：**没有。这个仓里没有壳的接口地址，也没有壳的类。**

## 一、壳站配置全是空的

全量 110 仓 16233 站里，`csp_LiteApple / csp_Xpg / csp_XpgGuard / csp_LiteAppleGuard /
csp_Wexxpgtv / csp_WexxpgtvGuard / csp_XpgAmns / csp_WexAiPingGuoGuard / csp_HBPguo`
这一批共 **52 个站**，逐个看了 ext 字段：

| ext 情况 | 数量 |
|---|---|
| `null`（完全空） | 45 |
| 只有 `{"danmu": true}` 弹幕开关 | 6 |
| 空字符串 | 1 |
| **带 host / url / token 的** | **0** |

壳类的代码写法是 `host = cfg.ext`——ext 是空的，它就没有站可打。

## 二、壳的类本身也不在仓里

把镜像内 1052 个 jar / 伪装扩展名包全部按 zip 目录扫了一遍，
**没有任何一个包内含 `LiteApple` / `Xpg` / `WexAiPingGuo` / `HBPguo` 类**。

所以这批站是：壳名有、壳类没有、ext 地址没有——三重空。
在播放器里点它，连列表都拿不到，不可能走出真片。

## 三、同一部片在正常站上是好的

按你截图左上角片名《平行与垂直》反查全库采集站，实测：

| 站 | 解析出的 m3u8 | 总时长 |
|---|---|---|
| 红牛资源 | hn.bfvvs.com/play/egJQW8kd/index.m3u8 | **7068 秒** |
| 虎牙资源 | hd.kuktxu.com/play/elYMWXMa/index.m3u8 | **7068 秒** |
| 光速资源 | v.gsuus.com/play/ejROW5ve/index.m3u8 | **7068 秒** |
| 金鹰资源 | hd.kuktxu.com/play/elYMWXMa/index.m3u8 | **7068 秒** |
| 极速采集 | vv.jisuzyv.com/play/en5NW77d/index.m3u8 | **7068 秒** |

1 小时 57 分的真片。同一部片子，换这几站就能看。

## 四、入口现状

- `dist/good_uid_index4.json`（日常入口，40 仓 2787 站）：**壳站 0 个**
- `dist/uid_index.json`（全量，110 仓 16233 站）：壳站 52 个，都是上表那种空配置

日常入口里没有壳站，所以你点到“苹果源”不会是 4 号入口出来的。
