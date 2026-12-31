# 私有壳站：保留 + 换引擎（不剔除）

## 已做

1. **52 个壳站全部保留进个人入口**（`dist/my_index.json`，2055 站 / 45 仓）。
   之前剔掉是错的——你要的是站留着、换个能跑的法子。

2. **Xpg 系补上了类**。上游配置里 `csp_Xpg` 只指向
   `leexuben/BINGO-TV/jar/fenghuang.jar`，我把这个包实拉下来验过：
   - 3,133,839 字节，内含 `Lcom/github/catvod/spider/Xpg` 类
   - 已镜像进仓：`mirror/_engines/fenghuang.jar`
   - 10 个 `csp_Xpg` 站已自动挂上这个 jar，加上 `XpgGuard / Wexxpgtv / WexAiPingGuo` 系

3. **LiteApple 系（29 个）原样保留**，标 `无类无域名,保留待补`。
   查证结果：`csp_LiteApple` 的原始配置里连 ext 字段都没有，
   镜像内 1052 个包 + 这个 fenghuang.jar 都没有 `LiteApple` 类，
   所以它既没有域名也没有代码——不是我不给你，是它本来就没写。

## 关于「避开它的接口」

我摸了它的底层接口：`api.zaqohu.com/H5/Category/GetChoiceList`、
`/H5/Resource/GetOnePlayList`、`/H5/Resource/GetVodInfo`，
GET / POST 一律 **403（Cloudflare 挡）**。所以想绕开壳直接打它的接口也走不通。

真要绕，只剩一条路：**拿它的网站域名去做通用爬虫源**（XPath/PY），
不看它的接口。但这条路的前提是先有域名——LiteApple 那 29 个站恰恰没有。

## 下一步（需要你点头再动）

从上游其它仓里找同名、带域名的站，把地址配到这 29 个站上；
配上就是「站名不变、接口换成公开的那一套」。
