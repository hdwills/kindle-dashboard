# Kindle PW2 桌面看板

基于 [freicheung/kindle-rebirth-dashboard](https://github.com/freicheung/kindle-rebirth-dashboard) 修改，适配 Kindle Paperwhite 2（Kindle 第 6 代）。当前版本提供 KOReader 自动下载与定时唤醒插件，已通过设备图片预览、定时唤醒、联网取图及更新后自动休眠验证。

## 看板内容

- 大字号月日、星期及农历。
- 陕西西安实时天气、今日高低温和未来两天预报。
- 按中国标准时间自动切换的当前节气。
- 最近一个已公布的中国节假日、放假天数和倒计时；未来七天内最近一次补班提醒（含当天）。
- 原生 758 × 1024 像素、8 位灰度 PNG。

![看板示例，天气和倒计时为生成时的快照](docs/preview.png)

## Windows 本地运行

需要 Python 3.12 或更新版本。首次运行：

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\dashboard\requirements.txt
.\preview.ps1
```

之后执行 `.\preview.ps1` 即可更新图片。也可以直接运行：

```powershell
.\.venv\Scripts\python.exe .\dashboard\render_dashboard.py
```

程序自动寻找 Windows 微软雅黑、Linux Noto CJK 或 macOS 中文字体；如未找到，可设置 `DASHBOARD_FONT` 和 `DASHBOARD_FONT_BOLD` 指定字体文件。

图片输出到 `public/preview/dashboard.png`。本地运行需要联网获取天气和节假日数据。

## 修改默认地区

默认天气地区为「陕西西安」。打开 [`dashboard/config.json`](dashboard/config.json)，修改 `weather` 数组中的唯一一条地区配置即可。下面是改为北京的完整示例：

```json
{
  "display_timezone": "Asia/Shanghai",
  "output_size": [758, 1024],
  "weather": [
    {
      "name": "北京",
      "latitude": 39.9042,
      "longitude": 116.4074,
      "timezone": "Asia/Shanghai"
    }
  ]
}
```

- `name`：看板上显示的地区名称，可以自行填写。
- `latitude` / `longitude`：地区的纬度和经度，决定实际查询哪个位置的天气。**只改名称不会改变天气位置**；请使用 WGS84 坐标。
- `weather` 中的 `timezone`：天气数据使用的时区。中国大陆城市使用 `Asia/Shanghai`，西安也使用这个值。
- `display_timezone`：顶部日期使用的时区。用于中国大陆时保持 `Asia/Shanghai` 即可；节气和底部生成时间固定使用中国标准时间。
- `output_size`：设备图片分辨率，修改地区时无需调整；PW2 保持 `[758, 1024]`。

不知道经纬度时，可以使用 [Open-Meteo 地区查询](https://open-meteo.com/en/docs/geocoding-api)。例如，在浏览器打开以下地址查询北京；查询其他城市时，将 `name=Beijing` 替换为相应城市的英文或拼音名称：

```text
https://geocoding-api.open-meteo.com/v1/search?name=Beijing&count=5&language=zh&format=json
```

结果中可能有同名地点，请结合 `country`（国家）和 `admin1`（省或州）选择正确的一项，再将它的 `latitude`、`longitude`、`timezone` 填入配置。

当前布局只支持一个天气地区，请在 `weather` 数组中保留一条配置。保存后，在项目根目录执行：

```powershell
.\preview.ps1
```

打开新生成的 `public/preview/dashboard.png` 检查结果。使用云端生成时，也需要将修改后的 `dashboard/config.json` 提交到自己的仓库。

## 配置与云端运行

修改 `dashboard/config.json` 可调整城市坐标、时区和输出分辨率。当前布局支持一个天气地区。

GitHub Actions 可以定时生成图片并发布到 GitHub Pages，无需家中常开电脑。配置步骤、项目结构及 Kindle 静态预览方法见 [运行说明](dashboard/README.md)。

设备端安装及 90 秒唤醒测试见 [Kindle 自动刷新说明](kindle/README.md)。

## 来源与授权

原项目由 **freicheung** 创建，本版本保留其 Git 历史，并在此基础上调整设备分辨率、页面布局及数据来源。

截至 2026-11-06，未在原仓库发现 LICENSE 或明确的开源授权声明。**公开可见不代表已经获得自由修改、再分发或重新授权的许可**。本版本没有替原作者新增 MIT、Apache 等许可证；公开发布修改版前，应向原作者确认授权。GitHub 的 Fork 功能保留来源关系，但不会自动为代码增加开源许可证。

天气来自 [Open-Meteo](https://open-meteo.com/)，节假日来自 [holiday-cn](https://github.com/NateScarlet/holiday-cn)。数据许可与致谢详见 [第三方来源说明](THIRD_PARTY_NOTICES.md)。
