#!/usr/bin/env python3
"""每 6 小时自动维护直播线路（只用国内线路）。
1. 检测 channels.json 里每个频道现有线路（能否播放、分辨率）。
2. 主线失效、可用线路不足 2 条或画质不到 1080p 的频道，从公开直播源里找国内候选线路补上。
3. 生成 cctv*.m3u 和 STATUS.md。
只用标准库 + ffprobe。
"""
import json, re, socket, subprocess, sys, time, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta

STATE = 'channels.json'
OUTS = ['cctv.m3u', 'cctv-telecom.m3u', 'cctv-unicom.m3u', 'cctv-mobile.m3u', 'cctv-ipv6.m3u']
HDR = '#EXTM3U x-tvg-url="https://raw.githubusercontent.com/Annie-Vv/cctv-iptv/main/cctv-epg.xml"'
SOURCES = [
    'https://raw.githubusercontent.com/zzgpy1/ITV/HEAD/output/tv.m3u',
    'https://raw.githubusercontent.com/vbskycn/iptv/HEAD/tv/iptv4.m3u',
    'https://raw.githubusercontent.com/CCSH/IPTV/HEAD/live.m3u',
    'https://raw.githubusercontent.com/hujingguang/ChinaIPTV/HEAD/cnTV_AutoUpdate.m3u8',
    'https://raw.githubusercontent.com/Supprise0901/TVBox_live/HEAD/live.txt',
    'https://raw.githubusercontent.com/zwc456baby/iptv_alive/HEAD/live.m3u',
    'https://raw.githubusercontent.com/walke2019/MYIPTV/HEAD/output/result.m3u',
    'https://raw.githubusercontent.com/Kimentanm/aptv/HEAD/m3u/iptv.m3u',
]
REGION_API = 'https://api.github.com/repos/zzgpy1/ITV/contents/output/by-region'
# 已知插广告 / 国内连不上 / 失效的主机
BLOCK = ['2409:8087:8:21::18', 'ottrrs.hl.chinamobile', '163189.xyz', 'sryze.cc', '173.208.212.130',
         '74.91.26.218', '69.30.245.50', '204.12.221.218', 'hidns.vip', 'event.pull.hebtv.com']
# 已验证的国内大带宽线路，同画质时优先
PREFER = ['shangyan-livod-cdn.cmsrict.com', 'cgtn.com']
UA = {'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15'}
MAX_LINES = 4


def log(*a):
    print(*a, flush=True)


def get(url, t=20):
    url = urllib.parse.quote(url, safe=':/?=&%#+,;@')
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=t) as r:
        return r.read().decode('utf-8', 'ignore')


def host(u):
    return urllib.parse.urlsplit(u).netloc


def probe(url):
    """返回 (ok, height, codec)。"""
    cmd = ['ffprobe', '-v', 'error', '-rw_timeout', '10000000', '-user_agent', UA['User-Agent'],
           '-analyzeduration', '4000000', '-probesize', '4000000',
           '-show_entries', 'stream=codec_type,codec_name,height', '-of', 'json', url]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=35)
        st = json.loads(p.stdout or '{}').get('streams', [])
    except Exception:
        return (False, 0, '')
    v = [s for s in st if s.get('codec_type') == 'video' and s.get('height')]
    if not v:
        return (False, 0, '')
    best = max(v, key=lambda s: s['height'])
    return (True, int(best['height']), best.get('codec_name', ''))


def norm(n):
    s = n.upper().replace(' ', '').replace('-', '').replace('_', '').replace('＋', '+').replace('PLUS', '+')
    for w in ['高清', '超清', 'HD', 'FHD', '频道', '[', ']', '(', ')', '（', '）']:
        s = s.replace(w, '')
    m = re.match(r'^CCTV(4K|8K|5\+|\d{1,2})', s)
    if m:
        c = m.group(1)
        if c.isdigit() and s[len('CCTV' + c):].startswith(('K', '+')) and c != '5':
            return None
        if c == '5' and ('+' in s[:7] or '赛事' in s):
            return 'CCTV5+'
        if c.isdigit() and s[len('CCTV' + c):len('CCTV' + c) + 2] in ('4K', '8K'):
            return None
        return 'CCTV' + c
    s = re.sub(r'(综合|新闻综合)$', '', s) if s.startswith('CETV') else s
    s = s.replace('中国教育1台', 'CETV1').replace('中国教育2台', 'CETV2').replace('中国教育4台', 'CETV4')
    s = s.replace('CETV1台', 'CETV1')
    return s


def parse(text):
    out = []
    name = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('#EXTINF'):
            name = line.rsplit(',', 1)[-1].strip()
        elif line.startswith('http') and name:
            out.append((name, line.split('$')[0].strip()))
            name = None
        elif ',' in line and '#genre#' not in line and not line.startswith('#'):
            n, u = line.split(',', 1)
            for uu in u.split('#'):
                if uu.startswith('http'):
                    out.append((n.strip(), uu.split('$')[0].strip()))
    return out


def geo_cn(hosts, cache):
    """主机 -> 是否中国大陆 IP，结果缓存在 state['geo']。"""
    need = []
    ipmap = {}
    for h in hosts:
        hn = h.rsplit(':', 1)[0] if not h.startswith('[') else h
        if hn.startswith('['):
            cache[h] = False
            continue
        if h in cache:
            continue
        try:
            ip = socket.gethostbyname(hn)
        except Exception:
            continue
        ipmap[h] = ip
        need.append(ip)
    need = list(dict.fromkeys(need))
    res = {}
    for i in range(0, len(need), 100):
        try:
            body = json.dumps([{'query': ip, 'fields': 'query,countryCode'} for ip in need[i:i + 100]]).encode()
            req = urllib.request.Request('http://ip-api.com/batch', data=body, headers={'Content-Type': 'application/json'})
            for r in json.loads(urllib.request.urlopen(req, timeout=20).read()):
                res[r.get('query')] = r.get('countryCode')
        except Exception as e:
            log('geo error', e)
        time.sleep(4.5)
    for h, ip in ipmap.items():
        if ip in res:
            cache[h] = (res[ip] == 'CN')
    return cache


def score(line):
    h = line.get('h', 0)
    q = 3 if h >= 1080 else 2 if h >= 720 else 1
    pref = any(p in host(line['url']) for p in PREFER)
    # 人工核对过的线路(trusted)优先当主线；自动新增的线路先当备用，主线失效时才顶上
    return (line.get('fail', 0) == 0, bool(line.get('trusted')), q, pref, -line.get('fail', 0))


def main():
    st = json.load(open(STATE, encoding='utf-8'))
    chans = st['channels']
    geo = st.setdefault('geo', {})
    now = datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M')

    # 1. 检测现有线路（失败的再测一次，避免偶发抖动）
    lines = [l for c in chans for l in c['lines']]
    with ThreadPoolExecutor(10) as ex:
        r1 = list(ex.map(lambda l: probe(l['url']), lines))
    retry = [i for i, r in enumerate(r1) if not r[0]]
    time.sleep(10)
    with ThreadPoolExecutor(6) as ex:
        r2 = list(ex.map(lambda i: probe(lines[i]['url']), retry))
    for i, r in zip(retry, r2):
        r1[i] = r
    ok_cnt = sum(1 for r in r1 if r[0])
    log(f'existing lines ok {ok_cnt}/{len(lines)}')
    if ok_cnt < 0.4 * len(lines):
        log('too many failures, probably runner network problem; abort without changes')
        sys.exit(0)
    for l, (ok, h, codec) in zip(lines, r1):
        if ok:
            l.update(fail=0, h=h, codec=codec, last_ok=now)
        else:
            l['fail'] = l.get('fail', 0) + 1

    # 2. 找需要补线路的频道
    def good(c):
        return [l for l in c['lines'] if l.get('fail', 0) == 0]
    def recently_searched(c):
        try:
            t = datetime.strptime(c.get('searched', ''), '%Y-%m-%d %H:%M').replace(tzinfo=timezone(timedelta(hours=8)))
            return datetime.now(timezone(timedelta(hours=8))) - t < timedelta(hours=23)
        except ValueError:
            return False
    # 主线失效的频道每次都找；只是缺备用或画质不够的，每天最多找一次
    needy = [c for c in chans if not good(c) or (
        (len(good(c)) < 2 or max([l.get('h', 0) for l in good(c)] or [0]) < 1080) and not recently_searched(c))]
    log('needy channels:', len(needy))
    added = []
    if needy:
        texts = []
        try:
            for f in json.loads(get(REGION_API)):
                if f['name'].endswith('-full.m3u'):
                    SOURCES.append(f['download_url'])
        except Exception as e:
            log('region list error', e)
        for s in SOURCES:
            try:
                texts.append(get(s, 30))
            except Exception as e:
                log('source fail', s, e)
        pool = {}
        for t in texts:
            for n, u in parse(t):
                k = norm(n)
                if not k:
                    continue
                if any(b in u for b in BLOCK) or u.startswith('https://[') or '://[' in u:
                    continue
                pool.setdefault(k, {}).setdefault(u, 0)
                pool[k][u] += 1  # 被几个源收录
        want = {}
        for c in needy:
            have = {l['url'] for l in c['lines']}
            cands = [u for u, n in sorted(pool.get(norm(c['name']), {}).items(), key=lambda x: -x[1]) if u not in have]
            want[c['name']] = cands[:25]
        geo_cn({host(u) for v in want.values() for u in v}, geo)
        jobs = []
        for c in needy:
            for u in [u for u in want[c['name']] if geo.get(host(u)) is True][:6]:
                jobs.append((c['name'], u))
        log('candidate probes:', len(jobs))
        with ThreadPoolExecutor(16) as ex:
            jr = list(ex.map(lambda j: probe(j[1]), jobs))
        byc = {}
        for (n, u), r in zip(jobs, jr):
            byc.setdefault(n, []).append((u, r))
        for c in needy:
            c['searched'] = now
            have_hosts = {host(l['url']) for l in good(c)}
            for u, (ok, h, codec) in sorted(byc.get(c['name'], []), key=lambda x: -x[1][1]):
                if ok and h >= 720 and host(u) not in have_hosts:
                    c['lines'].append({'url': u, 'fail': 0, 'h': h, 'codec': codec, 'last_ok': now, 'added': now})
                    have_hosts.add(host(u))
                    added.append(f"{c['name']} ← {host(u)} {h}p")
                    if len(have_hosts) >= 3:
                        break

    # 3. 排序、裁剪、输出
    for c in chans:
        c['lines'].sort(key=score, reverse=True)
        c['lines'] = [l for l in c['lines'] if l.get('fail', 0) < 4][:MAX_LINES] or c['lines'][:1]
    pri, bk, down, sd = [], [], [], []
    for c in chans:
        g = good(c)
        out = g if g else c['lines'][:1]
        if not g:
            down.append(c['name'])
        elif g[0].get('h', 0) < 720:
            sd.append(c['name'])
        e = lambda grp, t: (f'#EXTINF:-1 tvg-id="{c["tvg_id"]}" tvg-name="{c["name"]}" '
                            f'tvg-logo="{c["logo"]}" group-title="{grp}",{t}')
        pri += [e(c['group'], c['name']), out[0]['url']]
        if len(out) > 1 and host(out[1]['url']) != host(out[0]['url']):
            bk += [e('备用线路', c['name'] + ' 备用'), out[1]['url']]
    text = '\n'.join([HDR] + pri + bk) + '\n'
    for f in OUTS:
        open(f, 'w', encoding='utf-8').write(text)
    json.dump(st, open(STATE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    rep = [f'# 线路状态', '', f'最近检测：{now}（北京时间）', '',
           f'- 频道：{len(chans)}，可用线路：{ok_cnt}/{len(lines)}',
           f'- 本次新增线路：{len(added)}', f'- 暂时无可用线路：{len(down)}', '']
    if added:
        rep += ['## 新增', ''] + [f'- {a}' for a in added] + ['']
    if down:
        rep += ['## 暂时无可用线路', ''] + [f'- {d}' for d in down] + ['']
    open('STATUS.md', 'w', encoding='utf-8').write('\n'.join(rep))
    log('\n'.join(rep))


if __name__ == '__main__':
    main()
