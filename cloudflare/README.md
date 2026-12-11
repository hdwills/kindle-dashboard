# Cloudflare 定时器

Cloudflare Worker 每天调用三次 GitHub Actions 的 `workflow_dispatch` 接口，图片仍由现有工作流生成并部署到 Pages。无需电脑常开、数据库、KV 或自定义域名。

## 时间表

所有展示时间均为北京时间（固定 UTC+8）：

| Cloudflare 触发构建 | Kindle 唤醒取图 |
| --- | --- |
| 06:00 | 06:10 |
| 12:00 | 12:10 |
| 18:00 | 18:10 |

Wrangler 使用一个 UTC cron：`0 4,10,22 * * *`，每天只触发这三次。不设置额外的定时补跑和最终检查任务；GitHub 工作流不再配置原来的五个凌晨定时。`push` 和手动执行仍然可用。

每次触发前检查当前时段内的运行。已成功发布则跳过，排队或运行中则等待；早晨成功不会阻止中午、晚上的更新。判断成功以整个工作流完成为准，包含 Pages 部署。GitHub 接受触发请求后记录 `dispatched`，这不代表部署已完成。

请求超时、鉴权失败、限流或返回异常时抛出错误，不额外重试 POST。如果 Cloudflare 事件已经延迟到对应 Kindle 取图时刻，跳过过期触发。十分钟是预留时间，不能保证 Actions 排队、生成和发布一定在十分钟内完成；当次未获得新图时，Kindle 保留旧图，等待下一次正常更新。

## 首次部署

需要 Node.js 22.19+、pnpm、Cloudflare Workers 账号，以及 GitHub 仓库 `hdwills/kindle-dashboard` 的操作权限。安装依赖不需要 GitHub Token。

1. 在 GitHub Settings → Developer settings → Personal access tokens → Fine-grained tokens 创建 Token：Resource owner 选 `hdwills`，Repository access 仅选 `kindle-dashboard`，Repository permissions 中仅增加 **Actions: Read and write**（默认 Metadata 只读保留）。设置到期时间，到期前需要轮换；不需要 Contents 写权限。
2. 从项目根目录进入 `cloudflare`，安装并检查代码：

   ```powershell
   cd cloudflare
   pnpm install --frozen-lockfile
   pnpm test
   pnpm run check
   ```

3. 登录并部署 Worker：

   ```powershell
   pnpm exec wrangler login
   pnpm run deploy
   ```

   多个 Cloudflare 账号时按提示选择目标账号，或在本机设置 `CLOUDFLARE_ACCOUNT_ID`。Worker 名为 `kindle-dashboard-scheduler`。

4. 通过交互提示写入 GitHub Token，不要放入命令参数、聊天、代码、`wrangler.jsonc` 或 Git 仓库：

   ```powershell
   pnpm exec wrangler secret put GITHUB_TOKEN
   ```

   也可在 Cloudflare Dashboard → Workers & Pages → `kindle-dashboard-scheduler` → Settings → Variables and Secrets 添加同名 **Secret**，保存并部署。GitHub Token 由 Cloudflare 保存，用于读取运行记录及触发此仓库工作流。

5. 在该 Worker → Settings → Trigger Events 检查 cron 为 `0 4,10,22 * * *`，没有以前的补跑 cron；变量与 `wrangler.jsonc` 一致，Observability 日志开启。Cron 新增或变更最多可能需要 15 分钟传播，部署完成不代表已经触发过。
6. 确认仓库 `main` 上的工作流保留 `workflow_dispatch`，没有旧的 `schedule`。已有仓库切换时，应先完成 Cloudflare 部署和 Secret 配置，再推送移除旧定时的工作流。**不要在 Actions 页面禁用整个工作流**，否则外部定时器也无法调用。图像生成步骤内部的最多三次尝试仍保留，属于一次构建，不产生新定时任务。
7. 将 `kindle/dashboard.koplugin` 整个目录重新复制到设备并重启 KOReader，加载 06:10、12:10、18:10 的新取图时间。此前覆盖的 06:00 版本需要再次更新，图片地址无需修改。
8. 到下一个时段，在 Cloudflare Observability 或 `pnpm run logs` 检查 `dispatched`，并在 GitHub Actions 确认对应 `workflow_dispatch` 运行和 Pages 部署成功，再检查 Kindle 图片底部生成时间。

Worker 没有公开 HTTP 触发入口，`workers.dev` 和预览 URL 均已关闭。没有短信或邮件告警；异常需要查看 Worker 的失败记录和日志。

## 日志

| `action` / 错误 | 含义 |
| --- | --- |
| `dispatched` | GitHub 接受了当前时段的触发请求。 |
| `already_deployed` | 当前时段已有整个工作流成功，含 `run_id`。 |
| `waiting_for_run` | 当前时段已有排队或运行中的任务，没有重复提交。 |
| `skipped_outside_window` | 不属于三个构建时刻，或已超过对应的十分钟窗口。 |
| `HTTP 401/403` | 检查 Secret、Token 是否过期和仓库 Actions 权限。 |
| `HTTP 404` | 检查账号、仓库、工作流文件名和访问权限。 |
| `HTTP 422` | 检查 `main` 上是否保留 `workflow_dispatch`。 |

本地 `pnpm test` 使用模拟 GitHub API，不会触发实际构建。`pnpm run check` 只打包，不部署。测试不覆盖 Cloudflare 实际调度、GitHub 实际排队及 Kindle 硬件唤醒。

## 官方文档

- [Cloudflare Cron Triggers](https://developers.cloudflare.com/workers/configuration/cron-triggers/)
- [Worker Secrets](https://developers.cloudflare.com/workers/configuration/secrets/)
- [GitHub workflow_dispatch API](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event)
- [GitHub 工作流运行查询 API](https://docs.github.com/en/rest/actions/workflow-runs#list-workflow-runs)
