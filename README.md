# GitHub Trend Radar · 热榜订阅 Skill

选一个模板，自动收集 GitHub 热榜、生成邮件预览，再按需开启定时推送。

可作为 Codex 的 Skill 使用，也可独立运行脚本。Python 3.10+，核心无第三方包。
默认不发信、不调用模型，四个定时模板都是关闭的。

## 为什么做这个项目

发现工具不难，持续从热榜中挑出值得花时间试的项目更难。手动查榜还容易把旧缓存当成本周结果、把累计 Star 当成周增，或收藏了一堆工具却不知道从哪个开始。

Trend Radar 把这个过程拆成可复用的步骤：获取有来源的榜单，按兴趣选项目，整理成一封可阅读的邮件，再由用户决定是否定时订阅。既可以随时让 Agent 帮忙研究，也可以把固定的信息收集交给脚本。

适合这些日常场景：

- 每天花几分钟了解开发工具，寻找能解决手头问题的项目。
- 每周筛选 Skills 候选，交给 Agent 进一步核对用途和兼容性。
- 持续关注安全研究或视频工具，减少反复手动搜索。
- 把自己的筛选条件、阅读建议和邮件格式整理成团队可复用的配置。

它提供的是一份有时间和来源的信息清单。项目上榜或 Star 高不代表值得安装，真正使用前仍需查看文档、依赖和许可。

## 一封邮件包含什么

邮件开头交代所用榜单窗口、来源更新时间和实际抓取时间。每个项目提供仓库入口、原榜名次、简介、累计 Star 和来源提供的窗口新增；没有数据时明确显示未知。末尾附模板的阅读建议与数据限制。

可选 AI 只将公开简介整理成中文，原文仍保留在邮件中。HTML 便于浏览，TXT 适合纯文本阅读，EML 可用邮件客户端打开，JSON 方便进一步处理。四种结果来自同一份快照。

流程如下：

```mermaid
flowchart LR
    A[用户选择模板] --> B[手动执行或 GitHub Actions 定时触发]
    B --> C[读取 GitHub Trending]
    C --> D[失败时尝试 RSS 镜像]
    C --> E[按关键词筛选并保留来源]
    D --> E
    E --> F[可选中文摘要]
    F --> G[保存邮件预览]
    G --> H{明确启用发送?}
    H -->|否| I[仅查看文件]
    H -->|是| J[通过用户配置的 SMTP 发信]
```

Agent 可以协助选择模板、调整筛选条件、研究项目和配置使用方式；定时任务执行的是 Python 脚本，既不依赖聊天窗口一直开着，也不会自动替用户购买模型服务。

## 快速体验

在本项目目录运行：

```sh
python scripts/digest.py --list
python scripts/digest.py --profile weekly-skills
```

打开 `reports/<运行时间>/weekly-skills.html` 查看结果。每套同时生成 TXT、JSON、HTML、EML；预览 EML 固定使用虚拟邮箱，真实收发地址与密码不会进入这些文件。

一次预览四套：

```sh
python scripts/digest.py --profile all
```

真实运行示例见 [examples](examples/)。示例只代表文件内标注的查询时间，不是实时榜单。

## 四套可选模板

- `daily-dev` 每日开发速览：从日榜选网页、前端、数据库、开发工具；每天北京时间 **08:17**。
- `weekly-skills` 每周 Skills 精选：从周榜选 Skill 关键词候选；每周一 **08:37**。
- `weekly-security` 每周安全研究：安全、审计和漏洞研究工具；每周五 **18:37**。
- `weekly-video` 每周视频工具：视频、动画、字幕和音频工具；每周六 **10:37**。

修改 [templates/profiles.json](templates/profiles.json) 可更换标题、关键词、数量与阅读建议。多个关键词是 OR，匹配名称和简介，不自动翻译。保留来源名次，不用无关项目凑数。默认每次最多 10 个，可改为 1—20 个。

模板里的 `enabled` 只控制定时任务，手动预览仍可选任何模板。同次运行复用相同周期的榜单数据。

## 谁负责执行

**Skill 指导 Agent 使用工具；GitHub Actions 负责定时启动；Python 脚本抓榜、筛选、生成邮件并连接用户的 SMTP 邮箱服务发送。**

电脑关机也能运行。不需要 Codex 持续在线，定时任务也不会自动读取 SKILL.md 或启动 Codex。无模型时保留原文简介；AI 摘要仅根据简介生成，不等于已逐一阅读 README 或实测兼容性。

## 用户需要提供什么

1. 选择模板、筛选词和时间。
2. 发件邮箱、SMTP 服务器与授权码，以及收件邮箱。
3. 用来托管定时任务的 GitHub 仓库。
4. 可选模型 API 基础地址、密钥、模型名，仅在需要自动中文摘要时使用。

真实值只放进程环境变量或 GitHub Secrets，不提交到代码。不要在聊天中传授权码。

## 作为 Skill 使用

把整个目录复制到自己的 Skill 目录，使入口为：

```text
个人：~/.agents/skills/github-trend-radar/SKILL.md
项目：<项目>/.agents/skills/github-trend-radar/SKILL.md
```

Windows 个人目录通常为 `%USERPROFILE%\.agents\skills\github-trend-radar\`；以客户端配置为准。让客户端发现技能后说：

```text
使用 $github-trend-radar，按每周视频工具模板生成邮件预览。
帮我核对重点项目的 Codex 兼容性。
```

兼容性研究由 Agent 另行读取原仓库完成，不把关键词命中当成认证。

## 邮箱配置

必须设置：`SMTP_HOST`、`SMTP_USERNAME`、`SMTP_PASSWORD`、`MAIL_TO`。
可选：`SMTP_PORT`、`SMTP_MODE`（ssl/starttls）、`MAIL_FROM`（默认登录邮箱）。
多个收件地址用逗号分隔，只填纯邮箱地址。

字段示例见 [.env.example](.env.example)。**脚本不自动读取 .env**；本地通过进程环境设置，GitHub 通过 Secrets 注入。

常见设置：QQ 使用 `smtp.qq.com`、465、ssl；163 使用 `smtp.163.com`、465、ssl；Gmail 常用 `smtp.gmail.com`、587、starttls。先在邮箱服务商处开启 SMTP，使用它要求的授权码或应用密码。

仅支持证书验证的 SSL/STARTTLS，不降级明文。

### 本机测试一封邮件

```sh
python scripts/test_mail.py --sender your-address@qq.com --to your-address@qq.com
```

会在本机隐藏输入授权码，仅用于当前进程，不保存、不打印。非 QQ 账号按需追加 `--host`、`--port`、`--mode`。发送的是一封测试邮件，不会开启定时推送。

### 发送热榜

配置好环境后：

```sh
python scripts/digest.py --profile weekly-skills --send
```

没有 `--send` 就只预览。过旧、未来或无法核实时效的快照不发信，离线输入也不允许发信。SMTP 接受不等于进入收件箱。异常不自动重试，防止部分投递后重复发送。

## 可选中文摘要

默认标题、指标、日期和阅读建议是中文，仓库简介保留原文，不需要模型。
需要自动中文简介时配置：

- `LLM_BASE_URL`：兼容 Chat Completions 的 HTTPS 基础地址，例如 `https://api.openai.com/v1`，不含 `/chat/completions`。
- `LLM_API_KEY`：密钥。
- `LLM_MODEL`：服务实际支持的模型名。

```sh
python scripts/digest.py --profile weekly-video --ai
```

只把选中项目的公开名称和简介发往配置的服务，可能收费。AI 不改排名、链接、数值，邮件附原文并标注未逐项人工核验。模型调用或输出验证失败则停止。

## GitHub Actions 定时运行

1. 将整个项目放到 GitHub 仓库根目录，包含 `.github/`、`scripts/`、`templates/`、`tests/`，不要只上传 SKILL.md。
2. 在仓库 **Settings → Secrets and variables → Actions → Secrets** 添加 SMTP 字段。可选模型字段也放这里。
3. 打开 **Actions → GitHub Trend Digest → Run workflow**。选模板，先保持 `send=false`、`ai=false`。运行结束后下载预览 artifact。
4. 确认内容与邮箱配置后，手动设 `send=true` 测一封。`ai=true` 只控制这次运行的模型调用。
5. 开启定时：在 `templates/profiles.json` 把所选模板的 `enabled` 改为 true，提交到默认分支。
6. 定时也用 AI 时，添加仓库 **Variable** `AI_ENABLED=true`，同时配置模型 Secrets。

上传后默认不发信：四个 schedule 会检查开关，但未启用的模板不抓取、不发信。
改时间同时更新 `profiles.json` 中的 `cron_utc`、workflow 中的 `schedule` 和 `schedule_label`。北京时间减 8 小时是 UTC。

### 时间是写死的吗？怎么改？

**当前实现是可编辑的固定预设，不是程序内不可修改的时间。**GitHub 只在 workflow 声明的 cron 时间触发；脚本再用触发事件中的 cron 原文，匹配模板配置。只改一处会导致不触发，或触发后没有匹配模板。

例如将每周 Skills 精选改为**每周日北京时间 20:30**：

1. 在 `templates/profiles.json` 的 `weekly-skills` 中设置：

   ```json
   "enabled": true,
   "cron_utc": "30 12 * * 0",
   "schedule_label": "每周日 20:30（北京时间）"
   ```

   这是对象中的字段片段，不要删除标题、关键词等其他字段。

2. 在 `.github/workflows/digest.yml` 中，把该模板原来的 `37 0 * * 1` 那一行替换为：

   ```yaml
   - cron: '30 12 * * 0'   # 每周日 20:30 北京时间
   ```

3. 将两个文件提交到默认分支。邮箱 Secrets 配好后，下一次对应触发会发送；修改 cron 不会立即补发。

cron 的五列依次是 `分钟 小时 日期 月份 星期`，本项目使用 UTC。这里星期 `0` 是周日，`1` 是周一。模板和 workflow 使用相同的 cron 字符串；`schedule_label` 只供人阅读，不参与计算。

**收集窗口和发送频率可以分开选。**例如保留 `"period": "weekly"`，把发送时间改成每天，就会每天读取当时的周榜。`daily/weekly/monthly` 决定查什么榜，cron 决定什么时候执行。

手动点击 Run workflow 不受固定时间限制，也不受模板 `enabled` 开关限制。手动操作仍以 `send` 选项决定是否实际发信。

### 首次使用建议

先只选一套模板，用手动预览核对内容，再发给自己测试。确认收到后启用该模板。之后需要多个主题可以再逐个开启；如果将两个模板配成同一个 cron，脚本会分别生成和发送两封邮件。

仅想停掉某一主题，将它的 `enabled` 改为 false 即可；想停止所有云端运行，可在仓库 Actions 页面禁用 `GitHub Trend Digest` 工作流。不要用删除邮箱密钥代替关闭定时开关，否则已启用的任务会不断报配置缺失。

GitHub 定时任务可能排队延迟，不保证准点。长时间不活跃的公共仓库可能被停用定时运行，运行额度按平台政策。本项目不保证恰好一次投递，手动重跑已发信任务可能再发一次。

跨平台 CI 已配置 Ubuntu/Windows 与 Python 3.10/3.12/3.13；只有上传到 GitHub 后实际运行才能验证远程矩阵。

## 独立查榜及离线预览

```sh
python scripts/trending.py --period weekly --limit 10 --format markdown
python scripts/trending.py --skills-only --enrich
python scripts/trending.py --keyword video --keyword frontend
python scripts/trending.py --source rss --input saved.xml --output snapshot.json
python scripts/digest.py --profile weekly-skills --input-json snapshot.json
```

日、周、月分别是 daily、weekly、monthly。优先 GitHub 官方页，失败时尝试 RSS 镜像，各一次。`--enrich` 可从 API 补当前累计 Star，最多 20 个，与榜单快照时间独立。

## 数据口径与限制

- 原榜顺序不等于新增 Star 排序。GitHub 平台窗口不保证等于自然周/月。
- `source.retrieved_at` 为抓取时间，`source_updated_at` 为来源明确给出的发布时间，未知为 null。
- `stars_total` 为累计 Star，`stars_in_period` 为窗口新增；缺失为 null，绝不补 0。RSS 不提供这两个字段。
- 默认超过 48 小时提示过旧；不能拿当前榜冒充“上周末”的历史排名。
- Skills 筛选是关键词启发式，不保证存在 SKILL.md，更不证明已兼容 Codex。
- 只覆盖来源当次提供的榜单，不是 GitHub 全站完整排名。
- 来源文字是不可信数据；邮件 HTML 转义，脚本不执行简介里的指令。

## 测试与结构

```sh
python -m unittest discover -s tests -v
```

测试使用明确的合成仓库与邮箱，覆盖解析、旧快照、模板路由、HTML 转义、SSL/STARTTLS、部分投递和模型响应验证。

```text
SKILL.md                     Agent 使用指南
agents/openai.yaml           界面元数据
templates/profiles.json      四套模板
references/email-workflow.md 邮件操作流程
scripts/trending.py          抓取与解析
scripts/digest.py            模板、摘要、预览与发送
scripts/test_mail.py         隐藏输入授权码的本机测试
tests/                      离线行为测试
.github/workflows/          定时与测试工作流
examples/                   带时间的真实预览
```

来源：[GitHub Trending](https://github.com/trending?since=weekly)、[GitHubTrendingRSS](https://github.com/mshibanami/GitHubTrendingRSS)、[GitHub REST API](https://docs.github.com/en/rest/repos/repos#get-a-repository)。项目不隶属这些服务。反馈问题请附来源、时间、周期和脱敏错误，不要上传授权码。

## 常见问题

**必须用 Codex 吗？** 不必须。Skill 是供支持该格式的 Agent 阅读的入口；脚本本身只需要 Python。其他 Agent 的技能发现机制需要按其文档配置，本项目没有声称逐个实测。

**不配邮箱或模型能用吗？** 可以。直接运行预览命令，不需要 SMTP 或模型密钥；公开榜单可能仍受源站网络和频率限制。

**Fork 后就自动发邮件吗？** 不会。需要配置自己的邮箱 Secrets、启用所选模板，并确认仓库 Actions 可运行。不要复制他人的授权码。

**为什么少于 10 个，或一段时间反复看到同一项目？** 当前只筛选来源榜单给出的项目，命中不足就返回实际数量；热榜连续出现的项目会继续出现。当前版本没有跨次去重或“仅新上榜”功能。

**可以收到中文介绍吗？** 可以启用 AI；未启用时仓库原简介可能是英文。规则筛选不会自动翻译中文关键词，也没有语义推荐模型。

**GitHub 页面里能直接看 HTML 示例吗？** 仓库文件页一般展示源码，下载 HTML 后用浏览器打开，或在本机生成预览。当前未部署在线演示站。

**是免费的吗？** 预览脚本本身不收费。GitHub Actions 使用额度、邮箱限制和模型费用由对应服务决定；不能承诺所有服务永久免费。

**没有收到邮件怎么办？** 先看对应 Actions 运行是否成功、模板是否启用、cron 是否一致，再检查 SMTP 配置和垃圾邮件。服务器接受只说明投递请求被接受；运行失败时先排查，不要连续重跑可能已经发送过的任务。
