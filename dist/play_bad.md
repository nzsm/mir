# 点开会出「提示页 / 播不了」的站（源端自己挡的，不是播放器问题）

实测方式：取首条片的播放地址直连，看返回的是视频分片还是图片/404。

| 站名 | 接口 | 症状 |
|---|---|---|
| 🔞黑料X┃CMS | `https://www.heiliaozyapi.com/api.php/provide/vod/?ac=list` | 播放地址返回图片（防盗提示页） |
| 💞黑色影视💞 | `https://heiliaozyapi.com/api.php/provide/vod/` | 播放地址返回图片（防盗提示页） |
| 黑料 | `https://www.heiliaozyapi.com/api.php/provide/vod/` | 播放地址返回图片（防盗提示页） |
| 红楼资源 | `https://www.hlzyapi.vip/api.php/provide/vod/` | 播放地址返回图片（防盗提示页） |
| 黑料资源 | `https://heiliaozyapi.com/api.php/provide/vod` | 播放地址返回图片（防盗提示页） |
