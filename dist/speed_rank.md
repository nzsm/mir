# 速度榜单（实测，分开看）

四段计时的原始数据在 `dist/speed_rank.json`。但一次性等四段没有意义——
你要的是两个数：**打开站多快**、**点了多快出画面**。所以拆成两个榜。

能测通 70 个采集站；测不通的：无片 22、非m3u8 19、死链 17、无分类 9。

## 一、浏览榜（首页响应，越小越快）

| # | 档 | 首页 | 站名 | 接口 |
|---|---|---|---|---|
| 1 | A | 426ms | 黑料资源 | https://heiliaozyapi.com/api.php/provide/vod |
| 2 | A | 521ms | 👭百花资源👭 | https://bhziyuan.com/api.php/provide/vod/ |
| 3 | A | 547ms | 360资源 | https://360zy.com/api.php/provide/vod/?ac=list |
| 4 | A | 566ms | 🔞百花┃CMS | https://bhziyuan.com/api.php/provide/vod/?ac=list |
| 5 | A | 608ms | 🛝360┃采集🛝 | https://360zy.com/api.php/provide/vod? |
| 6 | A | 698ms | 黑料 | https://www.heiliaozyapi.com/api.php/provide/vod/ |
| 7 | A | 709ms | 采集┃光速 | https://api.guangsuapi.com/api.php/provide/vod/from/ |
| 8 | A | 736ms | 🔞黑料X┃CMS | https://www.heiliaozyapi.com/api.php/provide/vod/?ac |
| 9 | A | 755ms | 🔞155┃CMS | https://155api.com/api.php/provide/vod |
| 10 | A | 769ms | 🔞玉兔┃CMS | https://apiyutu.com/api.php/provide/vod |
| 11 | A | 771ms | 百度 | https://api.apibdzy.com/api.php/provide/vod?ac=list |
| 12 | B | 800ms | 💕老色逼(直连) | https://apilsbzy1.com/api.php/provide/vod/?ac=list |
| 13 | B | 807ms | 360资源 | https://360zy.com/api.php/provide/vod/at/json |
| 14 | B | 808ms | 采集┃🔞老色逼资源 | https://apilsbzy1.com/api.php/provide/vod/ |
| 15 | B | 809ms | 👭ckzy👭 | https://ckzy.me/api.php/provide/vod |
| 16 | B | 811ms | 采集┃百度资源 | https://api.apibdzy.com/api.php/provide/vod/?ac=list |
| 17 | B | 824ms | 红牛┃伦理 | https://www.hongniuzy2.com/api.php/provide/vod/from/ |
| 18 | B | 867ms | 天涯资源 | https://tyyszyapi.com/api.php/provide/vod/at/?ac=lis |
| 19 | B | 880ms | 百度云资源 | https://api.apibdzy.com/api.php/provide/vod |
| 20 | B | 891ms | [採集]光速慢播(浮水印廣告) | https://api.guangsuapi.com/api.php/provide/vod/from/ |
| 21 | B | 904ms | 🈲 成人频道[豪华]🌈 | https://hhzyapi.com/api.php/provide/vod/from/hhm3u8? |
| 22 | B | 907ms | 百度资源(切) | https://api.apibdzy.com/api.php/provide/vod/ |
| 23 | B | 911ms | 采集┃天涯资源 | https://tyyszy.com/api.php/provide/vod/ |
| 24 | B | 926ms | 🍊天涯采集 | https://tyyszyapi.com/api.php/provide/vod/ |
| 25 | B | 927ms | 🔞老色p┃CMS | https://apilsbzy1.com/api.php/provide/vod |
| 26 | B | 958ms | 💞黑色影视💞 | https://heiliaozyapi.com/api.php/provide/vod/ |
| 27 | B | 968ms | 🔞鸡坤┃CMS | https://jkunzyapi.com/api.php/provide/vod |
| 28 | B | 973ms | 🔞155采集 | https://155api.com/api.php/provide/vod/ |
| 29 | B | 1004ms | 采集┃CK资源 | https://www.ckzy1.com/api.php/provide/vod/ |
| 30 | B | 1012ms | 🔞iKun | https://www.ikunzy.cc/api.php/provide/vod/ |
| 31 | B | 1036ms | 🔞91麻豆┃備2 | http://www.9191md.me/api.php/provide/vod/ |
| 32 | B | 1054ms | 👭豆豆资源👭 | https://api.douapi.cc/api.php/provide/vod/ |
| 33 | B | 1082ms | 🔴360\|采集 | https://360zy.com/api.php/provide/vod/from/360zy |
| 34 | B | 1083ms | 采集┃♌大柰子资源 | https://apidanaizi.com/api.php/provide/vod/at/json/ |
| 35 | B | 1084ms | 红楼资源 | https://www.hlzyapi.vip/api.php/provide/vod/ |
| 36 | B | 1085ms | 🔞红桃 | https://apidanaizi.com/api.php/provide/vod/ |
| 37 | B | 1109ms | 大奶资源 | https://apidanaizi.com/api.php/provide/vod/?ac=list/ |
| 38 | B | 1112ms | 采集┃魔都资源 | https://www.mdzyapi.com/api.php/provide/vod/ |
| 39 | B | 1121ms | 🍎天涯🔹蓝光 | https://tyyszyapi.com/api.php/provide/vod/?ac=list |
| 40 | B | 1133ms | 👠鸡坤资源 | https://jkunzyapi.com/api.php/provide/vod/ |

## 二、起播榜（m3u8 + 首分片，越小越快）

| # | 档 | 起播 | m3u8 | 分片 | 片长 | 站名 |
|---|---|---|---|---|---|---|
| 1 | B | 1275ms | 1275 | 0 | 1696s | 百度 |
| 2 | B | 1606ms | 1606 | 0 | 0s | 采集┃魔都资源 |
| 3 | B | 1927ms | 1756 | 171 | 4661s | 红楼资源 |
| 4 | C | 2117ms | 926 | 1191 | 0s | 👭百花资源👭 |
| 5 | C | 2281ms | 2281 | 0 | 1696s | 🈲 成人频道[百度]🌈 |
| 6 | C | 2458ms | 1312 | 1146 | 0s | 🔞百花┃CMS |
| 7 | C | 2531ms | 313 | 2218 | 605s | 红牛┃伦理 |
| 8 | C | 2584ms | 1483 | 1101 | 924s | 🔞91麻豆┃備2 |
| 9 | C | 2652ms | 1204 | 1448 | 2597s | 橘猫影视(聚) |
| 10 | C | 2672ms | 1100 | 1572 | 3714s | [採集]光速慢播(浮水印廣告) |
| 11 | C | 2687ms | 1094 | 1593 | 1814s | 🔞红桃 |
| 12 | C | 2694ms | 1044 | 1650 | 3714s | 🌕┃光速┃影视 |
| 13 | C | 2709ms | 1265 | 1444 | 0s | 🔞155┃CMS |
| 14 | C | 2730ms | 1011 | 1719 | 1814s | 大奶资源 |
| 15 | C | 2779ms | 251 | 2528 | 605s | 采集┃金鹰 |
| 16 | C | 2785ms | 1096 | 1689 | 3714s | 采集┃光速 |
| 17 | C | 2789ms | 1234 | 1555 | 3674s | 黑料资源 |
| 18 | C | 2795ms | 1315 | 1480 | 1814s | 撸铁🥥红桃 |
| 19 | C | 2798ms | 1503 | 1295 | 0s | 撸铁🥥jkun(直连) |
| 20 | C | 2855ms | 1655 | 1200 | 0s | 155资源 |
| 21 | C | 2901ms | 1587 | 1314 | 0s | 采集┃🔞jkun1 |
| 22 | C | 2904ms | 1258 | 1646 | 1696s | 百度云资源 |
| 23 | C | 2952ms | 1248 | 1704 | 6765s | 木吉资源 |
| 24 | C | 2961ms | 1526 | 1435 | 0s | 💕老色逼(直连) |
| 25 | C | 3063ms | 1740 | 1323 | 0s | 🔞鸡坤┃CMS |
| 26 | C | 3066ms | 1632 | 1434 | 3581s | 淘片资源 |
| 27 | C | 3129ms | 1651 | 1478 | 0s | 采集┃🔞jkun |
| 28 | C | 3161ms | 1745 | 1416 | 0s | 老色逼资源 |
| 29 | C | 3196ms | 1598 | 1598 | 3674s | 💞黑色影视💞 |
| 30 | C | 3243ms | 1058 | 2185 | 7866s | 🈲 成人频道[豪华]🌈 |
| 31 | C | 3252ms | 1650 | 1602 | 0s | 🔞iKun |
| 32 | C | 3260ms | 1771 | 1489 | 6765s | 母鸡资源 |
| 33 | C | 3306ms | 1468 | 1838 | 3581s | 🚦┃淘片┃资源 |
| 34 | C | 3427ms | 1534 | 1893 | 3674s | 🔞黑料X┃CMS |
| 35 | C | 3480ms | 1498 | 1982 | 0s | 👠鸡坤资源 |
| 36 | C | 3498ms | 2573 | 925 | 0s | 性吧资源 |
| 37 | C | 3557ms | 2200 | 1357 | 0s | 🔞155采集 |
| 38 | C | 3612ms | 1361 | 2251 | 4664s | 👭ckzy👭 |
| 39 | C | 3758ms | 1881 | 1877 | 0s | 🔞jkun资源🌈 |
| 40 | C | 3794ms | 2133 | 1661 | 0s | 🔞玉兔┃CMS |

## 三、综合推荐（两项都不差，且片长是真片）

| # | 综合 | 首页 | 起播 | 片长 | 站名 |
|---|---|---|---|---|---|
| 1 | 0.1573 | 771ms | 1275ms | 1696s | 百度 |
| 2 | 0.2312 | 1084ms | 1927ms | 4661s | 红楼资源 |
| 3 | 0.2433 | 426ms | 2789ms | 3674s | 黑料资源 |
| 4 | 0.2557 | 824ms | 2531ms | 605s | 红牛┃伦理 |
| 5 | 0.2656 | 709ms | 2785ms | 3714s | 采集┃光速 |
| 6 | 0.2717 | 891ms | 2672ms | 3714s | [採集]光速慢播(浮水印廣告) |
| 7 | 0.2767 | 1036ms | 2584ms | 924s | 🔞91麻豆┃備2 |
| 8 | 0.2882 | 880ms | 2904ms | 1696s | 百度云资源 |
| 9 | 0.2883 | 1085ms | 2687ms | 1814s | 🔞红桃 |
| 10 | 0.2935 | 1109ms | 2730ms | 1814s | 大奶资源 |
| 11 | 0.2953 | 1165ms | 2694ms | 3714s | 🌕┃光速┃影视 |
| 12 | 0.3083 | 1233ms | 2795ms | 1814s | 撸铁🥥红桃 |
| 13 | 0.3155 | 904ms | 3243ms | 7866s | 🈲 成人频道[豪华]🌈 |
| 14 | 0.3159 | 736ms | 3427ms | 3674s | 🔞黑料X┃CMS |
| 15 | 0.3163 | 958ms | 3196ms | 3674s | 💞黑色影视💞 |
| 16 | 0.3356 | 809ms | 3612ms | 4664s | 👭ckzy👭 |
| 17 | 0.3519 | 1794ms | 2779ms | 605s | 采集┃金鹰 |
| 18 | 0.353 | 1926ms | 2652ms | 2597s | 橘猫影视(聚) |
| 19 | 0.3597 | 926ms | 3808ms | 879s | 🍊天涯采集 |
| 20 | 0.4211 | 2496ms | 2952ms | 6765s | 木吉资源 |
| 21 | 0.4373 | 698ms | 5086ms | 3674s | 黑料 |
| 22 | 0.4418 | 2423ms | 3306ms | 3581s | 🚦┃淘片┃资源 |
| 23 | 0.4502 | 1249ms | 4671ms | 2754s | 🐝樱花资源 |
| 24 | 0.4718 | 1083ms | 5136ms | 1814s | 采集┃♌大柰子资源 |
| 25 | 0.4928 | 4022ms | 2281ms | 1696s | 🈲 成人频道[百度]🌈 |
| 26 | 0.5159 | 1004ms | 5808ms | 4664s | 采集┃CK资源 |
| 27 | 0.5258 | 2118ms | 4752ms | 4664s | CK资源3 |
| 28 | 0.5635 | 1121ms | 6318ms | 879s | 🍎天涯🔹蓝光 |
| 29 | 0.5665 | 4207ms | 3066ms | 3581s | 淘片资源 |
| 30 | 0.5854 | 907ms | 6838ms | 1696s | 百度资源(切) |

## 为什么榜单不是 2052 站

个人入口共 2052 站，能排进速度榜的 **1354 站**（A 1039 / B 84 / C 114 / D 117）。

排不进去的 698 站，是**我这边拿不到可测地址**，不是它们坏：

| 情况 | 数量 |
|---|---|
| csp 站 ext 为空（规则由 APP 内的类自己加载） | 82 |
| csp 站规则地址已死（HTTPError） | 52 |
| PY/JS 站 api 不是直链（形如 py_xxx，脚本在仓内别处） | 81 |
| 私有壳站（域名与签名由类内自带，探不到） | 52 |
| 其余未实测 | 431 |

这份榜现在**按站排**，同一个接口下的多个站名一起上榜，所以数量对得上了。
