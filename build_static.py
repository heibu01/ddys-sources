#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 out/*.json 打包成可直接丢 GitHub Pages 的静态文件:

  docs/api.json   苹果CMS 格式快照(全部条目, pagecount=1)，客户端当接口用
  docs/all.m3u    全部播放地址
  docs/index.html 说明页

用法: python build_static.py --data out --docs docs
"""
import argparse, json, os, glob, html

def load(data_dir):
    items = []
    for fp in sorted(glob.glob(os.path.join(data_dir, "*.json"))):
        try:
            with open(fp, encoding="utf-8") as f:
                arr = json.load(f)
        except Exception:
            continue
        if not isinstance(arr, list):
            continue
        site = os.path.splitext(os.path.basename(fp))[0]
        for it in arr:
            if not it.get("sources"):
                continue
            items.append({"site": site, "title": it.get("title") or "未命名",
                          "url": it.get("url", ""), "sources": it["sources"]})
    for i, it in enumerate(items, 1):
        it["id"] = i
    return items

def to_vod(items):
    rows = []
    for it in items:
        froms, urls = [], []
        for si, s in enumerate(it["sources"], 1):
            eps = s["episodes"]
            if len(eps) == 1 and eps[0]["name"] in ("第0集", "第1集"):
                eps = [{"name": "正片", "url": eps[0]["url"]}]
            froms.append(f'{it["site"]}{si}')
            urls.append("#".join(f'{e["name"]}${e["url"]}' for e in eps))
        rows.append({
            "vod_id": it["id"],
            "vod_name": it["title"],
            "vod_pic": "",
            "vod_remarks": f'{len(it["sources"])}线',
            "type_id": 1,
            "type_name": it["site"],
            "vod_year": "", "vod_area": "", "vod_lang": "",
            "vod_actor": "", "vod_director": "", "vod_content": it["title"],
            "vod_play_from": "$$$".join(froms),
            "vod_play_url": "$$$".join(urls),
        })
    return {
        "code": 1, "msg": "数据列表", "page": 1, "pagecount": 1,
        "limit": str(len(rows)), "total": len(rows), "list": rows,
    }

def to_m3u(items):
    lines = ["#EXTM3U"]
    for it in items:
        for s in it["sources"]:
            eps = s["episodes"]
            if len(eps) == 1 and eps[0]["name"] in ("第0集", "第1集"):
                eps = [{"name": "正片", "url": eps[0]["url"]}]
            for e in eps:
                label = f'{it["title"]} {e["name"]}'.strip()
                lines.append(f'#EXTINF:-1 group-title="{it["title"]}",{label}')
                lines.append(e["url"])
    return "\n".join(lines) + "\n"

def index_html(n, total_ep):
    return f"""<!doctype html><meta charset="utf-8"><title>ddys 源</title>
<style>body{{background:#111;color:#ddd;font:15px/1.7 system-ui;max-width:720px;margin:60px auto;padding:0 20px}}
code{{background:#222;padding:2px 6px;border-radius:4px}}a{{color:#6cf}}</style>
<h2>Panda / TVBox 接口</h2>
<p>共 <b>{n}</b> 部，<b>{total_ep}</b> 条播放地址。</p>
<p>接口地址（填进 Panda 的「添加接口」）：</p>
<p><code id="api"></code></p>
<p>M3U 播放列表：<a id="m3u" href="all.m3u">all.m3u</a></p>
<script>document.getElementById('api').textContent=location.origin+location.pathname.replace(/index\\.html$/,'')+'api.json';
document.getElementById('m3u').href='all.m3u';</script>
<p style="color:#888">静态快照：分页/搜索由客户端本地处理，pg 参数会被忽略。</p>
"""

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="out")
    ap.add_argument("--docs", default="docs")
    a = ap.parse_args()
    os.makedirs(a.docs, exist_ok=True)
    items = load(a.data)
    vod = to_vod(items)
    with open(os.path.join(a.docs, "api.json"), "w", encoding="utf-8") as f:
        json.dump(vod, f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(a.docs, "all.m3u"), "w", encoding="utf-8") as f:
        f.write(to_m3u(items))
    total_ep = sum(len(s["episodes"]) for it in items for s in it["sources"])
    with open(os.path.join(a.docs, "index.html"), "w", encoding="utf-8") as f:
        f.write(index_html(len(items), total_ep))
    print(f"docs/api.json  {len(items)} 部 / {total_ep} 条")
    print(f"docs/all.m3u")
    print(f"docs/index.html")

if __name__ == "__main__":
    main()
