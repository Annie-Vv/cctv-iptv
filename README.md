# cctv-iptv

CCTV 订阅与官方节目单（每日自动刷新）。

- 订阅（默认，联通优化）：`https://raw.githubusercontent.com/Annie-Vv/cctv-iptv/main/cctv.m3u`
- 电信：`…/main/cctv-telecom.m3u`　联通：`…/main/cctv-unicom.m3u`　移动：`…/main/cctv-mobile.m3u`
- 节目单（XMLTV）：`https://raw.githubusercontent.com/Annie-Vv/cctv-iptv/main/cctv-epg.xml`
- 国内加速：`https://cdn.jsdelivr.net/gh/Annie-Vv/cctv-iptv@main/cctv.m3u`

节目单来自央视官方节目单接口，由 GitHub Actions 每天北京时间 04:30 重新生成（昨天至后天，共 4 天）。
直播线路来自公开的第三方转播源，仅供个人学习研究，可能随时失效。
