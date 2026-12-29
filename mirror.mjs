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
import { createHash } from "node:crypto";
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
  // 依赖文件（配置里 spider/ext/jar/js 引用的规则与引擎）单独一套上限：
  // 配置本体是文本，规则/引擎是"配置能不能跑"的前提，所以上限放宽一点
  DEP_MAX_CODE: 300 * 1024,       // .js/.json/.py 这类规则单文件上限 300KB
  DEP_MAX_JAR: 8 * 1024 * 1024,   // 引擎 jar 单文件上限 8MB
  FIXED_DIR: "fixed",             // 修正版配置（相对路径已换成绝对地址）落地目录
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
  /* 产物落盘统一是"内容变了才写"：一轮什么都没变，就一个字节都不改，也就不会产生提交 */
  const GEN_TOKEN = "@@generated@@";
  const writeIfChanged = async (p, text) => {
    if (existsSync(p)) {
      try { if ((await readFile(p, "utf8")) === text) return false; } catch (_) { /* 写下去 */ }
    }
    await writeFile(p, text, "utf8");
    return true;
  };
  const stableJson = async (p, payload) => {
    let prevGen = "";
    if (existsSync(p)) {
      try { prevGen = (JSON.parse(await readFile(p, "utf8")) || {}).generated || ""; } catch (_) { prevGen = ""; }
    }
    const probe = JSON.stringify({ ...payload, generated: GEN_TOKEN }, null, 1) + "\n";
    if (prevGen) {
      const oldText = await readFile(p, "utf8");
      if (oldText === probe.split(GEN_TOKEN).join(prevGen)) return false;
    }
    return writeIfChanged(p, probe.split(GEN_TOKEN).join(now));
  };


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

  // 阶段二要用：每个仓这轮的完整文件树、默认分支、仓库级原始地址
  const repoTrees = new Map();   // repo -> Map(path -> {sha,size})
  const repoBranch = new Map();  // repo -> branch
  const repoPushed = new Map();  // repo -> 上游最后一次提交时间（用来挑"活的仓"，见流畅版地址列表）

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

    // 记下整棵树（含 js/jar/py），阶段二要用它判断"被引用的文件是否存在、多大、sha 是什么"
    repoBranch.set(repo, branch);
    repoPushed.set(repo, info.pushed_at || "");
    repoTrees.set(repo, new Map(tree.tree.filter((x) => x.type === "blob").map((x) => [x.path, { sha: x.sha, size: x.size || 0 }])));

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
          firstSeen: (old && old.firstSeen) || now,
          lastSeen: (old && old.sha === b.sha && old.lastSeen) || now, // 没变就不刷，保持产物稳定
          upstream: `https://github.com/${repo}/blob/${branch}/${b.path}`,
        });
        stats.oversize++;
        continue;
      }
      if (old && old.sha === b.sha && existsSync(localFile) && old.status !== "deleted") {
        // 未变的不动任何字段（尤其别刷 lastSeen），否则每次同步索引里上万条都要改，5MB 索引每 6 小时一次提交
        items.push({ ...old, size, status: "active" });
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

      // 伪装引擎判定：非文本后缀的文件，只有真是 zip(jar) 或确实是文本才落地，
    // 纯图片/字体不占仓体积（上游大量 .png 其实是 jar，这条就是为了把它们留下）
    const textLikeExt = /\.(js|json|py|txt|m3u|m3u8)$/i.test(d.path);
    if (!textLikeExt) {
      const isZip = buf.length > 4 && buf[0] === 0x50 && buf[1] === 0x4b && buf[2] === 0x03 && buf[3] === 0x04;
      if (isZip) {
        depStats.disguised = (depStats.disguised || 0) + 1;
        console.log("  ✦ 伪装引擎落地：" + d.path + "（" + Math.round(buf.length / 1024) + "KB）");
      } else {
        const head = buf.subarray(0, Math.min(buf.length, 4096));
        let printable = 0;
        for (const b of head) {
          if (b === 9 || b === 10 || b === 13 || (b >= 32 && b <= 126) || b >= 0xc0) printable++;
        }
        const looksText = head.length > 0 && printable / head.length > 0.9;
        if (!looksText) {
          depStats.skipped++;
          console.log("  ⤫ 非引擎内容不落地：" + d.path);
          return;
        }
      }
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
      if (it.role === "dep") continue; // 规则/引擎由依赖阶段管，不按"配置消失"算删除
      if (it.repo !== repo || seen.has(it.key)) continue;
      if (items.some((x) => x.key === it.key)) continue;
      items.push({ ...it, status: "deleted", lastSeen: it.lastSeen || "", note: "上游已删除此文件" });
      stats.deleted++;
    }

    const mine = items.filter((x) => x.repo === repo);
    console.log("  ✓ " + repo + " → 登记 " + mine.length + " 个文件");
  }

  /* ---------- 阶段二：把配置里引用的规则/引擎文件也搬下来 ---------- */
  /*
   * 为什么必须做：上游配置里大量写成 "spider":"./pg.jar"、"ext":"./js/xxx.js" 这种相对路径。
   * 配置搬到本仓以后，相对路径是按"配置文件所在目录"找的，本仓同目录没有那个 jar/js → 404 → 整站不可用。
   * 所以把这些被引用的文件按需搬下来（只搬被引用的，不搬全部 8387 个 js / 964 个 jar），
   * 再把配置里的相对路径改成本仓绝对地址（阶段三），配置才是"搬过来就能跑"的。
   */

  // api 也要管：drpy 系的站点 api 常写成 "./lib/apiv57uukw.js" 这种相对路径，搬过来就 404
  const FIELD_RE = /"(spider|ext|jar|js|api)"\s*:\s*"([^"]{1,400})"/gi;

  /** 拆出"路径部分"和"后面的参数"："./js/a.js;md5;xxx" → ["./js/a.js", ";md5;xxx"]；drpy 的 $$$ 参数同理 */
  function splitRef(v) {
    const si = v.indexOf(";");
    const di = v.indexOf("$$$");
    let cut = -1;
    if (si >= 0) cut = si;
    if (di >= 0 && (cut < 0 || di < cut)) cut = di;
    return cut < 0 ? [v, ""] : [v.slice(0, cut), v.slice(cut)];
  }

  /** 相对路径按配置文件所在目录解析成仓内路径；不是文件引用就返回 null */
  function resolveRef(cfgPath, head) {
    const h = (head || "").trim();
    if (!h || h.includes("://") || h.includes("?")) return null;
    // 不按扩展名白名单：上游常把引擎改名成 .png/.jpg/.bin 绕过 raw 的类型限制。
    // 这里只排除明确与引擎无关的文档/图标类后缀，真图片会在下载后用文件头再筛一次。
    if (!/\.[a-z0-9]{1,8}$/i.test(h)) return null;
    if (/\.(md|markdown|yml|yaml|html|htm|css|map|svg|woff2?|ttf|otf|ico|gif)$/i.test(h)) return null;
    const dir = path.posix.dirname(cfgPath);
    const joined = path.posix.normalize(path.posix.join(dir === "." ? "" : dir, h));
    return joined.replace(/^\/+/, "");
  }

  const depNeeded = new Map();  // "repo\u0000path" -> {repo,path,size,sha,usedBy}
  const cfgRefMap = new Map();  // 配置 key -> 该配置里的引用列表

  for (const it of items) {
    if (it.role === "dep") continue;
    if (it.status !== "active") continue;
    if (it.kind !== "main" && it.kind !== "list") continue;
    const dirName = it.repo.replace("/", "__");
    const fp = path.join(mirrorRoot, dirName, it.path);
    if (!existsSync(fp)) continue;
    let text = "";
    try { text = await readFile(fp, "utf8"); } catch (_) { continue; }
    if (!/"(spider|ext|jar|js)"\s*:/i.test(text)) continue;

    const refs = [];
    for (const m of text.matchAll(FIELD_RE)) {
      const field = m[1].toLowerCase();
      const value = m[2];
      const [head, tail] = splitRef(value);
      const tgt = resolveRef(it.path, head);
      if (!tgt) continue;
      const tree = repoTrees.get(it.repo);
      const t = tree && tree.get(tgt);
      if (!t) continue; // 仓里根本没这个文件 → 不是本地文件引用，原样不动
      const depKey = it.repo + "\u0000" + tgt;
      // spider 字段或非文本后缀 → 一律按引擎上限（伪装引擎 .png/.jpg/.bin 也在此列）
      const textLike = /\.(js|json|py|txt|m3u|m3u8)$/i.test(tgt);
      const limit = (field === "spider" || !textLike) ? CONFIG.DEP_MAX_JAR : CONFIG.DEP_MAX_CODE;
      const localizable = t.size > 0 && t.size <= limit;
      refs.push({ field, value, head, tail, tgt, depKey, localizable, size: t.size });
      if (localizable) {
        const d = depNeeded.get(depKey) || { repo: it.repo, path: tgt, size: t.size, sha: t.sha, usedBy: new Set() };
        d.usedBy.add(it.key);
        depNeeded.set(depKey, d);
      }
    }
    if (refs.length) cfgRefMap.set(it.key, refs);
  }

  // 上一轮的依赖清单，用来做增量（sha 没变、本地文件在 → 不重下）
  const depsPath = path.join(outDir, "deps.json");
  let prevDeps = { items: [] };
  if (existsSync(depsPath)) {
    try { prevDeps = JSON.parse(await readFile(depsPath, "utf8")) || { items: [] }; } catch (_) { prevDeps = { items: [] }; }
  }
  const prevDepMap = new Map((prevDeps.items || []).map((d) => [d.key, d]));

  const depItems = [];
  const depFetch = [];
  for (const [depKey, d] of depNeeded) {
    const dirName = d.repo.replace("/", "__");
    const localFile = path.join(mirrorRoot, dirName, d.path);
    const old = prevDepMap.get(depKey);
    if (old && old.sha === d.sha && existsSync(localFile)) {
      depItems.push({ ...old, usedBy: d.usedBy.size }); // 不刷时间戳，保持产物稳定
      continue;
    }
    depFetch.push(d);
  }

  const depStats = { needed: depNeeded.size, downloaded: 0, unchanged: depItems.length, failed: 0, skipped: 0, masked: 0 };
  const depOk = new Set(depItems.map((d) => d.key));

  if (depFetch.length) console.log("依赖文件：需要下载 " + depFetch.length + " 个（规则/引擎）");

  // 某个仓要取的依赖超过阈值 → 克隆一次再复制，比几千次 API 请求省配额也快
  const depClones = new Map(); // repo -> cloneDir
  const depGroup = new Map();
  for (const d of depFetch) {
    if (!depGroup.has(d.repo)) depGroup.set(d.repo, []);
    depGroup.get(d.repo).push(d);
  }
  for (const [repo, ds] of depGroup) {
    if (ds.length <= CONFIG.CLONE_THRESHOLD) continue;
    const dirName = repo.replace("/", "__");
    const cloneDir = path.join("/tmp", "depclone-" + dirName);
    try {
      await rm(cloneDir, { recursive: true, force: true });
      execFileSync("git", ["clone", "--depth", "1", "--branch", repoBranch.get(repo) || "main", "--single-branch",
        `https://github.com/${repo}.git`, cloneDir], { stdio: "ignore", timeout: 20 * 60 * 1000 });
      depClones.set(repo, cloneDir);
      console.log("  ⇣ " + repo + " 克隆完成，待取依赖 " + ds.length + " 个");
    } catch (e) {
      console.log("  ! " + repo + " 克隆失败，改为逐个下载：" + String(e.message || e).slice(0, 80));
    }
  }

  await pool(depFetch, CONFIG.CONCURRENCY, async (d) => {
    const dirName = d.repo.replace("/", "__");
    const localFile = path.join(mirrorRoot, dirName, d.path);
    let buf = null;
    const cloneDir = depClones.get(d.repo);
    if (cloneDir) {
      const srcFile = path.join(cloneDir, d.path);
      if (existsSync(srcFile)) { try { buf = await readFile(srcFile); } catch (_) { buf = null; } }
    }
    if (!buf) buf = await fetchBlob(d.repo, d.sha);
    if (!buf) {
      depStats.failed++;
      // 取不到就沿用上次内容（如果有），没有就让配置指向上游原文
      if (existsSync(localFile)) {
        depOk.add(d.repo + "\u0000" + d.path); // 本地有旧版本 → 仍然算可用，配置继续指本仓
        depItems.push({
          key: d.repo + "\u0000" + d.path, repo: d.repo, path: d.path, size: d.size, sha: "",
          usedBy: d.usedBy.size, status: "failed", note: "本轮未取到，沿用上次内容", lastSeen: now,
        });
      }
      return;
    }
    const clean = sanitize(buf);
    if (clean.hit) { depStats.masked++; console.log("  ⚠ 脱敏(规则)：" + d.path); }
    buf = clean.buf;
    await mkdir(path.dirname(localFile), { recursive: true });
    await writeFile(localFile, buf);
    depStats.downloaded++;
    const depKey = d.repo + "\u0000" + d.path;
    depOk.add(depKey);
    depItems.push({
      key: depKey, repo: d.repo, path: d.path, size: buf.length, sha: d.sha,
      usedBy: d.usedBy.size, status: "active", lastSeen: now,
    });
  });

  for (const dir of depClones.values()) await rm(dir, { recursive: true, force: true });

  // 依赖也进索引（role=dep，不参与地址列表），这样"仓里到底有什么"一目了然
  for (const d of depItems) {
    const dirName = d.repo.replace("/", "__");
    if (items.some((x) => x.key === d.repo + "/" + d.path && x.role !== "dep")) continue; // 同一份文件已作为配置登记
    items.push({
      key: d.repo + "/" + d.path, repo: d.repo, path: d.path, role: "dep",
      url: `https://raw.githubusercontent.com/nzsm/mir/main/${CONFIG.MIRROR_DIR}/${dirName}/${encodeURI(d.path)}`,
      name: shortRepo(d.repo) + " · " + baseName(d.path) + "（规则/引擎）",
      size: d.size, sha: d.sha, kind: "dep", status: d.status === "failed" ? "failed" : "active",
      local: true, usedBy: d.usedBy, lastSeen: d.lastSeen,
      upstream: `https://github.com/${d.repo}/blob/${repoBranch.get(d.repo) || "main"}/${d.path}`,
    });
  }

  /* ---------- 阶段 2.5：把挂在别人服务器上的引擎也搬进本仓 ---------- */
  /*
   * 上游大量配置的 spider 直接写外链（agit.ai / gitee / github / gh-proxy 套娃…）。
   * 这类写法上游一删、代理一失效，整份配置的引擎就没了——那就不叫"归自己"。
   * 这里把两类外链搬进本仓：
   *   1) spider 字段里的外链引擎：全搬（一份配置能不能跑就看它）
   *   2) ext/jar/js 里的外链规则：被引用 ≥ ENGINE_REF_MIN 次的才搬（剩下的只死一个站，不值得占体积）
   * 按"内容 md5"存成一份，多个 URL 同一份内容只落一份盘。
   */
  const ENGINE_REF_MIN = 10;
  const ENGINE_MAX_BYTES = 6 * 1024 * 1024;
  const ENGINE_BUDGET = 300 * 1024 * 1024;   // 这一阶段最多占多少体积，超了按引用次数从高到低截断
  const engineDir = path.join(mirrorRoot, "_engines");

  /** 去掉中转前缀、github blob→raw、去 query，让同一个引擎的不同写法归一 */
  function normEngineUrl(u) {
    let s = (u || "").trim();
    for (let i = 0; i < 3; i++) {
      const p = s.indexOf("://");
      if (p < 0) break;
      const inner = s.indexOf("http", p + 3);
      if (inner <= 0) break;
      if (!/^https?:\/\/[^/]+\/$/i.test(s.slice(0, inner))) break;
      s = s.slice(inner);
    }
    s = s.replace(/^https?:\/\/github\.com\/([^/]+)\/([^/]+)\/(blob|raw)\//i,
      "https://raw.githubusercontent.com/$1/$2/");
    s = s.split("?")[0];
    if (s.startsWith("raw.githubusercontent.com/")) s = "https://" + s;
    return s;
  }

  const engineNeed = new Map(); // 归一 URL -> {count, spider}
  for (const it of items) {
    if (it.role === "dep" || it.status !== "active") continue;
    if (it.kind !== "main" && it.kind !== "list") continue;
    const fp = path.join(mirrorRoot, it.repo.replace("/", "__"), it.path);
    if (!existsSync(fp)) continue;
    let text = "";
    try { text = await readFile(fp, "utf8"); } catch (_) { continue; }
    const sm = text.match(/"spider"\s*:\s*"([^"]{0,600})"/i);
    if (sm) {
      const u = sm[1].split(";")[0].trim();
      if (/^https?:\/\//i.test(u) && !u.includes("/main/mirror/")) {
        const n = normEngineUrl(u);
        const e = engineNeed.get(n) || { count: 0, spider: false };
        e.count++; e.spider = true;
        engineNeed.set(n, e);
      }
    }
    for (const m of text.matchAll(/"(?:ext|jar|js)"\s*:\s*"([^"]{1,600})"/gi)) {
      const u = m[1].split(";")[0].split("$$$")[0].trim();
      if (!/^https?:\/\//i.test(u) || u.includes("/main/mirror/")) continue;
      if (!/\.(jar|js|py)$/i.test(u.split("?")[0])) continue;
      const n = normEngineUrl(u);
      const e = engineNeed.get(n) || { count: 0, spider: false };
      e.count++;
      engineNeed.set(n, e);
    }
  }

  const wantEngines = [...engineNeed].filter(([, e]) => e.spider || e.count >= ENGINE_REF_MIN)
    .sort((a, b) => (b[1].spider - a[1].spider) || (b[1].count - a[1].count));

  const enginesPath = path.join(outDir, "engines.json");
  let prevEng = { items: [] };
  if (existsSync(enginesPath)) {
    try { prevEng = JSON.parse(await readFile(enginesPath, "utf8")) || { items: [] }; } catch (_) { prevEng = { items: [] }; }
  }
  const prevEngMap = new Map((prevEng.items || []).map((e) => [e.src, e]));

  const engItems = [];
  const engTodo = [];
  for (const [n, meta] of wantEngines) {
    const old = prevEngMap.get(n);
    if (old && old.file && existsSync(path.join(mirrorRoot, old.file))) {
      engItems.push({ ...old, count: meta.count, spider: meta.spider });
    } else {
      engTodo.push([n, meta]);
    }
  }

  const engStats = { want: wantEngines.length, have: engItems.length, fetched: 0, failed: 0, bytes: 0 };
  let budget = ENGINE_BUDGET;
  const byHash = new Map();  // 内容 md5 -> 已存在文件，用来去重

  for (const e of engItems) {
    const h = (e.file || "").split("/").pop().split(".")[0];
    if (h) byHash.set(h, e.file);
  }

  if (engTodo.length) console.log("外链引擎：需要搬 " + engTodo.length + " 个（其余 " + engItems.length + " 个已在仓里）");

  await pool(engTodo, CONFIG.CONCURRENCY, async ([n, meta]) => {
    if (budget <= 0) { engStats.failed++; return; }
    let buf = null;
    try {
      const res = await fetch(n, { headers: { "user-agent": HEADERS["user-agent"], accept: "*/*" } });
      if (res.ok) {
        const len = Number(res.headers.get("content-length") || 0);
        if (len && len > ENGINE_MAX_BYTES) { engStats.failed++; return; }
        buf = Buffer.from(await res.arrayBuffer());
      }
    } catch (_) { buf = null; }
    if (!buf || !buf.length || buf.length > ENGINE_MAX_BYTES) { engStats.failed++; return; }
    const hash = createHash("md5").update(buf).digest("hex");
    const extM = n.match(/\.(jar|js|py)$/i);
    const ext = extM ? extM[1].toLowerCase() : "bin";
    let rel = path.join("_engines", hash + "." + ext);
    if (!byHash.has(hash)) {
      const dest = path.join(mirrorRoot, rel);
      await mkdir(path.dirname(dest), { recursive: true });
      const clean = sanitize(buf);
      await writeFile(dest, clean.buf);
      byHash.set(hash, rel.replace(/\\/g, "/"));
      engStats.fetched++;
      engStats.bytes += buf.length;
      budget -= buf.length;
    } else {
      rel = byHash.get(hash);
    }
    engItems.push({
      src: n, file: rel.replace(/\\/g, "/"), md5: hash,
      count: meta.count, spider: meta.spider, lastSeen: now,
    });
  });

  const engineLocal = new Map(); // 归一 URL -> 本仓地址
  for (const e of engItems) {
    engineLocal.set(e.src, `${CONFIG.RAW}/nzsm/mir/main/${CONFIG.MIRROR_DIR}/${e.file}`);
  }
  const engMd5 = new Map(); // 本仓地址 -> 内容 md5
  for (const e of engItems) engMd5.set(e.file, e.md5);

  await stableJson(enginesPath, {
    generated: "",
    note: "上游配置里指向外链的引擎/高频规则，已搬进本仓；src 是归一后的原始地址",
    items: engItems.sort((a, b) => (a.src < b.src ? -1 : 1)),
  });

  console.log("外链引擎：目标 " + engStats.want + " 个，本轮新搬 " + engStats.fetched +
    " 个（" + (engStats.bytes / 1048576).toFixed(1) + "MB），失败 " + engStats.failed);

  /* ---------- 阶段三：生成修正版配置（相对路径 + 外链引擎 → 本仓绝对地址） ---------- */

  const fixedRoot = path.join(root, CONFIG.FIXED_DIR);
  await mkdir(fixedRoot, { recursive: true });
  const fixedMap = new Map();
  let fixedNew = 0, md5Fixed = 0, linkFixed = 0;

  const md5Cache = new Map();
  async function md5OfFile(relFromMirror) {
    if (md5Cache.has(relFromMirror)) return md5Cache.get(relFromMirror);
    let v = "";
    try {
      v = createHash("md5").update(await readFile(path.join(mirrorRoot, relFromMirror))).digest("hex");
    } catch (_) { v = ""; }
    md5Cache.set(relFromMirror, v);
    return v;
  }

  // 配置里所有需要的 md5 先算好（replace 回调里不能 await）
  for (const [cfgKey, refs] of cfgRefMap) {
    const cfg = items.find((x) => x.key === cfgKey && x.role !== "dep");
    if (!cfg) continue;
    for (const r of refs) {
      r.repo = cfg.repo;
      if (!/;md5;[0-9a-fA-F]{32}/i.test(r.tail)) continue;
      if (!r.localizable) continue;
      if (!depOk.has(cfg.repo + "\u0000" + r.tgt)) continue;
      await md5OfFile(path.join(cfg.repo.replace("/", "__"), r.tgt));
    }
  }

  for (const cfg of items) {
    if (cfg.role === "dep" || cfg.status !== "active") continue;
    if (cfg.kind !== "main" && cfg.kind !== "list") continue;
    const dirName = cfg.repo.replace("/", "__");
    const src = path.join(mirrorRoot, dirName, cfg.path);
    if (!existsSync(src)) continue;
    let text = "";
    try { text = await readFile(src, "utf8"); } catch (_) { continue; }

    const refs = cfgRefMap.get(cfg.key) || [];
    let hits = 0;
    const out = text.replace(FIELD_RE, (whole, field, value) => {
      const [head, tail] = splitRef(value);

      // 1) 相对路径 → 本仓落地文件 / 上游原文
      const tgt = resolveRef(cfg.path, head);
      if (tgt) {
        const ref = refs.find((r) => r.tgt === tgt);
        if (ref) {
          const depKey = cfg.repo + "\u0000" + tgt;
          const useLocal = ref.localizable && depOk.has(depKey);
          const abs = useLocal
            ? `${CONFIG.RAW}/nzsm/mir/main/${CONFIG.MIRROR_DIR}/${dirName}/${encodeURI(tgt)}`
            : `${CONFIG.RAW}/${cfg.repo}/${repoBranch.get(cfg.repo) || "main"}/${encodeURI(tgt)}`;
          let tailOut = tail;
          const mm = tail.match(/;md5;([0-9a-fA-F]{32})/i);
          const realMd5 = useLocal ? md5Cache.get(path.join(dirName, tgt)) : "";
          if (mm && realMd5 && realMd5.toLowerCase() !== mm[1].toLowerCase()) {
            tailOut = tail.replace(mm[0], ";md5;" + realMd5);
            md5Fixed++;
          }
          hits++;
          return `"${field}":"${abs}${tailOut}"`;
        }
      }

      // 2) 外链引擎 → 本仓已搬下来的那份
      if (/^https?:\/\//i.test(head) && !head.includes("/main/mirror/")) {
        const eurl = engineLocal.get(normEngineUrl(head));
        if (eurl) {
          linkFixed++;
          let tailOut = tail;
          const mm = tail.match(/;md5;([0-9a-fA-F]{32})/i);
          const fileRel = eurl.split("/main/mirror/")[1];
          const realMd5 = engMd5.get(fileRel) || "";
          if (mm && realMd5 && realMd5.toLowerCase() !== mm[1].toLowerCase()) {
            tailOut = tail.replace(mm[0], ";md5;" + realMd5);
            md5Fixed++;
          }
          return `"${field}":"${eurl}${tailOut}"`;
        }
      }

      return whole;
    });

    const dest = path.join(fixedRoot, dirName, cfg.path);
    await mkdir(path.dirname(dest), { recursive: true });
    const finalText = hits ? out : text;  // 一个引用都没有：修正版就是原文，照样落一份，让上层只认 fixed
    let same = false;
    if (existsSync(dest)) {
      try { same = (await readFile(dest, "utf8")) === finalText; } catch (_) { same = false; }
    }
    if (!same) { await writeFile(dest, finalText, "utf8"); fixedNew++; }
    fixedMap.set(cfg.key, `${CONFIG.RAW}/nzsm/mir/main/${CONFIG.FIXED_DIR}/${dirName}/${encodeURI(cfg.path)}`);
  }

  /* ---------- 生成索引与地址列表 ---------- */

  items.sort((a, b) => (a.repo + a.path).localeCompare(b.repo + b.path, "zh"));
  stats.files = items.length;
  stats.deps = depStats.needed;
  stats.depsOk = depOk.size;
  stats.fixed = fixedMap.size;

  const stableStats = {
    repos: stats.repos,
    files: stats.files,
    oversize: stats.oversize,
    deleted: stats.deleted,
    deps: stats.deps,
    depsOk: stats.depsOk,
    fixed: stats.fixed,
  };
  const indexPayload = { generated: "", max_bytes: maxBytes, stats: stableStats, items };
  const wroteIndex = await stableJson(indexPath, indexPayload);

  const wroteDeps = await stableJson(depsPath, {
    generated: "",
    limits: { code: CONFIG.DEP_MAX_CODE, jar: CONFIG.DEP_MAX_JAR },
    items: depItems.sort((a, b) => (a.key < b.key ? -1 : 1)),
  });

  // 能当线路用的：整份配置(main) / 地址列表(list) / m3u 直播(playlist)；规则/引擎不算线路
  const usable = items.filter((it) =>
    it.role !== "dep" &&
    (it.status === "active" || it.status === "deleted") &&
    (it.kind === "main" || it.kind === "list" || it.kind === "playlist")
  );

  // 有修正版的就用修正版（相对路径已绝对化，填进播放器直接能跑），没有的用原文
  const urls = usable.map((it) => {
    const f = fixedMap.get(it.key);
    return {
      name: it.name + (it.status === "deleted" ? "（删除项）" : ""),
      url: f || it.url,
      ...(f ? { raw_url: it.url } : {}),
    };
  });

  const wroteUrls = await writeIfChanged(path.join(outDir, "urls.json"), JSON.stringify({ urls, failed: [] }, null, 2) + "\n");
  await writeIfChanged(path.join(outDir, "urls.txt"), urls.map((x) => x.url).join("\n") + "\n");

  /*
   * 流畅版地址列表：主流只吃"近 90 天上游还在提交"的仓。
   * 理由：停更一年多的仓，配置里的站点域名基本都死了，播放器加载要靠一个个超时熬过去——不是配置写坏了，是站没了。
   * 全量列表照旧保留在 urls.json，一个都没删。
   */
  const ALIVE_DAYS = 90;
  const aliveCut = Date.now() - ALIVE_DAYS * 24 * 3600 * 1000;
  const aliveRepos = new Set([...repoPushed].filter(([, t]) => t && Date.parse(t) > aliveCut).map(([r]) => r));
  const activeUrls = urls.filter((x) => {
    const it = usable.find((u) => (fixedMap.get(u.key) || u.url) === x.url);
    return it ? aliveRepos.has(it.repo) : false;
  });
  await writeIfChanged(path.join(outDir, "urls_active.json"), JSON.stringify({
    note: "只含近 " + ALIVE_DAYS + " 天上游仍有提交的仓（" + [...aliveRepos].join(", ") + "）；全量见 urls.json",
    urls: activeUrls, failed: [],
  }, null, 2) + "\n");
  await writeIfChanged(path.join(outDir, "urls_active.txt"), activeUrls.map((x) => x.url).join("\n") + "\n");

  const deleted = items.filter((it) => it.status === "deleted" && it.role !== "dep").map((it) => ({
    name: it.name + "（删除项）", repo: it.repo, path: it.path,
    url: fixedMap.get(it.key) || it.url,
    lastSeen: it.lastSeen, note: it.note || "",
  }));
  await writeIfChanged(path.join(outDir, "deleted.json"), JSON.stringify({ count: deleted.length, items: deleted }, null, 2) + "\n");

  if (!wroteIndex && !wroteDeps && !wroteUrls && fixedNew === 0) {
    console.log("上游没有新变化，索引与地址列表保持原样，不提交。");
  }

  console.log("完成：登记 " + items.length + " 个文件；新下载 " + stats.downloaded +
    "，未变 " + stats.unchanged + "，超大只登记 " + stats.oversize +
    "，取不到 " + stats.failed + "，删除项 " + stats.deleted + "，脱敏 " + stats.masked);
  console.log("依赖：需要 " + depStats.needed + " 个，就位 " + depOk.size +
    "，本轮下载 " + depStats.downloaded + "，失败 " + depStats.failed);
  console.log("修正版配置：" + fixedMap.size + " 份，本轮新写 " + fixedNew + "，md5 纠正 " + md5Fixed + " 处 → " + CONFIG.FIXED_DIR + "/");
  console.log("地址列表：" + urls.length + " 条 → " + CONFIG.OUT_DIR + "/urls.json；活仓版 " +
    activeUrls.length + " 条（" + aliveRepos.size + " 个仓）→ " + CONFIG.OUT_DIR + "/urls_active.json");
}

main().catch((e) => {
  console.error("运行失败：" + (e && e.message ? e.message : e));
  process.exit(1);
});
