#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
多站播放源采集器: au325(Auete) / ibaotv(小宝影院) / ddys(低端影视)

用法:
  python crawl_multi.py --site au325   --pages 1
  python crawl_multi.py --site ibaotv  --pages 1
  python crawl_multi.py --site ddys    --pages 1
  python crawl_multi.py --site au325   --detail https://au325.com/Movie/dzp/guiyingzhanshi/

输出:
  out/<site>.json      结构化 {title,url,sources:[{line,episodes:[{name,url}]}]}
  out/<site>.m3u       全部播放地址
"""
import argparse, base64, json, os, re, sys, time, html, random
import urllib.request, urllib.parse, urllib.error

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

SITES = {
    "au325":  "https://au325.com",
    "ibaotv": "https://ibaotv.com",
    "ddys":   "https://ddys.io",
}

def opener(proxy=None):
    h = [urllib.request.ProxyHandler({"http": proxy, "https": proxy})] if proxy else []
    return urllib.request.build_opener(*h)

def get(op, url, retries=3, timeout=25, referer=None):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA,
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Referer": referer or url,
            })
            with op.open(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "ignore")
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 403, 503, 500):
                time.sleep(2 + i * 3)
                continue
            raise
        except Exception as e:
            last = e
            time.sleep(1 + i * 2)
    raise last

def clean(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s)).strip()

# ---------------- au325 (Auete) ----------------
def au325_list(op, base, page):
    url = f"{base}/Movie/index.html" if page == 1 else f"{base}/Movie/index-{page}.html"
    h = get(op, url)
    # 详情页: /Movie/<cat>/<slug>/
    links = re.findall(r'href="(/Movie/[a-z0-9]+/[a-z0-9\-]+/)"', h)
    titles = {}
    for m in re.finditer(r'<a[^>]+href="(/Movie/[a-z0-9]+/[a-z0-9\-]+/)"[^>]*>(.*?)</a>', h, re.S):
        t = clean(m.group(2))
        if t and m.group(1) not in titles:
            titles[m.group(1)] = t
    return [(p, titles.get(p, "")) for p in dict.fromkeys(links)]

def au325_detail(op, base, path):
    h = get(op, base + path)
    title = clean(re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S).group(1)) if re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S) else ""
    plays = list(dict.fromkeys(re.findall(r'href="([^"]*play-\d+-\d+\.html)"', h)))
    sources = []
    for p in plays:
        ph = get(op, base + p)
        m = re.search(r'var now=base64decode\("([^"]*)"\)', ph)
        if not m:
            continue
        try:
            u = base64.b64decode(m.group(1)).decode("utf-8", "ignore")
        except Exception:
            continue
        if not u.startswith("http"):
            continue
        line = re.search(r"play-(\d+)-(\d+)\.html", p)
        line_no, ep_no = (line.group(1), line.group(2)) if line else ("0", "0")
        # 同一线路合并
        found = None
        for s in sources:
            if s["line"] == line_no:
                found = s
                break
        if not found:
            found = {"line": line_no, "episodes": []}
            sources.append(found)
        found["episodes"].append({"name": f"第{ep_no}集", "url": u})
    return {"title": title, "sources": sources}

# ---------------- ibaotv (小宝影院, maccms) ----------------
def ibaotv_list(op, base, page):
    out = []
    for tid in (1, 2, 3, 4):  # 电影/连续剧/综艺/动漫
        url = f"{base}/index.php/vod/type/id/{tid}.html" if page == 1 else f"{base}/index.php/vod/type/id/{tid}/page/{page}.html"
        try:
            h = get(op, url)
        except Exception as e:
            print(f"[list] {url} :: {e}", file=sys.stderr)
            continue
        for m in re.finditer(r'href="(/index\.php/vod/detail/id/(\d+)\.html)"[^>]*title="([^"]*)"', h):
            out.append((m.group(1), m.group(3)))
    return list(dict.fromkeys(out))

def ibaotv_detail(op, base, path):
    h = get(op, base + path)
    mt = re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S)
    title = clean(mt.group(1)) if mt else ""
    # 详情页直接列了所有播放页: /index.php/vod/play/id/ID/sid/S/nid/N.html
    plays = list(dict.fromkeys(re.findall(r"(/index\.php/vod/play/id/\d+/sid/\d+/nid/\d+\.html)", h)))
    sources, seen = [], set()
    for pu in plays:
        mm = re.search(r"sid/(\d+)/nid/(\d+)\.html", pu)
        sid, nid = (mm.group(1), mm.group(2)) if mm else ("1", "1")
        try:
            ph = get(op, base + pu, timeout=20)
        except Exception as e:
            print(f"  play {pu} FAIL :: {e}", file=sys.stderr)
            continue
        m = re.search(r"var player_aaaa=(\{.*?\});?\s*</script>", ph, re.S)
        if not m:
            continue
        try:
            cfg = json.loads(m.group(1))
        except Exception:
            continue
        u = (cfg.get("url") or "").replace("\\/", "/")
        if not u.startswith("http") or u in seen:
            continue
        seen.add(u)
        line = None
        for s in sources:
            if s["line"] == sid:
                line = s
                break
        if line is None:
            line = {"line": sid, "episodes": []}
            sources.append(line)
        line["episodes"].append({"name": f"第{nid}集", "url": u})
    return {"title": title, "sources": sources}

# ---------------- ddys ----------------
RE_SWITCH = re.compile(r"switchSource\(\s*\d+\s*,\s*'((?:[^'\\]|\\.)*)'\s*,\s*'([^']*)'\s*\)")

def ddys_list(op, base, page):
    url = f"{base}/movie" if page == 1 else f"{base}/movie/page/{page}"
    h = get(op, url)
    out = []
    for m in re.finditer(r'<a[^>]+href="(/(?:movie|series|variety|anime)/[^"#?]+)"[^>]*>(.*?)</a>', h, re.S):
        t = clean(m.group(2))
        t = re.sub(r"\s*免费在线观看.*$", "", t)
        if t and "/page/" not in m.group(1):
            out.append((m.group(1), t))
    return list(dict.fromkeys(out))

def ddys_detail(op, base, path):
    h = get(op, base + path)
    mt = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]*)"', h)
    title = html.unescape(mt.group(1)) if mt else ""
    title = re.sub(r"\s*免费在线观看.*$", "", title)
    sources = []
    for m in RE_SWITCH.finditer(h):
        raw = html.unescape(m.group(1))
        eps = []
        for part in raw.split("#"):
            part = part.strip()
            if not part:
                continue
            name, u = (part.split("$", 1) if "$" in part else ("正片", part))
            eps.append({"name": name.strip(), "url": u.strip()})
        if eps:
            sources.append({"line": str(len(sources) + 1), "episodes": eps})
    return {"title": title, "sources": sources}

ADAPTERS = {
    "au325":  (au325_list, au325_detail),
    "ibaotv": (ibaotv_list, ibaotv_detail),
    "ddys":   (ddys_list, ddys_detail),
}

def to_m3u(items):
    lines = ["#EXTM3U"]
    for it in items:
        for s in it["sources"]:
            for ep in s["episodes"]:
                label = f'{it["title"]} {ep["name"]}'.strip()
                lines.append(f'#EXTINF:-1 tvg-name="{label}" group-title="{it["title"]}",{label}')
                lines.append(ep["url"])
    return "\n".join(lines) + "\n"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True, choices=list(ADAPTERS))
    ap.add_argument("--pages", default="1")
    ap.add_argument("--detail", action="append", default=[])
    ap.add_argument("--out", default="out")
    ap.add_argument("--proxy", default=os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY") or "")
    ap.add_argument("--delay", type=float, default=0.5)
    a = ap.parse_args()

    base = SITES[a.site]
    lister, detailer = ADAPTERS[a.site]
    op = opener(a.proxy or None)
    os.makedirs(a.out, exist_ok=True)

    targets = []
    if a.detail:
        for d in a.detail:
            p = urllib.parse.urlparse(d).path
            targets.append((p, ""))
    else:
        lo, _, hi = a.pages.partition("-")
        for pg in range(int(lo), int(hi or lo) + 1):
            try:
                got = lister(op, base, pg)
            except Exception as e:
                print(f"[list] page {pg} FAIL :: {e}", file=sys.stderr)
                continue
            print(f"[list] page {pg} -> {len(got)}")
            targets += got
            time.sleep(a.delay)

    targets = list(dict.fromkeys(targets))
    print(f"[info] 详情页 {len(targets)}")

    items = []
    for i, (path, t) in enumerate(targets, 1):
        try:
            d = detailer(op, base, path)
        except Exception as e:
            print(f"[{i}/{len(targets)}] {path} FAIL :: {e}", file=sys.stderr)
            continue
        d["url"] = base + path
        if not d["title"]:
            d["title"] = t
        if d["sources"]:
            items.append(d)
            n = sum(len(s["episodes"]) for s in d["sources"])
            print(f"[{i}/{len(targets)}] {d['title']} 线{len(d['sources'])} 集{n}")
        else:
            print(f"[{i}/{len(targets)}] {path} 无源")
        time.sleep(a.delay)

    jp = os.path.join(a.out, f"{a.site}.json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)
    mp = os.path.join(a.out, f"{a.site}.m3u")
    with open(mp, "w", encoding="utf-8") as f:
        f.write(to_m3u(items))
    total = sum(sum(len(s["episodes"]) for s in d["sources"]) for d in items)
    print(f"\n完成 {len(items)} 部 / {total} 条 -> {jp}, {mp}")

if __name__ == "__main__":
    main()
