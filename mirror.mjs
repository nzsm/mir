/**
 * 上游配置镜像池 —— 把 upstream.json 里列的仓的配置，同步到自己仓里
 *
 * 规则（对应需求）：
 *  1. 上游更新 → 这里跟着更新（按 blob sha 比对，只下变化的文件，不重复下全量）
 *  2. 上游删文件/删库 → 这里**不删**，文件原样留着，状态标 deleted，名字后缀「（删除项）」
 *  3. 单文件超过 max_bytes（默认 512KB）→ 只登记地址和大小，不下载正文（仓会被撑爆）
 *  4. 只做文本搬运，不执行任何脚本，不改写内容，不筛选源
 *
 * 产物：
 *  mirror/<owner>__<repo>/<原路径>   镜像正文（git 里真实存在，可直接用 raw 地址）
 *  dist/index.json                  全量索引：每个文件一行（含已删除项、超大项）
 *  dist/urls.json                   {urls:[{name,url}], failed:[]} 给播放器/云仓吃
 *  dist/urls.txt                    同上，纯链接
 *  dist/deleted.json                被上游删掉、但这里保留着的清单
 *
 * 零依赖，Node 20+ 直接跑。
 */

import { mkdir, writeFile, readFile, rm, readdir, stat } from "node:fs/promises";
import { existsSync } from "node:fs";
import { openSync, readSync, closeSync } from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";

/* ============================== 配置 ============================== */
const CONFIG = {
  UPSTREAM_FILE: "upstream.json", // 上游仓列表
  MIRROR_DIR: "mirror",           // 正文落地目录
  OUT_DIR: "dist",                // 索引与地址列表
  DEFAULT_MAX_BYTES: 512 * 1024,  // 单文件上限，超了只登记不下载
  CLONE_THRESHOLD: 40,            // 某个仓需要下的文件超过这个数，就先 git clone 再复制（省请求、快）
  CONCURRENCY: 6,                 // 下载并发
  API: "https://api.github.com",
  RAW: "https://raw.githubusercontent.com",
};

const TOKEN = process.env.MIR_TOKEN || process.env.GITHUB_TOKEN || "";
const EXT_OK = /\.(json|txt|m3u|m3u8)$/i; // 只搬配置/源列表这类文本，jar/apk/图片不搬
const HEADERS = {
  accept: "application/vnd.github+json",
  "user-agent": "UpstreamMirror/1.0",
  ...(TOKEN ? { authorization: "Bearer " + TOKEN } : {}),
};

/* ============================== 小工具 ============================== */

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** 调 GitHub REST API，失败返回 null（限流/404/网络都算失败，不抛） */
async function api(p, tries = 2) {
  for (let i = 0; i < tries; i++) {
    try {
      const res = await fetch(CONFIG.API + p, { headers: HEADERS });
      if (res.status === 403 || res.status === 429) { await sleep(2000 * (i + 1)); continue; }
      if (res.status === 404) return null;
      if (!res.ok) { if (i + 1 < tries) await sleep(800); continue; }
      return await res.json();
    } catch (_) {
      if (i + 1 < tries) await sleep(800);
    }
  }
  return null;
}

/** 取一个 blob 的原始内容：先走 API（带 token 稳），失败再走 raw（带时间戳绕缓存） */
async function fetchBlob(repo, sha) {
  for (let i = 0; i < 3; i++) {
    try {
      const res = await fetch(`${CONFIG.API}/repos/${repo}/git/blobs/${sha}`, {
        headers: { ...HEADERS, accept: "application/vnd.github.raw" },
      });
      if (res.ok) return Buffer.from(await res.arrayBuffer());
      if (res.status === 404) return null;
    } catch (_) { /* 换 raw */ }
    try {
      const u = `${CONFIG.RAW}/${repo}/${sha}`; // 用 sha 当 ref 也能取到
      const res = await fetch(u + "?t=" + Date.now(), { headers: { "user-agent": HEADERS["user-agent"] } });
      if (res.ok) return Buffer.from(await res.arrayBuffer());
    } catch (_) { /* 下一轮 */ }
    await sleep(700 * (i + 1));
  }
  return null;
}

/**
 * 脱敏：上游配置里偶尔夹带别人的 Token/密钥，直接搬到公开仓会被 GitHub 密钥扫描拦死。
 * 只把"令牌本身"替换成占位符，文件其余内容一个字节都不动。
 */
const SECRET_PATTERNS = [
  /\bgh[pousr]_[A-Za-z0-9]{30,}\b/g,          // GitHub 各类 token
  /\bgithub_pat_[A-Za-z0-9_]{20,}\b/g,        // GitHub 细粒度 token
  /\bAKIA[0-9A-Z]{16}\b/g,                    // AWS
  /\bsk-[A-Za-z0-9]{32,}\b/g,                 // OpenAI 风格
];
const SECRET_MASK = "***已脱敏***";

/** 返回 {buf, hit}：hit=true 表示这个文件里有令牌被屏蔽过 */
function sanitize(buf) {
  if (!buf || buf.length > 4 * 1024 * 1024) return { buf, hit: false };
  let t = buf.toString("utf8");
  const before = t;
  for (const re of SECRET_PATTERNS) t = t.replace(re, SECRET_MASK);
  if (t === before) return { buf, hit: false };
  return { buf: Buffer.from(t, "utf8"), hit: true };
}

/** 读文件前 64KB，用来判断这份配置是什么类型（只看结构，不判断好坏） */
function sniffKind(file) {
  try {
    const fd = openSync(file, "r");
    const buf = Buffer.alloc(65536);
    const n = readSync(fd, buf, 0, 65536, 0);
    closeSync(fd);
    const t = buf.subarray(0, n).toString("utf8");
    if (t[0] === "<") return "html";               // 网页，不是配置
    if (/"sites"\s*:/.test(t) || /"lives"\s*:/.test(t)) return "main";    // 整份播放器配置
    if (/"urls"\s*:/.test(t)) return "list";       // 地址列表（多仓）
    if (/^\s*#EXTM3U/i.test(t)) return "playlist"; // m3u 直播源
    return "other";
  } catch (_) {
    return "other";
  }
}

/** 并发跑任务，最多 n 个同时 */
async function pool(items, n, fn) {
  const out = [];
  let i = 0;
  const workers = Array.from({ length: Math.min(n, items.length) }, async () => {
    while (i < items.length) {
      const idx = i++;
      out[idx] = await fn(items[idx], idx);
    }
  });
  await Promise.all(workers);
  return out;
}

/** 仓名 → 短名（播放器里显示用） */
function shortRepo(repo) {
  const parts = repo.split("/");
  return parts[parts.length - 1];
}

/** 文件名 → 去掉扩展名的短名 */
function baseName(p) {
  const b = p.split("/").pop() || p;
  return b.replace(/\.[^.]+$/, "") || b;
}

/* ============================== 主流程 ============================== */

async function main() {
  const root = process.cwd();
  const cfgRaw = await readFile(path.join(root, CONFIG.UPSTREAM_FILE), "utf8");
  const cfg = JSON.parse(cfgRaw);
  const maxBytes = Number(cfg.max_bytes || CONFIG.DEFAULT_MAX_BYTES);
  const repos = (cfg.repos || []).filter((x) => x && x.repo);

  if (!repos.length) {
    throw new Error("upstream.json 里没有仓");
  }

  const mirrorRoot = path.join(root, CONFIG.MIRROR_DIR);
  const outDir = path.join(root, CONFIG.OUT_DIR);
  await mkdir(mirrorRoot, { recursive: true });
  await mkdir(outDir, { recursive: true });

  // 读上一轮的索引：key = "repo/path"
  const indexPath = path.join(outDir, "index.json");
  let prev = { items: [] };
  if (existsSync(indexPath)) {
    try { prev = JSON.parse(await readFile(indexPath, "utf8")) || { items: [] }; } catch (_) { prev = { items: [] }; }
  }
  const prevMap = new Map((prev.items || []).map((it) => [it.key, it]));

  const now = new Date().toISOString().replace(/\.\d+Z$/, "Z");
  const items = [];
  const stats = { repos: repos.length, files: 0, downloaded: 0, unchanged: 0, oversize: 0, failed: 0, deleted: 0, masked: 0 };

  console.log("开始同步 " + repos.length + " 个上游仓，单文件上限 " + Math.round(maxBytes / 1024) + "KB");

  for (const entry of repos) {
    const repo = entry.repo;
    const dirName = repo.replace("/", "__");
    const destDir = path.join(mirrorRoot, dirName);
    const info = await api("/repos/" + repo);

    if (!info) {
      // 仓打不开（删了 / 改名 / 私有）：这个仓以前的文件全部保留下载，标记成删除项
      const older = (prev.items || []).filter((it) => it.repo === repo);
      for (const it of older) {
        items.push({ ...it, status: "deleted", lastSeen: it.lastSeen || "", note: "上游仓已不可访问" });
        stats.deleted++;
      }
      console.log("  ✗ " + repo + " → 仓不可访问，保留已有 " + older.length + " 条并标删除项");
      continue;
    }

    const branch = entry.branch || info.default_branch || "main";
    const tree = await api(`/repos/${repo}/git/trees/${branch}?recursive=1`);
    if (!tree || !Array.isArray(tree.tree)) {
      const older = (prev.items || []).filter((it) => it.repo === repo);
      for (const it of older) {
        items.push({ ...it, status: "deleted", lastSeen: it.lastSeen || "", note: "读不到文件树" });
        stats.deleted++;
      }
      console.log("  ✗ " + repo + " → 读不到文件树，保留已有 " + older.length + " 条");
      continue;
    }

    const blobs = tree.tree.filter((x) => x.type === "blob" && EXT_OK.test(x.path));
    const seen = new Set();

    // 先决定哪些要下载：新文件、sha 变了、或者本地文件丢了
    const toFetch = [];
    for (const b of blobs) {
      const key = repo + "/" + b.path;
      seen.add(key);
      const old = prevMap.get(key);
      const localFile = path.join(destDir, b.path);
      const size = b.size || 0;

      if (size > maxBytes) {
        // 超大：只登记，不下载正文
        items.push({
          // 正文没下载，地址就给上游原文，别指向自己仓的空路径
          key, repo, path: b.path,
          url: `https://raw.githubusercontent.com/${repo}/${branch}/${encodeURI(b.path)}`,
          name: shortRepo(repo) + " · " + baseName(b.path),
          size, sha: b.sha, kind: old ? old.kind : "other", status: "oversize", local: false,
          firstSeen: (old && old.firstSeen) || now, lastSeen: now,
          upstream: `https://github.com/${repo}/blob/${branch}/${b.path}`,
        });
        stats.oversize++;
        continue;
      }
      if (old && old.sha === b.sha && existsSync(localFile) && old.status !== "deleted") {
        items.push({ ...old, size, lastSeen: now, status: "active" });
        stats.unchanged++;
        continue;
      }
      toFetch.push(b);
    }

    // 需要下载的太多就走 git clone 一次性拿（省 API 配额、快）；少就直接下
    let cloneDir = "";
    if (toFetch.length > CONFIG.CLONE_THRESHOLD) {
      cloneDir = path.join("/tmp", "mirclone-" + dirName);
      try {
        await rm(cloneDir, { recursive: true, force: true });
        execFileSync("git", ["clone", "--depth", "1", "--branch", branch, "--single-branch",
          `https://github.com/${repo}.git`, cloneDir], { stdio: "ignore", timeout: 15 * 60 * 1000 });
        console.log("  ⇣ " + repo + " 克隆完成，待取 " + toFetch.length + " 个文件");
      } catch (e) {
        console.log("  ! " + repo + " 克隆失败，改为逐个下载：" + String(e.message || e).slice(0, 80));
        cloneDir = "";
      }
    }

    await pool(toFetch, CONFIG.CONCURRENCY, async (b) => {
      const key = repo + "/" + b.path;
      const old = prevMap.get(key);
      const localFile = path.join(destDir, b.path);
      let buf = null;

      if (cloneDir) {
        const src = path.join(cloneDir, b.path);
        if (existsSync(src)) { try { buf = await readFile(src); } catch (_) { buf = null; } }
      }
      if (!buf) buf = await fetchBlob(repo, b.sha);

      if (!buf) {
        // 这个文件这轮没拿到：如果以前有，就继续用旧的（不缩水）；否则记失败
        stats.failed++;
        if (old && existsSync(localFile)) {
          items.push({ ...old, lastSeen: old.lastSeen, status: "active", note: "本轮未取到，沿用上次内容" });
        } else {
          items.push({
            key, repo, path: b.path, url: `https://raw.githubusercontent.com/nzsm/mir/main/${CONFIG.MIRROR_DIR}/${dirName}/${encodeURI(b.path)}`,
            name: shortRepo(repo) + " · " + baseName(b.path), size: b.size || 0, sha: b.sha,
            kind: "other", status: "failed", firstSeen: now, lastSeen: now,
            upstream: `https://github.com/${repo}/blob/${branch}/${b.path}`,
          });
        }
        return;
      }

      const clean = sanitize(buf);
      if (clean.hit) { stats.masked++; console.log("  ⚠ 脱敏：" + b.path); }
      buf = clean.buf;
      await mkdir(path.dirname(localFile), { recursive: true });
      await writeFile(localFile, buf);
      stats.downloaded++;
      items.push({
        key, repo, path: b.path,
        url: `https://raw.githubusercontent.com/nzsm/mir/main/${CONFIG.MIRROR_DIR}/${dirName}/${encodeURI(b.path)}`,
        name: shortRepo(repo) + " · " + baseName(b.path),
        size: buf.length, sha: b.sha, kind: sniffKind(localFile),
        status: "active",
        firstSeen: (old && old.firstSeen) || now, lastSeen: now,
        upstream: `https://github.com/${repo}/blob/${branch}/${b.path}`,
      });
    });

    if (cloneDir) await rm(cloneDir, { recursive: true, force: true });

    // 上游这轮没有、但以前有的文件：不删，标删除项
    for (const it of (prev.items || [])) {
      if (it.repo !== repo || seen.has(it.key)) continue;
      if (items.some((x) => x.key === it.key)) continue;
      items.push({ ...it, status: "deleted", lastSeen: it.lastSeen || "", note: "上游已删除此文件" });
      stats.deleted++;
    }

    const mine = items.filter((x) => x.repo === repo);
    console.log("  ✓ " + repo + " → 登记 " + mine.length + " 个文件");
  }

  /* ---------- 生成索引与地址列表 ---------- */

  items.sort((a, b) => (a.repo + a.path).localeCompare(b.repo + b.path, "zh"));
  stats.files = items.length;

  // 没有任何实质变化时，不重写索引/地址列表——否则每 6 小时提交一次 5MB 索引，仓很快就膨胀
  const changed = stats.downloaded > 0 || stats.deleted > 0 || stats.masked > 0 ||
    items.some((it) => !prevMap.has(it.key));
  if (!changed && existsSync(indexPath)) {
    console.log("上游没有新变化，索引与地址列表保持原样，不提交。");
    return;
  }

  const indexPayload = {
    generated: now,
    max_bytes: maxBytes,
    stats,
    items,
  };
  await writeFile(path.join(outDir, "index.json"), JSON.stringify(indexPayload, null, 1) + "\n", "utf8");

  // 能当线路用的：整份配置(main) / 地址列表(list) / m3u 直播(playlist)
  const usable = items.filter((it) =>
    (it.status === "active" || it.status === "deleted") &&
    (it.kind === "main" || it.kind === "list" || it.kind === "playlist")
  );

  const urls = usable.map((it) => ({
    name: it.name + (it.status === "deleted" ? "（删除项）" : ""),
    url: it.url,
  }));

  await writeFile(path.join(outDir, "urls.json"), JSON.stringify({ urls, failed: [] }, null, 2) + "\n", "utf8");
  await writeFile(path.join(outDir, "urls.txt"), urls.map((x) => x.url).join("\n") + "\n", "utf8");

  const deleted = items.filter((it) => it.status === "deleted").map((it) => ({
    name: it.name + "（删除项）", repo: it.repo, path: it.path, url: it.url,
    lastSeen: it.lastSeen, note: it.note || "",
  }));
  await writeFile(path.join(outDir, "deleted.json"), JSON.stringify({ count: deleted.length, items: deleted }, null, 2) + "\n", "utf8");

  console.log("完成：登记 " + items.length + " 个文件；新下载 " + stats.downloaded +
    "，未变 " + stats.unchanged + "，超大只登记 " + stats.oversize +
    "，取不到 " + stats.failed + "，删除项 " + stats.deleted + "，脱敏 " + stats.masked);
  console.log("地址列表：" + urls.length + " 条 → " + CONFIG.OUT_DIR + "/urls.json");
}

main().catch((e) => {
  console.error("运行失败：" + (e && e.message ? e.message : e));
  process.exit(1);
});
