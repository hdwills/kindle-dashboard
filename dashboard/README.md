# 看板运行说明

## 项目结构

```text
dashboard/
  config.json            城市、时区、输出尺寸
  render_dashboard.py    数据获取、历法计算和图片绘制
  requirements.txt       Python 依赖
.github/workflows/
  deploy-dashboard.yml   定时生成并部署到 GitHub Pages
docs/preview.png         大字布局的示例快照
preview.ps1              Windows 本地预览入口
```

`public/` 为运行时输出目录，`.venv/` 为本地虚拟环境，均不提交到 Git。

## 配置

`config.json` 中：

- `display_timezone`：顶部日期及假期倒计时所用时区，默认为 `Asia/Shanghai`。
- `output_size`：输出像素尺寸，PW2 竖屏为 `[758, 1024]`。
- `weather`：单个地区的列表；修改其 `name`、`latitude`、`longitude` 和 `timezone` 可更换地区。

按 PW2 原生 758 × 1024 尺寸绘制，使用黑字白底和大字号月日、温度，减少小字和灰色装饰。只有配置其他输出尺寸时才使用 Lanczos 缩放。当前节气以中国标准时间的实际交节时刻切换。

## 本地运行

Windows 首次安装与运行见[项目首页](../README.md)。后续可在项目目录执行：

```powershell
.\preview.ps1
```

依赖变动后可执行 `.\preview.ps1 -InstallDependencies`。无需激活虚拟环境或在每次运行时设置字体环境变量。

Linux/macOS：

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r dashboard/requirements.txt
.venv/bin/python dashboard/render_dashboard.py
```

Linux 需要可用的中文字体，例如 Ubuntu 的 `fonts-noto-cjk`。可通过 `DASHBOARD_FONT` 和 `DASHBOARD_FONT_BOLD` 覆盖字体路径。

默认输出为 `public/preview/dashboard.png`。环境变量 `OUTPUT_DIR` 可更改输出目录，`DASHBOARD_SLUG` 可更改其下的子目录名。

## 数据来源

- 天气：[Open-Meteo](https://open-meteo.com/)，包括当前天气、今日高低温与降水概率，以及明天、后天的天气和高低温。请求失败时停止生成，避免把虚构数据作为实时天气。
- 农历与节气：`lunar_python` 本地计算，不需要 API Key。
- 节假日：[holiday-cn](https://github.com/NateScarlet/holiday-cn) 对国务院通知的整理，通过 jsDelivr 获取当年和次年的数据。合并同名假期后，只显示最近一个未结束假期、放假日期、天数和倒计时。未来七天内（含当天）有补班时，单独突出显示最近一次补班日期；假期结束后的补班也会保留。尚未收录或无法获取的年份会在画面上提示。

数据授权和上游项目的许可状态见[第三方来源说明](../THIRD_PARTY_NOTICES.md)。

## GitHub Actions / Pages

公开发布修改版之前，先确认已获得原项目作者的相应授权；建立 Fork 不会自动补足开源许可证。

1. 在自己的仓库中启用 Actions。Fork 仓库的工作流可能需要手动启用。
2. 在 Settings → Pages 中，将 Source 设置为 **GitHub Actions**。
3. 可选：设置仓库 Actions Secret `DASHBOARD_SLUG`。未设置时，云端默认使用 `dashboard`。
4. 在 Actions 中手动执行 **Render and deploy Kindle dashboard**，确认成功后再等待定时更新。
5. 图片地址为 Pages 站点地址下的 `dashboard/dashboard.png`；如自定义了 `DASHBOARD_SLUG`，替换相应目录名。

不再需要原项目的 `ICAL_URL` 或 iCloud 日历。工作流每天北京时间 **01:22、02:28、03:43、04:52、05:18** 各尝试生成并发布一次，避开整点。对应的 UTC cron 依次为 `22 17 * * *`、`28 18 * * *`、`43 19 * * *`、`52 20 * * *`、`18 21 * * *`（北京时间次日凌晨）。也支持手动执行，以及提交 `dashboard/` 或工作流文件时触发。

Kindle 每天北京时间 **06:00** 下载 Pages 上最近一次成功发布的图片，距最后一次计划构建预留 42 分钟。每次成功发布都会更新同一图片地址；后续生成失败会保留此前成功发布的版本。新的触发不会取消正在执行的工作流。

生成步骤失败时会等待 10 秒后重试，最多尝试 3 次。全部失败则停止本次发布，保留上一次成功发布的图片。

凌晨分散的五次尝试能增加获得当天图片的机会，但 GitHub 定时任务仍可能延迟或丢弃，不能保证 06:00 前一定完成；几次触发也不一定独立失败。图片日期、天气和底部生成时间均以实际生成时刻为准，一天一次取图不会持续更新实时天气。公开仓库连续 60 天没有活动时，定时工作流可能被停用，需在 Actions 中重新启用。免费使用条件以 GitHub 当前规则为准。

Pages 内容公开可访问，随机目录名不能作为访问控制。此工作流只负责云端生成图片，设备端自动下载、唤醒和刷新需要另外配置。

## Kindle 静态预览

将生成的 `dashboard.png` 放到 Kindle USB 存储根目录的 `images/DashboardPreview/` 中。安全弹出、拔掉 USB 后，在设备书库的全部项目中打开 `DashboardPreview`。当前 PW2 已实机验证此方式正常。
