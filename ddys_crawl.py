#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ddys.io (低端影视) 播放源采集器
--------------------------------
抓取列表页 -> 详情页 -> 从 switchSource(...) 里取出所有 m3u8 播放源与选集
输出:
  data/ddys.json      结构化数据
  m3u/<slug>.m3u      每个影视一个播放列表
  m3u/all.m3u         全部剧集合集

用法:
  python ddys_crawl.py --type movie --pages 1-3
  python ddys_crawl.py --type all --pages 1-259 --workers 4
  python ddys_crawl.py --url https://ddys.io/movie/xxx
"""
import argparse, json, os, re, sys, time, html, random
import urllib.request, urllib.parse, urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

BASE = "https://ddys.io"
TYPES = ["movie", "series", "variety", "anime"]

# switchSource(84277, 'https://.../index.m3u8', 'm3u8')
RE_SWITCH = re.compile(r"switchSource\(\s*\d+\s*,\s*'((?:[^'\\]|\\.)*)'\s*,\s*'([^']*)'\s*\)")
RE_TITLE = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S)
RE_LINK = re.compile(r'href="(/(?:movie|series|variety|anime)/[^"#?]+)"')
RE_OGTITLE = re.compile(r'<meta[^>]+property="og:title"[^>]+content="([^"]*)"')

def build_opener(proxy=None):
    handlers = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    return urllib.request.build_opener(*handlers)

def fetch(opener, url, retries=3, timeout=25):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA,
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Referer": BASE + "/",
            })
            with opener.open(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "ignore")
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 403, 503):
                time.sleep(2 + i * 3 + random.random())
                continue
            raise
        except Exception as e:
            last = e
            time.sleep(1 + i * 2)
    raise last

def parse_list(page_html):
    """列表页 -> [(slug_path, title)]"""
    out, seen = [], set()
    # 标题和链接成对出现: <a href="/movie/slug">标题</a>
    for m in re.finditer(r'<a[^>]+href="(/(?:movie|series|variety|anime)/[^"#?]+)"[^>]*>(.*?)</a>', page_html, re.S):
        path, inner = m.group(1), m.group(2)
        if path in seen:
            continue
        t = re.sub(r"<[^>]+>", "", inner).strip()
        t = re.sub(r"\s*免费在线观看.*$", "", t)
        if not t or len(t) > 120:
            continue
        if re.search(r"/(page|search|tag|collections?)/", path):
            continue
        seen.add(path)
        out.append((path, html.unescape(t)))
    return out

def parse_detail(page_html):
    """详情页 -> {'title':..., 'sources':[{'format':..,'episodes':[{'name':..,'url':..}]}]}"""
    t = ""
    m = RE_OGTITLE.search(page_html) or RE_TITLE.search(page_html)
    if m:
        t = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()
        t = re.sub(r"\s*免费在线观看.*$", "", t)
        t = re.sub(r"^.*?\|", "", t).strip() if "|" in t else t
    sources = []
    for m in RE_SWITCH.finditer(page_html):
        raw, fmt = html.unescape(m.group(1)), m.group(2)
        eps = []
        for part in raw.split("#"):
            part = part.strip()
            if not part:
                continue
            if "$" in part:
                name, url = part.split("$", 1)
            else:
                name, url = "正片", part
            eps.append({"name": name.strip(), "url": url.strip()})
        if eps:
            sources.append({"format": fmt or "m3u8", "episodes": eps})
    return {"title": t, "sources": sources}

def to_m3u(item, slug):
    lines = ["#EXTM3U"]
    for si, src in enumerate(item["sources"], 1):
        for ep in src["episodes"]:
            label = f'{item["title"]} {ep["name"]}'.strip()
            lines.append(f'#EXTINF:-1 tvg-name="{label}" group-title="ddys-源{si}",{label}')
            lines.append(ep["url"])
    return "\n".join(lines) + "\n"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--type", default="movie", help="movie|series|variety|anime|all")
    ap.add_argument("--pages", default="1-1", help="页码区间, 如 1-5")
    ap.add_argument("--url", action="append", default=[], help="直接抓某个详情页, 可重复")
    ap.add_argument("--out", default="ddys_out")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--proxy", default=os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY") or "")
    ap.add_argument("--delay", type=float, default=0.6)
    a = ap.parse_args()

    opener = build_opener(a.proxy or None)
    os.makedirs(os.path.join(a.out, "m3u"), exist_ok=True)

    targets = []  # (path, title)
    if a.url:
        for u in a.url:
            p = urllib.parse.urlparse(u).path
            targets.append((p, ""))
    else:
        types = TYPES if a.type == "all" else [a.type]
        lo, _, hi = a.pages.partition("-")
        lo, hi = int(lo), int(hi or lo)
        for tp in types:
            for pg in range(lo, hi + 1):
                url = f"{BASE}/{tp}/page/{pg}" if pg > 1 else f"{BASE}/{tp}"
                try:
                    h = fetch(opener, url)
                except Exception as e:
                    print(f"[list] FAIL {url} :: {e}", file=sys.stderr)
                    continue
                got = parse_list(h)
                print(f"[list] {url} -> {len(got)} items")
                targets.extend(got)
                time.sleep(a.delay)

    # 去重
    seen, uniq = set(), []
    for p, t in targets:
        if p not in seen:
            seen.add(p)
            uniq.append((p, t))
    print(f"[info] 待抓详情页: {len(uniq)}")

    results = []
    def work(pt):
        path, title = pt
        h = fetch(opener, BASE + path)
        d = parse_detail(h)
        d["slug"] = path.strip("/").split("/")[-1]
        d["url"] = BASE + path
        if not d["title"]:
            d["title"] = title
        return d

    with ThreadPoolExecutor(max_workers=max(1, a.workers)) as ex:
        futs = {ex.submit(work, pt): pt for pt in uniq}
        for n, f in enumerate(as_completed(futs), 1):
            pt = futs[f]
            try:
                d = f.result()
            except Exception as e:
                print(f"[detail] FAIL {pt[0]} :: {e}", file=sys.stderr)
                continue
            if d["sources"]:
                results.append(d)
                with open(os.path.join(a.out, "m3u", d["slug"] + ".m3u"), "w", encoding="utf-8") as fp:
                    fp.write(to_m3u(d, d["slug"]))
                cnt = sum(len(s["episodes"]) for s in d["sources"])
                print(f"[{n}/{len(uniq)}] {d['title']}  源{len(d['sources'])} 集{cnt}")
            else:
                print(f"[{n}/{len(uniq)}] {pt[0]} 无在线源")
            time.sleep(a.delay)

    with open(os.path.join(a.out, "ddys.json"), "w", encoding="utf-8") as fp:
        json.dump(results, fp, ensure_ascii=False, indent=2)

    allm = ["#EXTM3U"]
    for d in results:
        for si, src in enumerate(d["sources"], 1):
            for ep in src["episodes"]:
                label = f'{d["title"]} {ep["name"]}'.strip()
                allm.append(f'#EXTINF:-1 tvg-name="{label}" group-title="{d["title"]}",{label}')
                allm.append(ep["url"])
    with open(os.path.join(a.out, "m3u", "all.m3u"), "w", encoding="utf-8") as fp:
        fp.write("\n".join(allm) + "\n")

    total = sum(sum(len(s["episodes"]) for s in d["sources"]) for d in results)
    print(f"\n完成: {len(results)} 部, {total} 条播放地址 -> {a.out}")

if __name__ == "__main__":
    main()
