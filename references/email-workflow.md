# 邮件工作流

## 选择模板

`python scripts/digest.py --list` 显示四套模板。`daily-dev` 每日开发速览、`weekly-skills` 每周 Skills 精选、`weekly-security` 每周安全研究、`weekly-video` 每周视频工具。

让用户选需要的模板，可修改标题、简介、关键词、数量和阅读建议。所有模板初始 `enabled: false`。模板时间和内容均可替换，不能把某个用户的邮箱和密钥写成通用默认值。

## 预览

```sh
python scripts/digest.py --profile weekly-skills
python scripts/digest.py --profile all
```

每次在 `reports/<UTC运行时间>/` 保存 JSON、TXT、HTML、EML。EML 使用虚拟地址，不含真实收件人。`--input-json snapshot.json` 可离线预览，周期须匹配；离线模式不允许发信。

默认不调用模型。用户希望自动中文摘要时，解释公开名称和简介会发送给其配置的模型服务，可能产生费用。配置 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL` 后使用 `--ai`。保留原简介、链接、排名和数值，不能推断未核对的兼容性与效果。模型失败停止，不发信。

## 邮箱与权限

所有真实邮箱、SMTP 授权码及模型密钥从进程环境变量或 GitHub Secrets 读取，字段见 [../.env.example](../.env.example)。示例文件不自动加载。禁止把真实值写进项目文件、命令参数或公开案例。

发信前应已获得对收件人和内容范围的授权。授权定时推送后不逐次重复确认。明确启用 `--send` 才会发送，配置缺失、快照过旧或无法核实时效则停止。仅支持带证书验证的 SSL、STARTTLS。

本机单封测试 `scripts/test_mail.py` 通过隐藏输入读取授权码，不保存。SMTP 接受不代表送达收件箱，用户确认收到才能称为端到端通过；发送出错不自动重试，避免部分投递后重复发信。

## 定时

GitHub 仓库根目录需要整个项目，包括 `.github/`、`scripts/`、`templates/`、`tests/`。按 README 配置 Secrets，先手动预览，再手动发信。

开启定时：用户选定模板后将 `enabled` 改为 true，推送到默认分支。改时间时同时更新模板的 `cron_utc`、`.github/workflows/digest.yml` 的 schedule 和显示时间标签。北京时间减 8 小时是 UTC；GitHub 不保证准点执行。定时启用 AI 还需要仓库变量 `AI_ENABLED=true`。

查询热榜不意味着授权创建仓库、对外发布、设置 Secrets 或开启持续发送；按用户实际要求推进。
