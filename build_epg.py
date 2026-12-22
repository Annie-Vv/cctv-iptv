#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从央视官方节目单接口生成 XMLTV 节目单（昨天 ~ 后天，北京时间）。只用标准库。"""
import datetime as dt
import gzip
import json
import sys
import time
import urllib.request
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
