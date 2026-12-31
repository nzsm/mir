# 私有壳站：类补全，站全留

## 结论先说

这 52 个站**全部保留在个人入口**，而且壳的**类找回来了**——之前我说“没有类”是扫错了地方：
我只扫了 zip 目录名，没扫 dex 内部的类字符串。改扫 dex 后，**109 个包内含 LiteApple 类**。

## 两只壳分别补上了什么

| 壳 | 站数 | 补的引擎 | 依据 |
|---|---|---|---|
| `csp_LiteApple` 系 | 29 | `mirror/xiaohuonihao__baohe/lib/ap.jar`（667KB） | dex 内含 `Lcom/github/catvod/spider/LiteApple;`，同时含 `Lbase/spider/Spider;` 基础接口，类总数 72 |
| `csp_Xpg` 系 | 10+ | `mirror/_engines/fenghuang.jar`（3.1MB） | dex 内含 `Lcom/github/catvod/spider/Xpg;` |

两个包都已镜像进你自己的仓，raw 直链可下，不经过任何中转。

## 它的接口不是死的，是要签名

LiteApple 类里硬编码 `https://api.upyunso.com/`，我分多种方式探过：

| 方式 | 返回 |
|---|---|
| DNS | 正常解析到 23.225.145.138 |
| `http://` 根路径 | **403**（openresty，服务器在） |
| `https://` 各路径 | 503（后端 upstream 断） |
| 本机对照 baidu / github | 200 / 200（出网正常） |

403 而不是 404/超时，说明服务端在、但要求签名。而类里正好有 `signum` 字段——
签名是类内部算的，不是我们能手写补的。**所以正确做法不是绕开它，是把类挂回去让它自己算签名。**

这也解释了为什么上游这些站不带 jar：它们一旦缺类，就只剩一个壳名，什么都出不来。

## 入口现状

`dist/my_index.json` — 2052 站 / 45 仓，52 个壳站全在，配好了各自的引擎包。
