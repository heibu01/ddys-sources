#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 out/*.json 里抓到的播放源，包装成苹果CMS(maccms v10) 接口，
供 Panda / TVBox / 影视仓 这类客户端直接当"接口"添加。

接口地址:  http://127.0.0.1:8088/api.php/provide/vod/
直播/M3U:  http://127.0.0.1:8088/all.m3u

用法:
  python serve_maccms.py --port 8088 --data out
"""
import argparse, json, os, glob, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ITEMS = []

def load(data_dir):
    global ITEMS
    ITEMS = []
    for fp in sorted(glob.glob(os.path.join(data_dir, "*.json"))):
        try:
            with open(fp, encoding="utf-8") as f:
                arr = json.load(f)
        except Exception:
            continue
        if not isinstance(arr, list):
            continue
        src_name = os.path.splitext(os.path.basename(fp))[0]
        for it in arr:
            if not it.get("sources"):
                continue
            ITEMS.append({
                "site": src_name,
                "title": it.get("title") or "未命名",
                "url": it.get("url", ""),
                "sources": it["sources"],
            })
    # 重新编号
    for i, it in enumerate(ITEMS, 1):
        it["id"] = i

def vod_list(ac, pg, limit, wd, t):
    out = []
    pool = ITEMS
    if wd:
        pool = [x for x in pool if wd.lower() in x["title"].lower()]
    if t:
        pool = [x for x in pool if x["site"] == t]
    start = (pg - 1) * limit
    page = pool[start:start + limit]
    for it in page:
        row = {
            "vod_id": it["id"],
            "vod_name": it["title"],
            "vod_pic": "",
            "vod_remarks": f'{len(it["sources"])}线',
            "type_id": 1,
            "type_name": it["site"],
            "vod_year": "",
            "vod_area": "",
            "vod_lang": "",
            "vod_actor": "",
            "vod_director": "",
            "vod_content": it["title"],
        }
        if ac == "detail":
            froms, urls = [], []
            for si, s in enumerate(it["sources"], 1):
                eps_list = s["episodes"]
                if len(eps_list) == 1 and eps_list[0]["name"] in ("第0集", "第1集"):
                    eps_list = [{"name": "正片", "url": eps_list[0]["url"]}]
                eps = "#".join(f'{e["name"]}${e["url"]}' for e in eps_list)
                froms.append(f'{it["site"]}{si}')
                urls.append(eps)
            row["vod_play_from"] = "$$$".join(froms)
            row["vod_play_url"] = "$$$".join(urls)
        out.append(row)
    return {
        "code": 1,
        "msg": "数据列表",
        "page": pg,
        "pagecount": max(1, (len(pool) + limit - 1) // limit),
        "limit": str(limit),
        "total": len(pool),
        "list": out,
    }

class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *a):
        print("[%s] %s" % (self.address_string(), fmt % a))

    def _send(self, body, ctype="application/json; charset=utf-8", code=200):
        raw = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        path = u.path.rstrip("/")

        if path in ("/api.php/provide/vod", "/api.php/provide/vod/index.php", "/api"):
            ac = (q.get("ac") or ["list"])[0]
            pg = int((q.get("pg") or ["1"])[0] or 1)
            limit = int((q.get("limit") or ["20"])[0] or 20)
            wd = (q.get("wd") or [""])[0]
            t = (q.get("t") or [""])[0]
            self._send(json.dumps(vod_list(ac, pg, limit, wd, t), ensure_ascii=False))
            return

        if path == "/all.m3u":
            lines = ["#EXTM3U"]
            for it in ITEMS:
                for s in it["sources"]:
                    eps = s["episodes"]
                    if len(eps) == 1 and eps[0]["name"] in ("第0集", "第1集"):
                        eps = [{"name": "正片", "url": eps[0]["url"]}]
                    for ep in eps:
                        label = f'{it["title"]} {ep["name"]}'.strip()
                        lines.append(f'#EXTINF:-1 group-title="{it["title"]}",{label}')
                        lines.append(ep["url"])
            self._send("\n".join(lines) + "\n", "application/vnd.apple.mpegurl; charset=utf-8")
            return

        if path == "/" or path == "":
            self._send(f"ok, {len(ITEMS)} items\n/api.php/provide/vod/?ac=detail\n/all.m3u\n",
                       "text/plain; charset=utf-8")
            return

        self._send('{"code":0,"msg":"not found"}', code=404)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8088)
    ap.add_argument("--data", default="out")
    a = ap.parse_args()
    load(a.data)
    print(f"loaded {len(ITEMS)} items from {a.data}")
    print(f"接口: http://127.0.0.1:{a.port}/api.php/provide/vod/")
    print(f"M3U : http://127.0.0.1:{a.port}/all.m3u")
    ThreadingHTTPServer(("0.0.0.0", a.port), H).serve_forever()

if __name__ == "__main__":
    main()
