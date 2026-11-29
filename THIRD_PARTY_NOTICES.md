# 第三方来源与授权说明

## 原项目

- 项目：[freicheung/kindle-rebirth-dashboard](https://github.com/freicheung/kindle-rebirth-dashboard)
- 作者：freicheung
- 本地修改所基于的提交：`5ddf78d`。
- 核对日期：2026-11-06。

原仓库目前没有发现 LICENSE 或明确的开源许可声明。来源标注、保留 Git 历史或使用 GitHub Fork，均不表示原作者已授予通用的修改、再分发或重新授权许可。本版本不为上游代码指定新许可证，公开发布修改版前应先确认原作者授权。

GitHub 对公开仓库的查看和 Fork 权利，以及缺少许可证时的说明，见[官方文档](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository)。

## 天气数据：Open-Meteo

天气数据来自 [Open-Meteo](https://open-meteo.com/)，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 要求保留来源说明。本项目将数据翻译为中文天气描述、对温度取整并绘制为灰度图片；图片页脚包含 Open-Meteo 署名。

免费接口适用于其条款允许的个人非商业用途；商业使用或超出免费限额时应遵守其[服务条款](https://open-meteo.com/en/terms)。

## 节假日数据：holiday-cn

数据来自 [NateScarlet/holiday-cn](https://github.com/NateScarlet/holiday-cn)，该项目整理国务院公布的放假安排。本项目对逐日数据进行假期合并并计算倒计时，图片页脚保留 holiday-cn 署名。该项目的 MIT 许可文本如下，仅适用于该第三方项目，不代表整个看板代码获得 MIT 授权。

```text
MIT License

Copyright (c) 2019 NateScarlet

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## 运行时依赖与字体

Python 依赖通过包管理器安装，各自的许可证随对应软件包提供；本项目没有将这些依赖的源码或二进制文件复制到仓库。运行时读取系统已安装的中文字体，不在仓库中重新分发字体文件。
