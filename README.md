# cctv-iptv

国内线路直播订阅（101 个频道）+ 官方央视节目单（每日自动刷新）。

- 订阅：`https://cdn.jsdelivr.net/gh/Annie-Vv/cctv-iptv@main/cctv.m3u`
  （备用：`https://raw.githubusercontent.com/Annie-Vv/cctv-iptv/main/cctv.m3u`）
- 节目单：`https://raw.githubusercontent.com/Annie-Vv/cctv-iptv/main/cctv-epg.xml`（北京时间每天 04:30 自动更新）

分组：央视 / 卫视 / 教育·新闻 / 少儿 / 影视·专题，另有「备用线路」分组。
所有线路均为国内服务器，无海外线路。cctv-telecom / cctv-unicom / cctv-mobile / cctv-ipv6 目前内容与 cctv.m3u 相同。

## 自动维护

`maintain.py` 每 6 小时由 GitHub Actions 运行一次（`.github/workflows/lines.yml`）：检测每条线路能否播放和分辨率，主线失效自动切到备用；缺备用、画质不够或全部失效的频道，从公开直播源里找中国大陆 IP 的新线路补上。人工核对过的线路优先当主线，自动新增的先当备用。线路数据在 `channels.json`，最近一次检测结果见 `STATUS.md`。

## 许可

本仓库的脚本与配置（`build_epg.py`、`maintain.py`、工作流等）以 [GNU 通用公共许可证 v3.0（GPL-3.0）](LICENSE) 开源，Copyright © 2026 Annie-Vv。

订阅里的直播线路均收集自互联网公开来源，节目单数据来自各电视台公开接口；频道节目内容的版权归各电视台所有。本仓库不存储、不转发任何音视频内容，仅供个人学习交流，请勿用于商业用途，并遵守当地法律法规。如有侵权请提 Issue，核实后删除。
