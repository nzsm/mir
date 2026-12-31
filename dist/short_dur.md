# 播放时长体检：谁在给你放「引流提示片」

实测 259 个采集站首条片的 m3u8 总时长。判据很硬，两者区间完全不重叠：

- **真片**：最短 664 秒（11 分钟），多数 2700~8800 秒
- **引流片**：全部 ≤439 秒（最长 7 分 19 秒），画面里挂着「请使用 XX 专用播放器/线路」

## 短引流站（20 个，已从日常入口剔出）

| 时长 | 站名 | 接口 |
|---|---|---|
| 141s | 🔞小鸡 | https://api.xiaojizy.live/provide/vod |
| 141s | 小鸡资源 | https://api.xjzyapi.com/provide/vod |
| 162s | 大众资源 | https://dzzy.com/api.php/provide/vod/ |
| 166s | 🔞辣椒 | http://api.11bat.com/api.php/provide/vod/ |
| 238s | 🔞番茄┃CMS | https://fqzy.me//api.php/provide/vod/?ac=list |
| 238s | 🔞桃花┃CMS | https://thzy1.me/api.php/provide/vod/?ac=list |
| 238s | 🔞精品资源 | http://www.jingpinx.com/api.php/provide/vod/ |
| 238s | 采集┃🔞桃花资源 | https://thzy1.me/api.php/provide/vod/ |
| 238s | 💞国产资源💞 | https://fqzy.me/api.php/provide/vod/?ac=list |
| 238s | 番茄资源 | https://fqzy.me//api.php/provide/vod/ |
| 319s | 🔞采集.森林资源 | https://beiyong.slapibf.com/api.php/provide/vod/?ac=list |
| 319s | 🔞森林采集 | https://slapibf.com/api.php/provide/vod/ |
| 319s | 🔞森林┃CMS | http://slapibf.com/api.php/provide/vod |
| 319s | 撸铁🥥森林 | https://beiyong.slapibf.com/api.php/provide/vod/ |
| 319s | 森林资源 | https://slapibf.com/api.php/provide/vod/?ac=list |
| 319s | 森林\|采集 | https://slapibf.com/api.php/provide/vod |
| 319s | 🔞森林 | http://senlinzy2.com/api.php/provide/vod/?ac=list |
| 431s | 👭搜AV资源👭 | https://souavzy.net/api.php/provide/vod/ |
| 439s | 🔞CK百货┃CMS | https://ckbh1.xyz/api.php/provide/vod/?ac=list |
| 439s | 👭ck百货👭 | https://ckbh1.xyz/api.php/provide/vod/ |

## 结论：这类不是「播不了」

源端 m3u8 的主列表只有一条码率，指向的就是那段 3 分钟提示片，**里面没有藏着真片地址**。
EXO / IJK / MPV 拿到的都是同一个文件，所以换内核一样是这句话——这不是播放器缺陷，
也不是签名拦的，是它只肯给你这段。真片在它自家 App 里，这是它的引流设计，播放器端绕不过。

真片源最短 664 秒，所以你看到 2~7 分钟就挂「请使用 XX 线路」的，直接判引流，不用再看内核。