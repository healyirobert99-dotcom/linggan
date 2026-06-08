# GitHub 灵感雷达 Lite V0.2.1

面向非专业程序员、AI 学习者和 vibe coding 用户的 GitHub 项目发现工具。它从 GitHub Search、GitHub Trending、Trendshift、OpenAlternative、Hacker News Show HN 和本地 seeds 中收集候选项目，经过过滤、评分、LLM 中文科普和分区选择，生成 Markdown/HTML 灵感日报。

## 安装

```bash
pip install -r requirements.txt
python main.py init
```

配置 `.env`：

```env
GITHUB_TOKEN=
LLM_API_KEY=
LLM_BASE_URL=
LLM_MODEL=
```

环境变量优先于 `config.yaml`。未配置 LLM 时可使用 `--no-llm` 做规则候选扫描。

## 使用

```bash
python main.py discover
python main.py discover --mode fast
python main.py discover --mode deep
python main.py discover --no-llm
python main.py discover --refresh
python main.py analyze https://github.com/owner/repo
```

模式：

- `fast`：40 原始候选 / 12 README / 5 LLM
- `normal`：80 原始候选 / 20 README / 8 LLM
- `deep`：150 原始候选 / 40 README / 15 LLM

参数：

- `--no-llm`：跳过 DeepSeek，仅输出规则候选和待复核项目
- `--refresh`：强制刷新 README 与 LLM 缓存

## 报告结构

日报输出到 `reports/`：

- `reports/YYYY-MM-DD-HHMMSS.md`
- `reports/YYYY-MM-DD-HHMMSS.html`，当 `reports.generate_html: true` 时生成

分区：

- 今日重点推荐
- 轻量浏览灵感
- 经典但值得补课
- 候补可看
- 待复核项目
- 未入选但可记录

## Seeds

手动候选放在：

```text
data/seeds/manual_repos.txt
data/seeds/openalternative_repos.txt
data/seeds/trendshift_repos.txt
data/seeds/showhn_repos.txt
```

每行一个 GitHub 仓库 URL。外部来源抓取失败时，seeds 是稳定回退机制。

## 缓存

- README 缓存：默认 7 天，且 `pushed_at` 未变化
- LLM 缓存：默认 7 天，且 `pushed_at` 未变化

配置在：

```yaml
cache:
  readme_ttl_days: 7
  llm_ttl_days: 7
```

## 边界

本工具用于学习、项目发现和灵感整理，不构成投资建议。投资相关项目只用于学习信息聚合、数据处理和报告生成思路，不用于直接投资决策。
