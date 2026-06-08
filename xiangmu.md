# GitHub 灵感雷达 Lite 项目档案

> 更新时间：2026-06-06  
> 当前版本：V0.3.0（12 项上限 + 头脑风暴 + 投资研究评分）  
> 项目目录：`C:\Users\wanyu\Documents\New project`

## 1. 项目定位

GitHub 灵感雷达 Lite 是一个面向非专业程序员、AI 学习者和 vibe coding 用户的命令行项目发现工具。

核心价值：从 GitHub 海量仓库中筛选有创意、有启发、可改造的个人小工具，用给小白科普的语言解释项目，帮助用户建立 AI 时代的项目嗅觉。

用户画像：

- 非程序员出身，但有计算机基础（会用命令行、配过 API Key、装过 Docker）；
- 正在学习 AI Agent 和 vibe coding（用自然语言+AI 写代码）；
- 经常让 DeepSeek / Codex 帮助审查和改造 GitHub 项目；
- 关注股票投资信息分析；
- 喜欢把开源项目改造成自己的小工具；
- 不希望被模型训练框架、底层基础设施和复杂企业平台淹没。

## 2. CLI 命令

```bash
python main.py init                              # 初始化配置、目录和数据库
python main.py discover                          # normal 模式：80 候选 / 20 README / 8 LLM
python main.py discover --mode fast              # fast 模式：40 候选 / 12 README / 5 LLM
python main.py discover --mode deep              # deep 模式：150 候选 / 40 README / 15 LLM
python main.py discover --no-llm                 # 跳过 DeepSeek，仅规则评分
python main.py discover --refresh                # 强制重新拉取 README 和 LLM
python main.py discover --debug-run              # 调试运行：生成报告但不写最近推荐历史
python main.py discover --ignore-dedup           # 本次忽略最近推荐去重
python main.py reset-recent --yes                # 清空 last_recommended_at，不删除仓库基础信息
python main.py analyze https://github.com/owner/repo   # 单仓库分析
```

## 3. 发现流程

```text
多渠道收集候选（GitHub Search + Trending + Trendshift + OpenAlternative + Show HN + Seeds）
→ 合并重复仓库与来源
→ 最近推荐去重（30 天）
→ 硬排除（负面关键词、投资风险、低质量信号）
→ 候选优先级排序（优先非搜索来源、潜力项目）
→ 拉取 README（缓存 7 天内的旧结果）
→ README 风险过滤
→ 规则评分 + 类别映射 + 新鲜度评分
→ LLM 中文科普解读（缓存 7 天内的旧分析）
→ 最终分数和动作校准（投资信息工具降级、交易风险排除、tech-layer 降级）
→ 分区选择（重点推荐/轻量浏览/股票投资信息观察/经典补课/候补可看）
→ 双层阅读报告（快速判断 + 详细科普）
→ Markdown + HTML 日报 + SQLite 保存
```

## 4. 运行模式

| 模式 | 命令 | 候选上限 | README 上限 | LLM 上限 | 用途 |
|------|------|---------|-------------|---------|------|
| fast | `--mode fast` | 40 | 12 | 5 | 日常快速浏览 |
| normal | 默认 | 80 | 20 | 8 | 正式日报 |
| deep | `--mode deep` | 150 | 40 | 15 | 深度挖掘 |

附加参数：

| 参数 | 作用 |
|------|------|
| `--no-llm` | 跳过 LLM，仅规则评分输出候选清单 |
| `--refresh` | 强制刷新，不使用 README/LLM 缓存 |
| `--debug-run` | 生成 debug 报告，不更新 `last_recommended_at`，不污染正式推荐历史 |
| `--ignore-dedup` | 本次运行忽略最近推荐去重，报告中标记“本次忽略去重” |
| `reset-recent --yes` | 清空最近推荐时间，保留仓库基础信息；不带 `--yes` 只提示确认 |

## 5. 缓存机制

| 缓存类型 | TTL | 条件 |
|---------|-----|------|
| README 缓存 | 7 天 | `pushed_at` 未变化 |
| LLM 分析缓存 | 7 天 | `pushed_at` 未变化 |

配置：

```yaml
cache:
  readme_ttl_days: 7
  llm_ttl_days: 7
```

## 6. 报告结构（7 区双层阅读）

```
# GitHub 灵感雷达日报
## 今日概览
## 一、今日重点推荐        → 快速判断 + 完整 12 节详细科普
## 二、轻量浏览灵感        → 快速判断 + 完整 12 节详细科普
## 三、股票投资信息观察    → 投资视角 + 完整 12 节详细科普
## 四、经典但值得补课      → 快速判断 + 完整 12 节详细科普
## 五、候补可看            → 快速判断 + 一句话
## 六、待复核项目          → LLM 失败/类型偏技术库，下次重分析
## 七、未入选但可记录      → 仅项目名 + 分数 + 原因
```

### 双层阅读结构

每个项目包含：

1. **快速判断**（blockquote）：一句话告诉用户值不值得看，站在用户角度判断
2. **详细科普**（12 节）：
   - 这个项目到底是什么？（类比解释）
   - 它解决了什么痛点？
   - 举一个你能理解的使用场景（绑定用户画像）
   - 它大概怎么工作？（三步以内解释）
   - 普通人能不能直接用？（上手难度 + 推荐方式）
   - 它对你有什么意义？（结合个人偏好）
   - 可以怎么改造成你的工具？（2-4 个具体方向）
   - 头脑风暴：这个项目还能启发出什么应用？
   - 不适合投入太多的原因
   - 风险与注意事项
   - 我的建议（立即体验 / 看 README / 收藏观察 / 只学习想法 / 轻量浏览）
   - 三句话总结

## 7. 推荐分区门槛

### 今日重点推荐（3 个名额）
- `final_score >= 75` + `llm_success` + `llm_score >= 75`
- 通过 `_is_focus_worthy()` 检测：需 2/5 项（有 Demo/低难度/可改造/非技术库/10 分钟能理解）
- 技术层项目（SDK/framework/compression layer/token optimizer）除非同时有 homepage + end-user 信号，否则硬阻断
- 优先 product_tool / desktop_app / web_app / content_tool / browser_extension；ai_capability 默认不进重点推荐，除非当天没有合格产品型项目

### 轻量浏览灵感（5 个名额）
- LLM 成功 + 非暂不推荐
- `final_score >= 60` 或 `source_score >= 8` 且 `rule_score >= 65`
- 例外：`rule_score >= 75` + `final_score >= 70` + 高可信来源 的 LLM 失败项目可进入（标记警告）
- 用于承接 headroom 这类有启发但偏 AI 能力组件/开发能力组件的项目

### 经典补课（2 个名额）
- `popularity_type == "hot"` + `final_score >= 65` + `freshness_score < 8`
- 必须 LLM 成功 + 非暂不推荐
- PaddleOCR、Dify、Open WebUI、Excalidraw、AppFlowy 这类成熟项目优先进入经典补课，不作为今日新发现

### 候补可看（不限）
- `final_score >= 75` + LLM 成功 + 非高风险
- 纯粹因名额限制未进主区的高分项目

### 股票投资信息观察（2 个名额）
- `final_score >= 50` + `llm_success` + 非高风险
- 接收投资信息工具、研究框架、回测学习工具、数据看板、投资复盘工具、OpenBB/AkShare/Tushare/yfinance 类数据工具
- 推荐动作只能是：`看 README`、`轻量浏览`、`收藏观察`、`只学习想法`、`体验 Demo`
- 分区固定声明："本项目只用于学习信息收集、数据处理、研究框架、回测表达或复盘方法，不构成投资建议，不作为实盘买卖依据。"

### 交易风险项目
- 命中 trading bot、auto trading、signal group、profit guarantee、guaranteed return、win rate marketing、pump signal、crypto trader、forex bot、high frequency trading、buy signal、sell signal、paid signal、跟单、实盘收益诱导、自动下单 等关键词，直接硬排除或进入高风险记录
- `freqtrade` 等自动交易项目只作为排除测试样本，不进入正式日报
- 风险声明自动追加："本项目只用于学习信息收集、数据处理、研究框架、回测表达或复盘方法，不构成投资建议，不作为实盘买卖依据。"

## 8. 信息来源

| source_type | 名称 | 来源分 | 状态 |
|---|---|---|---|
| `github_search` | GitHub Search API | 0 | 启用 |
| `github_trending` | GitHub Trending | 3 | 启用 |
| `trendshift` | Trendshift.io | 8 | 启用 |
| `openalternative` | OpenAlternative.co | 8 | 启用 |
| `hackernews_showhn` | HN Show HN | 10 | 启用 |
| `manual` | Seeds 文件 | 3 | 可用 |

来源分上限 20 分，多来源命中额外 +5 可信度分。

## 9. 过滤与评分

### 硬排除（filters.py）
- 最近 30 天已推荐
- 低影响力归档仓库（archived + stars < 5000）
- 普通 fork（stars < 1000）
- 描述为空或过短（< 20 字符）
- 命中负面关键词（crypto token / erc20 / nft marketplace / casino / gambling / malware / phishing）
- 命中投资风险关键词（trading bot / auto trading / profit guarantee 等）
- 超过一年未更新
- GitHub Search 来源且 stars < 30（趋势/产品/Show HN/seeds 来源例外）
- README < 100 字符
- README 主要是占位内容（wip / todo / coming soon）

### 规则评分（scorer.py）
- 兴趣类别匹配度（max 30）
- 活跃度（15/12/8/4/0 分段）
- README 完整度（10 + 关键词奖励）
- 实用入口（homepage/demo/screenshot）
- 非程序员友好度（homepage + end-user terms + 截图 + 安装指引 - heavy terms）
- 规模信号（log10 缩放，max 20）
- 灵感加分（max 15）
- 来源评分（max 20）
- 新鲜度评分（max 15）
- 框架/基础设施降权
- 通用降权（>50000 stars / starter-template / awesome-list / 测试页）
- 项目形态识别 project_shape：product_tool / browser_extension / desktop_app / web_app / ai_capability / developer_tool / infra_library / content_tool / finance_tool

### 类别映射（scorer.py）
`CATEGORY_MAPPINGS` 22 条规则，根据 README/描述关键词将"其他"映射到正确类别：
- documenso/electronic signature → 自动化办公与文档处理
- wasm/runtime/swift binding → 技术库/其他
- meeting assistant/transcription → 创意型小工具
- portfolio tracker/market data → 股票投资与信息分析
- document qa/rag/research assistant → AI 学习与知识管理

## 10. LLM 解读

### Prompt 设计（llm_client.py）
- 角色：面向非程序员的 GitHub 项目科普作家
- 语言：给小白科普，禁止技术摘要
- 术语解释：MCP/RAG/CLI/API/Docker/token/自托管 必须在括号内解释
- 场景要求：必须结合用户画像写具体使用场景
- 投资类：禁止暗示可直接做投资决策
- 输出格式：JSON，包含 12 个详细科普字段 + investment_perspective + quick_judgment + 旧简要字段

### LLM 结果处理
- 三态推荐：`recommended` / `not_recommended` / `unknown`
- 六维评分：creativity / adaptability / friendliness / ai_value / interest_match / risk_control
- `final_score = rule_score * 0.6 + llm_score * 0.4`（LLM 成功）
- `final_score = min(rule_score * 0.65, 65)`（LLM 失败/跳过）

### 动作校准
| 规则 | 效果 |
|------|------|
| LLM 明确不推荐 | → 暂不推荐 |
| 投资信息工具 + 立即体验 | → 看 README + 追加风控声明 |
| 自动交易/买卖信号/收益承诺 | → 硬排除或暂不推荐 |
| 潜力项目 + 非指定动作 | → 收藏观察 |
| 立即体验 + 无轻量体验信号 | → 看 README |

## 11. 数据持久化

数据库：`data/radar.db`（SQLite）

| 表 | 用途 |
|---|---|
| `repositories` | 仓库元数据、来源、评分、LLM 解读、推荐状态、缓存字段 |
| `reports` | 历史日报 Markdown |
| `preferences` | 兴趣配置预留 |

关键缓存字段：
- `readme_text`：README 正文（用于缓存）
- `detailed_report`：完整 11 节科普正文（用于缓存）
- `quick_judgment`：快速判断文本
- `pushed_at`：用于判断缓存是否失效
- `last_recommended_at`：正式推荐历史；`--debug-run` 和 `runtime.debug_mode: true` 不更新该字段

## 12. 代码结构

```text
main.py                  CLI 入口（argparse，4 个子命令）
config.yaml              用户配置
.env                     凭证（不提交 Git）
app/
├── analyzer.py          主流程：discover/analyze_url/分区选择/质量闸门/缓存/计时
├── config.py            默认配置 + 模式预设 + 环境变量加载
├── database.py          SQLite：schema 自动迁移 + 保存 + 缓存查询
├── filters.py           硬排除 + README 过滤
├── github_client.py     GitHub API（搜索/核心 API 独立限流）
├── llm_client.py        DeepSeek prompt + 解析 + fallback
├── models.py            Repository dataclass（40+ 字段）
├── report_generator.py  双层阅读模板（含投资信息观察分区）
├── scorer.py            规则评分 + 类别映射 + 技术层检测
└── sources.py           多渠道数据源 + seeds + 来源合并
data/
├── radar.db             SQLite 数据库
└── seeds/               手动候选仓库 + 经典补课池
reports/                 日报输出目录（.md + .html）
```

## 13. 配置要点

```yaml
github:
  max_search_keywords_per_category: 5   # 每类别搜索关键词数

mode_presets:                           # 运行模式预设
  fast:  {max_raw_candidates: 40, max_filtered_candidates: 12, max_llm_candidates: 5}
  normal: {max_raw_candidates: 80, max_filtered_candidates: 20, max_llm_candidates: 8}
  deep:  {max_raw_candidates: 150, max_filtered_candidates: 40, max_llm_candidates: 15}

cache:
  readme_ttl_days: 7
  llm_ttl_days: 7

runtime:
  debug_mode: false       # true 时 discover 默认不更新最近推荐历史

recommendation:
  focus_limit: 3           # 重点推荐最多 3 个
  inspiration_limit: 5     # 轻量浏览最多 5 个
  classic_limit: 2         # 经典补课最多 2 个
  report_browse_limit: 6   # 总浏览上限
  min_rule_score: 60
  min_final_score: 70

preferences:                # 5 个兴趣方向 + 权重 + 关键词
  - name: "创意型小工具"       weight: 30
  - name: "AI Agent 与工作流工具" weight: 20
  - name: "股票投资与信息分析"   weight: 20
  - name: "AI 学习与知识管理"    weight: 20
  - name: "自动化办公与文档处理"  weight: 10
```

## 14. 已知问题

1. **GitHub Trending 链接提取**可能抓到导航链接，需加强正则过滤
2. **搜索 API 配额**：每次 50 个搜索查询，authenticated 用户 30/min，需分两批或降低频率
3. **非 GitHub 来源**依赖第三方页面抓取，不可控时可回退 seeds
4. **搜索关键词匹配偏窄**：部分有质量的项目因关键词不匹配被漏掉
5. **日间报告多样性不稳定**：搜索结果受 GitHub API 当天状态影响
6. **LLM 输出偶发缺字段**：已对 `llm_score` 空值做容错，但内容质量仍取决于模型返回稳定性

## 15. 版本历史

| 版本 | 日期 | 核心变更 |
|------|------|---------|
| V0.1.0 | 2026-06-04 前 | 基础 CLI + 搜索 + 规则评分 + LLM + Markdown 报告 |
| V0.1.2 | 2026-06-05 | 质量闸门：LLM 失败降级、待复核分区、类别映射、排除原因细化、Google 限流修复 |
| V0.1.3 | 2026-06-05 | 小白科普版：LLM Prompt 重写为科普作家、11 节详解、术语括号解释 |
| V0.2.0 | 2026-06-05 | 多模式（fast/normal/deep）+ --no-llm + --refresh + 7 天 README/LLM 缓存 + 分步计时 |
| V0.2.1 | 2026-06-05 | 双层阅读结构（快速判断+详细科普）+ 候补可看分区 + 投资类安全加固 + tech-layer 硬阻断 |
| V0.2.2 | 2026-06-05 | 强化分类映射、技术库闸门、AI 编程助手安全动作、完整 11 节详细科普兜底 |
| V0.2.3 | 2026-06-05 | 微调细分类、模型类推荐动作、投资表达降风险、重点推荐 AI 编程工具多样性软约束 |
| V0.2.4 | 2026-06-05 | `--debug-run` / `--ignore-dedup` / `reset-recent` + 经典补课池 + 来源失败 seeds 诊断 + superpowers 分类修正 |
| V0.2.5 | 2026-06-05 | 新增 `project_shape`，限制 AI 能力组件占比，OpenAlternative seeds 扩至 30 条，产品型来源进入 LLM 候选配额 |
| V0.2.6 | 2026-06-05 | HTML 日报支持默认快速判断 + 折叠展开完整 11 节详细科普，顶部支持全部展开/全部收起 |
| V0.2.7 | 2026-06-05 | 新增 source_group/source_bias，接入 Selfh.st、Awesome Lists、Best of JS、Product Hunt seeds，预留 GitLab/Codeberg/SourceForge/Gitee/Reddit |
| V0.2.8 | 2026-06-06 | GitHub Search 遇到限流时等待 reset 后继续，增加查询间隔和重试配置，优先完成搜索 |
| V0.2.9 | 2026-06-06 | 拆分投资信息工具和交易风险项目，新增股票投资信息观察分区、finance seeds、投资类 LLM Prompt 和分区门槛 |
| V0.3.0 | 2026-06-06 | 入选上限提升到 12，新增头脑风暴小节，新增投资视角和 investment_research_score，放行研究框架/回测学习工具 |

## V0.3.0 修正说明

- 推荐项目上限提升：`max_projects: 12`、`report_browse_limit: 12`，normal 模式提升为 `README <= 30`、`LLM <= 12`。
- 每个正式推荐项目的详细科普从 11 节扩展为 12 节，新增 `头脑风暴：这个项目还能启发出什么应用？`。
- 头脑风暴固定输出：脑洞想法、真实场景、可以怎么做、为什么有价值、适合你现在做吗。
- 投资类项目额外显示 `投资视角：这个项目能给你什么启发？`，分析数据来源、分析框架、结果展示、投资思路启发、用户偏好关系和使用边界。
- 新增 `investment_research_score`：奖励明确数据来源、样例/截图、回测结果但不夸大收益、方法论说明、风险提示、多市场/自定义股票池、图表看板、复盘报告。
- 投资类高风险规则从“涉及 backtest 就保守”调整为“排除诱导交易”：自动交易、收益承诺、买卖信号、付费信号、跟单、实盘收益诱导、自动下单继续排除。
- 投资报告固定边界改为："本项目只用于学习信息收集、数据处理、研究框架、回测表达或复盘方法，不构成投资建议，不作为实盘买卖依据。"

## V0.2.9 修正说明

- 新增 `data/seeds/finance_repos.txt`，补充 OpenBB、yfinance、akshare、tushare、maybe、actual、ghostfolio 等投资信息工具候选。
- 新增 `finance_repos` 来源，来源分组为 `curated_list`，来源分用于提升投资信息工具进入 README/LLM 候选池的机会。
- 股票/投资项目拆成两类：
  - A 类：投资信息工具，可以进入日报，但必须强调只用于信息整理、数据处理、可视化、报告草稿和辅助复盘。
  - B 类：交易风险项目，如自动交易、买卖信号、收益承诺、加密货币投机，直接排除或暂不推荐。
- Markdown 报告新增 `## 三、股票投资信息观察`，每次最多 2 个；如果存在合格 `final_score >= 50` 的投资信息工具，至少尝试放入 1 个。
- 各分区使用不同门槛：重点推荐 75、轻量浏览 55、股票投资信息观察 50、经典补课 60、候补可看 50。
- 投资类推荐动作不允许默认 `立即体验`，统一收敛到 `看 README`、`轻量浏览`、`收藏观察`、`只学习想法`。
- LLM Prompt 已加入投资判断规则：不要因为 stock/market/investment 自动不推荐，先判断是信息整理工具还是交易决策工具。
- 修复报告文本安全替换：不再把"不用于直接投资决策"错误改成"不用于投资信息整理"。

## V0.2.8 修正说明

- GitHub Search 不再一遇到限流就整体停止；现在会读取 GitHub rate limit reset / retry-after 信息，等待后继续。
- 新增配置：
  - `github.search_delay_seconds: 3`
  - `github.search_wait_on_limit: true`
  - `github.search_max_retries: 5`
- 搜索循环改为单个查询失败后继续后续查询，避免一个关键词限流导致整轮搜索中断。
- 代价是运行时间会变长，但候选收集更完整。

## V0.2.7 修正说明

- 新增来源分组 `source_group`：code_hosting、trend、launch_community、product_directory、curated_list、community_discussion。
- 新增来源倾向 `source_bias`：区分基础候选、趋势、新鲜度、产品型工具、自托管应用、发布社区、策展清单等不同推荐信号。
- 新增并启用 seeds：`selfhst_apps.txt`、`awesome_lists.txt`、`bestofjs_repos.txt`、`producthunt_links.txt`。
- 新增预留 seeds：`gitlab_repos.txt`、`codeberg_repos.txt`、`sourceforge_projects.txt`、`gitee_repos.txt`、`reddit_links.txt`。
- README 和 LLM 候选池加入来源配额：优先保留 product_directory、launch_community、curated_list，GitHub/Trend 类来源不再垄断候选池。
- 最终推荐加入来源混合兜底：如果有合格产品目录项目或发布社区/策展清单项目，会优先补入轻量浏览或正式推荐区。
- 报告中显示完整来源分组；多来源项目会显示多个分组，例如 `product_directory、curated_list`。

## V0.2.6 修正说明

- HTML 日报不再只展示摘要字段；每个项目卡片现在默认显示快速判断、类型、来源、推荐动作、上手难度、项目形态和评分。
- 每个项目增加“展开详细科普 / 收起详细科普”按钮，展开后显示与 Markdown 一致的详细科普小节。
- 页面顶部增加“全部展开 / 全部收起”，方便快速扫读后再集中阅读。
- 继续保留 Markdown 报告作为归档版本；HTML 和 Markdown 复用同一套 `_quick_judgment()` 与 `_detail_section()` 内容生成逻辑。

## V0.2.5 修正说明

- 新增 `project_shape` 字段，用于区分产品型工具、浏览器插件、桌面应用、Web 应用、AI 能力组件、开发者工具、基础设施库、内容工具、投资信息工具。
- 今日重点推荐优先产品型/桌面/Web/内容工具；`ai_capability` 默认降到轻量浏览，`infra_library` 默认不得进入重点推荐。
- `headroom` 被识别为 `ai_capability`，默认进入“轻量浏览灵感”。
- `PaddleOCR` 被识别为 `ai_capability`，作为成熟能力组件进入“经典但值得补课”。
- `screenpipe` 被识别为 `desktop_app`，推荐动作改为“谨慎体验桌面应用，先限制录制范围”。
- `data/seeds/openalternative_repos.txt` 扩展到 30 个产品型开源工具候选，OpenAlternative seeds 读取上限从 12 提升到 30。
- LLM 候选池增加轻量来源配额：优先保留 OpenAlternative、产品型工具和 Trendshift/Show HN/GitHub Trending 候选，避免高分 AI 能力组件挤掉产品灵感项目。

## V0.2.4 修正说明

- 新增 `python main.py discover --debug-run`：生成 Markdown/HTML 报告，文件名带 `debug`，但不更新 `last_recommended_at`。
- 新增 `python main.py discover --ignore-dedup`：本次忽略最近 30 天推荐去重，报告中明确标记。
- 新增 `python main.py reset-recent --yes`：只清空最近推荐时间，不删除仓库基础信息；不带 `--yes` 时拒绝执行并提示确认。
- 新增 `runtime.debug_mode: false` 配置；改为 `true` 后，`discover` 默认按调试运行处理。
- 新增 `data/seeds/classic_repos.txt`，包含 Dify、Open WebUI、Flowise、Langflow、Firecrawl、Excalidraw、AppFlowy、Immich、n8n、Actual Budget。
- 当正式浏览项目不足 3 个时，从经典补课池补入 1-2 个项目；经典项目必须通过 README 过滤、规则评分和 LLM 解读，并标记“经典补课，不是今日新发现”。
- 报告增加“本次运行标记”“外部来源失败与 seeds 兜底”“经典补课兜底说明”，方便排查候选池枯竭。
- `superpowers` / `vibe coding workflow` 归类为 `AI Agent 与工作流工具 / AI 编码助手 / vibe coding 工作流`。
- LLM 返回空 `llm_score` 时不再中断运行，按解析失败处理，避免单个异常输出拖垮整份日报。

## V0.2.3 微调说明

- `open-code-review` / `code review` / `code reviewer` 映射为 `AI Agent 与工作流工具 / AI 编码助手 / 代码审查工具`。
- `VibeVoice` / `speech-to-text` / `audio transcription` / `speaker diarization` 映射为 `AI 学习与知识管理 / 语音转写与音频处理工具`。
- `deepbot` / `automation assistant` / `desktop agent` / `tool calling agent` 映射为 `AI Agent 与工作流工具 / 自动化助手`。
- 模型类、语音模型、Colab/Playground 可体验项目的推荐动作改为 `体验在线 Demo，不建议本地部署`。
- 模型类报告固定提醒：本地部署成本高，普通用户优先体验在线 Demo 或 Colab。
- 投资相关表达统一降风险：强调信息整理、摘要、报告草稿、辅助复盘，不写自动决策、策略执行或股价波动触发。
- 今日重点推荐中 AI 编程工具超过 2 个时，第三个优先降到轻量浏览，为创意型小工具、知识管理、投资信息分析、浏览器插件和信息聚合工具留位置。

## V0.2.2 修正说明

- RSS、newspaper、news、article、digest、newsletter 等信息流项目映射为 `AI 学习与知识管理 / 信息聚合工具`。
- DeepSeek、AI coding、coding agent、code review、terminal assistant 等映射为 `AI Agent 与工作流工具 / AI 编码助手`。
- Lean、formal verification、theorem proving、polygon intersection、compiler、runtime、SDK、binding 等映射为 `技术库 / 其他`。
- `技术库 / 其他` 默认不得进入正式推荐区，除非后续人工放宽。
- AI 编程助手、会读写文件、运行命令、控制浏览器或改代码的项目，推荐动作改为 `看 README 后在测试目录体验`。
- 风险提示强制追加：不要直接在重要项目目录运行，建议先新建测试文件夹，避免误改代码或泄露 API Key。
- 正式推荐项目强制输出 `快速判断` 和完整详细科普小节；LLM 缺项时由本地模板兜底。
- 禁止把不相关项目牵强改造成股票工具、投资助手或知识管理工具；技术库项目应写明“不建议改造，只建议学习概念”。
