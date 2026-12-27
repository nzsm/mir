# mir — 上游配置镜像池

把一批外部 TVBox 仓的配置文件（`.json` / `.txt` / `.m3u`）同步到本仓，上游更新这里跟着更新；**上游删文件或删库，这里不删**，原样留着并在名字后面标「（删除项）」。

## 目录

| 路径 | 说明 |
|---|---|
| `upstream.json` | 要镜像的上游仓列表，增删仓只改这一个文件 |
| `mirror/<owner>__<repo>/<原路径>` | 镜像到的正文，原样保留上游目录结构 |
| `dist/index.json` | 全量索引：每个文件一条（含超大未镜像、已删除项） |
| `dist/urls.json` | 给播放器/云仓吃的地址列表 `{"urls":[{name,url}]}` |
| `dist/urls.txt` | 同上，纯链接一行一个 |
| `dist/deleted.json` | 被上游删掉、本仓仍保留的清单 |
| `mirror.mjs` | 同步脚本（Node 20，零依赖） |
| `.github/workflows/mirror.yml` | 每 6 小时自动跑一次（`40 */6 * * *`），也可手动触发 |

## 播放器 / 云仓填这个

```
https://raw.githubusercontent.com/nzsm/mir/main/dist/urls.json
```

纯文本版：

```
https://raw.githubusercontent.com/nzsm/mir/main/dist/urls.txt
```

单个镜像文件直接可用，例如：

```
https://raw.githubusercontent.com/nzsm/mir/main/mirror/rrzt__homeday/fuli18.json
```

## 同步逻辑

1. 用 GitHub API 取每个上游仓的文件树（带 blob sha、大小）；
2. 只搬 `.json` / `.txt` / `.m3u` / `.m3u8`，jar、apk、图片不搬；
3. 单文件超过 `upstream.json` 里的 `max_bytes`（默认 512KB）→ 只在索引登记地址和大小，不下正文（避免仓被撑爆）；
4. sha 和数据都没变 → 跳过；变了 → 下载覆盖；
5. 需要下载的文件超过 40 个时先 `git clone --depth 1` 再复制，省 API 配额；
6. **上游这轮没有的文件，本仓不删**，状态记 `deleted`，名字后缀「（删除项）」，地址照常可用；
7. 某个文件这轮没取到（网络/限流）→ 继续沿用上次内容，不把地址写坏；
8. 上游文件里夹带别人的 Token/密钥时，只把**令牌本身**替换成 `***已脱敏***` 再落地（否则 GitHub 密钥扫描会直接拒绝推送），文件其余内容不动；
9. 全程纯文本搬运：不执行脚本、不改写内容、不判断源好坏；
10. 一轮下来上游没有任何实质变化时，不重写索引、不提交（否则每 6 小时一个 5MB 提交，仓很快膨胀）。

## 当前规模（首次同步 2026-12-27）

| 项 | 数量 |
|---|---|
| 上游仓 | 11 个 |
| 登记文件（json/txt/m3u） | 8274 |
| 已落地正文（≤512KB） | 7989（约 157MB） |
| 只登记不下载（>512KB） | 285 |
| 可当线路的地址 | 509 条 |

## 索引字段

`status`：`active` 正常 / `deleted` 上游已删仍保留 / `oversize` 超过体积上限只登记 / `failed` 从没取到
`kind`：`main` 整份播放器配置（带 sites/lives）/ `list` 地址列表 / `playlist` m3u 直播 / `other` 其他文本 / `html` 网页

## 想加/去掉上游仓

编辑 `upstream.json` 的 `repos` 数组，加一条 `{"repo":"owner/name"}`，推上去就会自动跑。去掉某个仓**不会删掉已镜像的文件**（只会停止跟随更新）。
