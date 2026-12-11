# 影视源采集 / 静态接口

抓取 au325、ibaotv、ddys 的 m3u8 播放地址，打包成 Panda / TVBox 能直接吃的接口。

## 目录

| 文件 | 作用 |
|---|---|
| `crawl_multi.py` | 采集器（au325 / ibaotv / ddys） |
| `build_static.py` | 生成 `docs/api.json` + `docs/all.m3u` |
| `serve_maccms.py` | 本地起接口服务（临时用） |
| `ddys_crawl.py` | 早期 ddys 专用采集器 |
| `docs/` | GitHub Pages 根目录 |

## 用法

### 静态托管（不用开服务）

```bash
python crawl_multi.py --site ibaotv --pages 1-5
python build_static.py
git add docs && git commit -m update && git push
```

仓库 Settings → Pages → Source 选 `main` / `/docs`。

接口地址：

```
https://USER.github.io/REPO/api.json
```

国内访问慢可以用 jsDelivr：

```
https://cdn.jsdelivr.net/gh/USER/REPO@main/docs/api.json
```

M3U：

```
https://USER.github.io/REPO/all.m3u
```

### 本地服务（数据量大、要搜索/分页时用）

```bash
python serve_maccms.py --port 8088 --data out
# Panda 填 http://127.0.0.1:8088/api.php/provide/vod/
```

## 自动更新

`.github/workflows/update.yml` 每天 12:00（北京时间）跑一次采集并提交 `docs/`。

## 说明

- 静态快照 `pagecount=1`，客户端请求 `?pg=2` 会拿到同一份数据；搜索 `wd=` 参数被忽略，返回全部。
- 播放地址按 IP 归属地限制，需国内网络访问；部分源校验 `Referer`。
