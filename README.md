# 科技简报

每天自动生成一份可直接对外发布的科技简报：**开源新项目 / 技术热帖 / AI 新论文**。

三个数据源全是公开接口，只聚合标题、链接与摘要，不搬运正文；是否涉及相关资质请自行核实。Python 标准库实现，零第三方依赖。

## 数据源

| 分类 | 接口 | 说明 |
| --- | --- | --- |
| 开源新项目 | GitHub Search API | 近 7 天新建仓库，按 star 排序，自动跳过 `awesome-*` 列表 |
| 技术热帖 | Hacker News Firebase API | 抓 TOP 榜单前 15 条，过滤掉低于分数阈值的，按热度重排 |
| AI 新论文 | arXiv API | `cs.AI` / `cs.LG` / `cs.CL`，按提交时间倒序，摘要截断到 240 字 |

单个源失败不影响出稿，失败原因会记进简报末尾的脚注；三个源全挂才判定失败（返回码 2）并推送告警。

## 产出

```
daily/YYYY-MM-DD.md     当日简报（Markdown）
table/科技简报.csv       累计表格（日期/分类/标题/链接/备注，UTF-8 BOM）
logs/run.log            运行日志
```

## 快速开始

```bash
git clone <你的仓库地址> && cd tech-brief
python3 fetch-tech.py                # 生成今天的
python3 fetch-tech.py --force        # 已存在也覆盖重写
python3 fetch-tech.py --date 2026-12-14
```

同一天重复运行默认跳过；CSV 按日期先删后写，不会产生重复行。

## 可调项

配置集中在脚本顶部的 `CONFIG` 字典，改完即生效，没有额外配置文件：

| 键 | 默认 | 说明 |
| --- | --- | --- |
| `github_days` | 7 | 「新项目」的时间窗口（天） |
| `github_limit` | 8 | 最终条数，实际会多抓一倍再截断 |
| `hn_scan` | 15 | 扫 TOP 榜前多少条 |
| `hn_min_score` | 80 | 低于该分数的热帖丢弃 |
| `hn_limit` | 8 | 热帖最终条数 |
| `arxiv_categories` | `cs.AI, cs.LG, cs.CL` | 论文分类 |
| `arxiv_limit` | 8 | 论文条数 |
| `arxiv_abstract_chars` | 240 | 摘要截断长度 |
| `webhook` | 空 | 三源全挂时的告警地址，支持飞书 / 企业微信 / 钉钉，留空不推送 |

> GitHub Search API 未认证时限制 10 次/分钟，本脚本每次只发 1 个请求，正常使用不会触发限流。

## 定时运行

> 路径约定：Linux 统一部署在 `/opt/tech-brief`，Windows 统一放在 `D:\tech-brief`，下文示例按此约定书写。


Linux cron（每天 08:30）：

```cron
30 8 * * * /opt/tech-brief/run-daily.sh
```

systemd timer：

```ini
# /etc/systemd/system/tech-brief.service
[Unit]
Description=科技简报生成

[Service]
Type=oneshot
WorkingDirectory=/opt/tech-brief
ExecStart=/usr/bin/python3 fetch-tech.py
```

```ini
# /etc/systemd/system/tech-brief.timer
[Unit]
Description=每天 08:30 生成科技简报

[Timer]
OnCalendar=*-*-* 08:30:00
Persistent=true

[Install]
WantedBy=timers.target
```

Windows 计划任务：

```powershell
$act = New-ScheduledTaskAction -Execute "python" -Argument "fetch-tech.py" `
       -WorkingDirectory "D:\tech-brief"
$trg = New-ScheduledTaskTrigger -Daily -At 08:30
Register-ScheduledTask -TaskName "科技简报-每日生成" -Action $act -Trigger $trg
```

## 发布注意

- 每条都保留指向原站的链接，不要把摘要改写成看起来像自己采写的稿子
- 引用论文图表要看论文自身许可（多数 CC BY，少数保留权利）
- 数据版权归各项目作者、发帖人与论文作者，本工具只做聚合

## 使用范围与免责

- 本项目是通用的公开信息聚合工具，只读取 GitHub / Hacker News / arXiv 的公开接口，不针对任何特定平台设计，不含绕过访问控制、身份认证、风控或配额限制的功能。
- 使用时请遵守各接口的调用规则与配额、控制请求频率，不得用于批量刷量、绕过限制、未授权访问他人系统或任何违法违规用途。
- 代码按 MIT 许可「按原样」提供，作者不对使用者的具体用途、使用后果及第三方主张承担责任。
- 如发现有人将本项目用于违法用途，欢迎通过 issue 告知；作者保留停止维护相关功能、拒绝为特定用途提供支持的权利。

## 许可证

- **代码**：MIT，见 [LICENSE](LICENSE)。
- **聚合内容**：arXiv 的标题、作者、摘要属描述性元数据，按 CC0 可自由使用；GitHub 与 Hacker News 的标题、描述、链接版权归各自作者，本项目只做引用并保留原站链接，不复制正文。
- **数据不入库**：`daily/`、`table/`、`logs/` 均在 `.gitignore` 中，仓库只包含代码。
- **接口约束**：arXiv 限制每 3 秒 1 个请求且单连接、GitHub 未认证 10 次/分钟，本脚本每次运行各只发 1 个请求；不对任何数据源主张背书关系。

## 配套项目

同系列的 [daily-news-60s](https://github.com/xxyh2/daily-news-60s) 负责「60 秒读懂世界」要闻抓取，与本项目互不依赖，可各自独立部署。
