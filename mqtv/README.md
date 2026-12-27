# 麻雀（mqtv）中转 —— 让这个站能直接进播放器

## 这是什么

麻雀（`www.mqtv.fun`，发布页 mqtv.cc / mqtv.one）**本身是能接的**，我已经把它的完整链路跑通了：

```
分类 4 个 → 列表 25 条/页 → 搜索「仙逆」4 条 → 详情（3 条线路）→ 解出 m3u8 → 实测 200 能播
```

卡点只有一个：它的数据接口要一个 **几分钟就过期的 token**，播放地址还要 **AES 解密**。播放器算不了这两样，所以中间需要一个小中转。

这个 Worker 就是那个中转：把麻雀包成一个**标准苹果CMS JSON 接口**，任何播放器（TVBox / NZ）都能像填普通采集站一样填它。

## 他的逻辑到底是什么（三句话）

1. 打开任意页面，HTML 里有一行 `window.pageid = 'xxxx'`
2. token = `base64( 异或( base64(pageid), 'Mcxos@mucho!nmme' ) )`，拼在接口后面
3. 播放时解析页返回的 `"url":"<AES密文>"`，用 `md5(seed+'lemon')` 派生的 key/iv 做 AES-CBC 解密，得到 m3u8

这三步 Worker 全包了，你只需要部署一次。

---

## 第一步：部署（Cloudflare，免费额度够用）

1. 打开 <https://dash.cloudflare.com/>，登录或注册（免费）
2. 左侧菜单点 **Workers & Pages** → 右上 **Create** → 选 **Worker**（不是 Pages）
3. 名字随便起，比如 `mqtv`，点 **Deploy**（先让它建一个空 Worker）
4. 建好后点 **Edit code**，把编辑器里默认的代码**全删掉**
5. 打开我给你的 `worker.js`，**全选复制**，粘贴进去
6. 右上角 **Deploy** 保存
7. 页面上会显示你的地址，形如：
   ```
   https://mqtv.你的子域.workers.dev
   ```
   这个就是中转地址，记下来

> 说明：代码里 `HOST` 写的是 `https://www.mqtv.fun`。如果哪天这个域名挂了，只改这一行，重新 Deploy 就行。

## 第二步：自测（30 秒）

浏览器直接打开：

```
https://mqtv.你的子域.workers.dev/api.php/provide/vod/?ac=list
```

看到 `{"class":[{"type_id":"movie","type_name":"电影"}...` 就说明中转活了。

再打开：

```
https://mqtv.你的子域.workers.dev/api.php/provide/vod/?ac=detail&wd=仙逆
```

能看到 `仙逆` 的 JSON 就彻底没问题。

## 第三步：填进播放器

配置里加一个站（`api` 换成你自己的地址，注意结尾那段 `/api.php/provide/vod/` 别丢）：

```json
{
  "key": "mqtv",
  "name": "麻雀",
  "type": 1,
  "api": "https://mqtv.你的子域.workers.dev/api.php/provide/vod/",
  "searchable": 1,
  "quickSearch": 1,
  "filterable": 0
}
```

- 直接把这段贴进你现有配置的 `sites` 数组里，或者单独做一份只有这个站的配置填进播放器
- `type` 必须是 **1**（标准 JSON 采集），不要写成 3
- 填完回首页会多出「麻雀」，分类：电影 / 电视剧 / 综艺 / 动漫，搜索可用

---

## 接口一览（想自己改的话）

| 用途 | 地址 |
|---|---|
| 分类 | `/api.php/provide/vod/?ac=list` |
| 列表 | `/api.php/provide/vod/?ac=detail&t=movie&pg=1` |
| 搜索 | `/api.php/provide/vod/?ac=detail&wd=关键词` |
| 详情 | `/api.php/provide/vod/?ac=detail&ids=/play/ct/25660` |
| 取流（内部用） | `/play?raw=<集数码>&api=<解析接口>` → 302 到真实 m3u8 |

`t` 可选：`movie`、`tv`、`va`、`ct`

## 已知情况

- **token 是短效的**：Worker 每次请求都会重新去站点页面取 pageid，所以不会有「token 过期」的问题；代价是每个请求多一跳（约 0.3 秒）
- **播放能过**：实测 `仙逆 第01集` 解出 `https://cmxapi.cmxjxjj.lol/cache/...m3u8`，返回 200 `#EXTM3U`
- **上游改版就废**：如果站点换了字段名或改了加密方式，要么改代码里对应的正则，要么这站就到此为止（这种站平均半年动一次）
- **免费额度**：Workers 免费版每天 10 万次请求，一个人看片完全够
- **Cloudflare 出口**：Worker 跑在 CF 海外节点，个别时候站点会拒海外 IP。如果自测那步返回 403/500，把报错发我，我加一层备用的兜底线路
