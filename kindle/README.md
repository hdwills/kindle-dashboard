# Kindle 自动刷新客户端

适用于本项目已安装 KOReader 的 Kindle PW2。截至 2026-12-02，设备日志和实机预览已确认定时唤醒、联网取图、图片替换和更新后自动休眠成功。每天 06:10、12:10、18:10 取图的新时间表仍需观察后续实机运行。

## 安装

1. 退出 KOReader，再连接 USB。
2. 将 `dashboard.koplugin` 整个目录复制到 Kindle 的 `koreader/plugins/`。
3. 将 `client.lua` 复制到 Kindle 的 `dashboard/`，把 `url` 改为自己的 HTTPS 图片地址。
4. 把一张已验证的 758×1024 PNG 放到 `dashboard/dashboard.png`，作为离线初始画面。
5. 安全弹出并拔线，打开 KOReader，从顶部菜单的工具栏目进入 **桌面看板**。

进入后下载图片，全屏展示，约 8 秒后休眠。休眠期间保留看板画面。正常休眠会关掉前光；前光亮度保留用户原设置。

启用状态记录在 `dashboard/client-state.lua`；下次进入 KOReader 会自动启动看板。安装时若需默认启动，可以新建该文件，内容为 `return { enabled = true }`。

## 时间和失败处理

- [Cloudflare 定时器](../cloudflare/README.md) 每天北京时间 **06:00、12:00、18:00** 触发 GitHub Actions 生成并发布图片；需要单独部署并配置 Secret 才会启用。
- Kindle 每天北京时间 **06:10、12:10、18:10** 唤醒取图，为构建和发布预留 10 分钟。进入看板时也会立即取图。
- 每天只有上述三个正常定时取图时刻。下载失败或图片未变化，保留旧图并等待下一次正常更新，不再每隔 10 分钟额外唤醒。云端任务若超过 10 分钟仍未发布，本次可能取得旧图；以图片底部生成时间为准。
- 调整时间后，需要再次复制 `dashboard.koplugin` 整个目录到设备并重启 KOReader。此前已覆盖的每天 06:00 版本也需要更新；图片地址无需改动。
- 客户端固定使用 UTC+8 计算时间，不依赖设备显示时区；设备实际时钟仍需准确。
- 只接受 HTTPS、758×1024 的 PNG，限制 2 MiB，解码成功后才替换原图。失败保留旧图。
- 下载时短暂阻止休眠；下载结束后解除。若客户端自行打开 Wi-Fi，会在结束后关闭；已有 Wi-Fi 状态交由 KOReader 管理。
- Wi-Fi 必须已保存可连接的网络。路由器无网络、Pages 无法访问时不会得到新内容。USB 存储模式下不能测试唤醒。
- PW2 下载连接固定使用 IPv4，保留 HTTPS 的域名和 SNI。Wi-Fi 连接后等待 3 秒，再下载；单次取图失败最多尝试 3 次，间隔 5 秒，以等待网络路由恢复。

## 首次验证

1. 启动看板，确认图片显示正常，约 8 秒后休眠仍保留图片。
2. 短按电源键唤醒，点一下屏幕，在菜单中选择 **测试 90 秒后唤醒**。
3. 等待设备休眠后自动唤醒、取图，再次休眠。图片可能相同，需结合日志确认。
4. 退出 KOReader、重新连接 USB，检查 `dashboard/client.log`。应出现 `RTC alarm fired`、`Checking cloud image` 和 `OK: updated` 或 `OK: unchanged`。只有文件存在或静态图片打开成功，不能证明自动唤醒成功。

点屏幕可打开控制菜单；**退出看板，返回文件列表** 会停止定时任务并恢复启动前的 KOReader 休眠画面设置。设备休眠时请先短按电源键。要卸载，先退出看板，再删除 `koreader/plugins/dashboard.koplugin` 即可。

点击菜单外侧关闭菜单后也会重新安排休眠。日志中的 `Requesting sleep after update` 表示已请求休眠；`Sleep deferred` 会说明是否因更新中、菜单打开或已经休眠而跳过。

## 验证范围

`test_client.py` 使用 LuaJIT 2.1（Python `lupa` 提供）检查北京时间跨日/跨年、图片校验、失败保留旧图、Wi-Fi 超时、定时唤醒事件衔接和退出清理。系统及 KOReader 接口均为模拟；实际 RTC、无线连接、耗电和固件行为以设备测试为准。

测试额外需要 `lupa`，不属于云端生成图片的运行依赖。先执行 `python -m pip install lupa`，再在项目根目录执行 `python kindle/test_client.py`。可加 `--luasec-file F:/koreader/common/ssl/https.lua`，用设备实际的 LuaSec 封装验证 IPv4 工厂及 SNI 行为；底层连接仍由测试模拟，不会向网络发送请求。

客户端日志还记录 `readyToSuspend`、`setRtcWakeup`、`wakeupFromSuspend` 电源事件和 IPv4 路由表，用于区分“已安排软件定时器”和“实际已向硬件写入闹钟”。退出看板会解除诊断钩子，不修改 KOReader 自带程序。

此客户端依赖 KOReader 提供的插件、网络、图片解码和唤醒接口；KOReader 更新后应重新做首次验证。关闭 KOReader或重启 Kindle 后不会自行运行，需再次打开 KOReader。桌面展示期间只需要 Wi-Fi，无需电脑常开。
