#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 XMLTV 节目单（昨天 ~ 后天，北京时间）。只用标准库。
央视用官方接口；订阅里的卫视等其他频道从公开节目单补上（fanmingming e.xml 优先，其次 112114 pp.xml）。"""
import datetime as dt
import gzip
import json
import sys
import time
import re
import urllib.request
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

API = "https://api.cntv.cn/epg/epginfo?serviceId=tvcctv&c={code}&d={day}"
# tvg-id -> 官方频道代码
CHANNELS = [
    ("CCTV1", "cctv1"), ("CCTV2", "cctv2"), ("CCTV3", "cctv3"), ("CCTV4", "cctv4"),
    ("CCTV5", "cctv5"), ("CCTV5+", "cctv5plus"), ("CCTV6", "cctv6"), ("CCTV7", "cctv7"),
    ("CCTV8", "cctv8"), ("CCTV9", "cctvjilu"), ("CCTV10", "cctv10"), ("CCTV11", "cctv11"),
    ("CCTV12", "cctv12"), ("CCTV13", "cctv13"), ("CCTV14", "cctvchild"), ("CCTV15", "cctv15"),
    ("CCTV16", "cctv16"), ("CCTV17", "cctv17"), ("CCTV4K", "cctv4k"), ("CCTV8K", "cctv8k"),
]
BJ = dt.timezone(dt.timedelta(hours=8))
EXTRA = ["https://live.fanmingming.cn/e.xml",
         "https://raw.githubusercontent.com/fanmingming/live/main/e.xml",
         "https://epg.112114.xyz/pp.xml"]


ALIAS = {"凤凰卫视中文台": "凤凰中文", "凤凰卫视资讯台": "凤凰资讯"}


def norm(n):
    n = (n or "").upper().replace("-", "").replace(" ", "")
    return re.sub(r"(高清|HD|超清|频道)$", "", n)


def playlist_channels(path="cctv.m3u"):
    out = []
    try:
        txt = open(path, encoding="utf-8").read()
    except OSError:
        return out
    for m in re.finditer(r'#EXTINF[^\n]*?tvg-id="([^"]*)"[^\n]*?group-title="([^"]*)"[^\n]*,(.*)', txt):
        tid, grp, name = m.group(1), m.group(2), m.group(3).strip()
        if grp != "备用线路" and (tid, name) not in out:
            out.append((tid, name))
    return out


def extra_programmes(need, lo, hi):
    """need: {tvg-id: 频道名}；返回 {tvg-id: [(start, stop, title)]}"""
    got = {}
    seen_url = False
    for url in EXTRA:
        if "raw.githubusercontent" in url and seen_url:
            continue
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=90) as r:
                root = ET.fromstring(r.read())
        except Exception as exc:  # noqa
            print(f"warn: extra epg {url}: {exc}", file=sys.stderr)
            continue
        if "fanmingming" in url:
            seen_url = True
        ids = {}
        for c in root.findall("channel"):
            ids[norm(c.get("id"))] = c.get("id")
            for d in c.findall("display-name"):
                ids.setdefault(norm(d.text), c.get("id"))
        want = {}
        for tid, name in need.items():
            if tid in got:
                continue
            alias = ALIAS.get(name, name)
            src = ids.get(norm(tid)) or ids.get(norm(name)) or ids.get(norm(alias))
            if src:
                want.setdefault(src, []).append(tid)
        rows = {}
        for p in root.findall("programme"):
            tids = want.get(p.get("channel"))
            if not tids:
                continue
            st, et = p.get("start") or "", p.get("stop") or ""
            t = (p.findtext("title") or "").strip()
            if not t or st[:8] > hi or et[:8] < lo:
                continue
            for tid in tids:
                rows.setdefault(tid, {})[st] = (st, et, t)
        for tid, d in rows.items():
            if len(d) >= 3:
                got[tid] = sorted(d.values())
    return got


def fetch(code, day):
    url = API.format(code=code, day=day)
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.loads(r.read().decode("utf-8"))
            return data.get(code, {}).get("program") or []
        except Exception as exc:  # noqa
            err = exc
            time.sleep(2)
    print(f"warn: {code} {day}: {err}", file=sys.stderr)
    return []


def fmt(ts):
    return dt.datetime.fromtimestamp(int(ts), BJ).strftime("%Y%m%d%H%M%S +0800")


def main(out="cctv-epg.xml"):
    today = dt.datetime.now(BJ).date()
    days = [(today + dt.timedelta(days=i)).strftime("%Y%m%d") for i in (-1, 0, 1, 2)]
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<tv generator-info-name="cctv official epginfo">']
    progs, total = [], 0
    for tid, code in CHANNELS:
        parts.append(f'<channel id="{escape(tid)}"><display-name lang="zh">{escape(tid)}</display-name></channel>')
        seen = set()
        for day in days:
            for p in fetch(code, day):
                st, et, t = p.get("st"), p.get("et"), (p.get("t") or "").strip()
                if not st or not et or not t or st in seen:
                    continue
                seen.add(st)
                progs.append(f'<programme start="{fmt(st)}" stop="{fmt(et)}" channel="{escape(tid, {chr(34): "&quot;"})}">'
                             f'<title lang="zh">{escape(t)}</title></programme>')
                total += 1
    # 订阅里其他频道（卫视、教育、数字付费台等）
    cctv_ids = {t for t, _ in CHANNELS}
    need = {t: n for t, n in playlist_channels() if t and t not in cctv_ids}
    extra = extra_programmes(need, days[0], days[-1])
    for tid in need:
        rows = extra.get(tid)
        if not rows:
            continue
        q = escape(tid, {chr(34): "&quot;"})
        parts.append(f'<channel id="{q}"><display-name lang="zh">{escape(need[tid])}</display-name></channel>')
        for st, et, t in rows:
            progs.append(f'<programme start="{escape(st)}" stop="{escape(et)}" channel="{q}"><title lang="zh">{escape(t)}</title></programme>')
    print(f"extra: {len(extra)}/{len(need)} channels; missing: {', '.join(n for t, n in need.items() if t not in extra)}")
    parts += progs
    parts.append("</tv>")
    xml = "\n".join(parts) + "\n"
    if total < 200:
        print(f"error: only {total} programmes, keep old file", file=sys.stderr)
        return 1
    with open(out, "w", encoding="utf-8") as f:
        f.write(xml)
    with gzip.open(out + ".gz", "wb") as f:
        f.write(xml.encode("utf-8"))
    print(f"ok: {total} programmes, days {days[0]}-{days[-1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
