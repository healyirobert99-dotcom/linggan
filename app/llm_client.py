import json
import re

import requests

from .models import Repository


class LLMClient:
    def __init__(self, config: dict):
        self.api_key = config.get("api_key", "")
        self.base_url = config.get("base_url", "").rstrip("/")
        self.model = config.get("model", "")
        self.max_readme_chars = int(config.get("max_readme_chars", 12000))
        self.available = bool(self.api_key and self.base_url and self.model)

    def fallback(self, repo: Repository) -> dict:
        return {
            "summary_cn": f"{repo.full_name} 是一个与“{repo.category}”相关的开源项目，可先阅读 README 判断是否值得体验。",
            "innovation_point": "未配置 LLM，无法可靠判断主观创新点。",
            "inspiration": "可观察它如何组织功能、文档和使用流程。",
            "adaptation_idea": "可选取其中一个明确功能，改造成更轻量的个人工具。",
            "personal_value": "适合作为同类工具的学习参考。",
            "suitable_reason": "与用户关注方向相关，但尚未进行中文深度判断。",
            "overinvest_reason": "当前仅经过规则筛选，不建议在验证体验门槛前投入过多时间。",
            "brainstorming": "",
            "investment_perspective": "",
            "difficulty": "需阅读 README 后判断",
            "risk_note": "当前仅经过规则筛选，尚未进行中文深度解读。",
            "recommended_action": "看 README",
            "llm_score": 0.0,
            "recommended": None,
            "recommendation_status": "unknown",
        }

    def analyze(self, repo: Repository) -> dict:
        if not self.available:
            return self.fallback(repo)
        try:
            response = requests.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json={
                    "model": self.model,
                    "messages": [{"role": "user", "content": self._prompt(repo)}],
                    "temperature": 0.2,
                    "response_format": {"type": "json_object"},
                },
                timeout=60,
            )
            response.raise_for_status()
            return self._parse(response.json()["choices"][0]["message"]["content"], repo)
        except Exception as exc:
            result = self.fallback(repo)
            result["risk_note"] = f"LLM 调用失败，已降级为规则分析：{exc}"
            return result

    def _parse(self, content: str, repo: Repository) -> dict:
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", content, re.S)
            data = json.loads(match.group(0)) if match else {}
        fallback = self.fallback(repo)
        fallback.update({k: v for k, v in data.items() if v is not None})
        scores = data.get("scores", {})
        fallback["llm_score"] = round(sum(float(v) for v in scores.values()) / max(1, len(scores)) * 20, 1) if scores else 0
        status = self._recommendation_status(data.get("recommended"))
        fallback["recommendation_status"] = status
        fallback["recommended"] = True if status == "recommended" else False if status == "not_recommended" else None
        sections = [
            ("what_is_it", "## 这个项目到底是什么？"),
            ("pain_point", "## 它解决了什么痛点？"),
            ("use_case", "## 举一个你能理解的使用场景"),
            ("how_it_works", "## 它大概怎么工作？"),
            ("can_normal_people_use", "## 普通人能不能直接用？"),
            ("personal_meaning", "## 它对你有什么意义？"),
            ("transformation_ideas", "## 可以怎么改造成你的工具？"),
            ("brainstorming", "## 头脑风暴：这个项目还能启发出什么应用？"),
            ("investment_perspective", "## 投资视角：这个项目能给你什么启发？"),
            ("overinvest_warning", "## 不适合投入太多的原因"),
            ("risks", "## 风险与注意事项"),
            ("my_recommendation", "## 我的建议"),
            ("three_sentence_summary", "## 三句话总结"),
        ]
        parts = []
        for key, heading in sections:
            value = str(data.get(key, "")).strip()
            if value:
                parts.append(f"{heading}\n\n{value}")
        fallback["detailed_report"] = "\n\n".join(parts) if parts else ""
        fallback["quick_judgment"] = str(data.get("quick_judgment", ""))
        return fallback

    @staticmethod
    def _recommendation_status(value) -> str:
        if isinstance(value, bool):
            return "recommended" if value else "not_recommended"
        if value is None:
            return "unknown"
        normalized = re.sub(r"[\s_，。,.!！?？]+", "", str(value).strip().lower())
        negative = ("不推荐", "不建议", "暂不推荐", "否", "no", "false", "reject", "rejected")
        positive = ("推荐", "值得推荐", "可以推荐", "建议收藏", "是", "yes", "true", "recommend", "recommended")
        if normalized in negative or any(term in normalized for term in ("不推荐", "不建议", "暂不推荐", "不值得推荐")):
            return "not_recommended"
        if normalized in positive or "推荐" in normalized or any(term in normalized for term in ("建议收藏", "值得收藏")):
            return "recommended"
        return "unknown"

    def _prompt(self, repo: Repository) -> str:
        info = json.dumps({
            "name": repo.full_name, "description": repo.description, "stars": repo.stars,
            "forks": repo.forks, "language": repo.language, "topics": repo.topics,
            "category": repo.category, "homepage": repo.homepage, "has_demo": repo.has_demo,
            "rule_score": repo.rule_score, "popularity_type": repo.popularity_type,
            "source_type": repo.source_type, "source_names": repo.source_names, "source_score": repo.source_score,
        }, ensure_ascii=False)
        return f"""你是面向非程序员的 GitHub 项目科普作家。

用户画像：
- 非程序员出身，但有计算机基础（会用命令行、配过 API Key、装过 Docker）
- 正在学习 AI Agent 和 vibe coding（用自然语言+AI 写代码）
- 经常让 DeepSeek / Codex 帮助审查和改造 GitHub 项目
- 关注股票投资信息分析，想把开源工具改造成个人投资辅助系统
- 喜欢把别人的开源项目改成自己的小工具
- 关心 AI 学习、知识管理、办公自动化

核心要求：
- 用给小白科普的语言解释项目，像老师讲解一个新工具一样
- 不要写技术摘要，不要堆框架、协议、SDK 等术语
- 如果必须出现技术词，请用括号解释。例如："它通过 RAG（检索增强生成，一种让 AI 先查资料再回答的技术）来实现……"
- 术语解释清单：MCP（AI 工具间的通用连接协议）、RAG（检索增强生成）、CLI（命令行界面）、API（程序间的通信接口）、Docker（应用打包运行工具）、token（AI 处理文本的最小单位）、自托管（部署在自己的服务器上）
- 不要写空泛句子如"提升效率""适合知识管理"，必须说明具体怎么提升、学什么、怎么用
- 每个项目必须至少给出一个贴近用户画像的具体使用场景
- 对投资类项目必须保持谨慎，不得暗示可以直接根据项目输出进行投资决策
- 不要因为项目涉及 stock、market、investment、portfolio、financial analysis 就直接判为不推荐。请先判断它是信息整理工具，还是交易决策工具。
- 信息整理、财报分析、研报摘要、新闻聚合、数据看板、投资复盘类项目可以推荐，但必须强调不用于直接投资决策。
- 自动交易、买卖信号、收益承诺、加密货币投机类项目应不推荐。
- 用户关注股票投资，但不是为了寻找买卖信号。用户有自己的判断，不会盲目跟风投资。请不要因为项目涉及股票、回测、投资组合、市场数据就自动判为高风险。
- 你需要区分：它是信息整理/研究框架/回测学习工具，还是自动交易/收益承诺/买卖信号工具。前者可以推荐，后者必须排除。
- 对于投资类项目，请重点分析它的数据来源、分析框架、结果展示、方法论价值，以及它能否启发用户的长期投资、低估值、平台应用端、AI 卫星仓、A股复盘等思路。不要输出任何买卖建议。
- 投资研究类项目固定风险边界：本项目只用于学习信息收集、数据处理、研究框架、回测表达或复盘方法，不构成投资建议，不作为实盘买卖依据。
- 不要为了贴合用户强行把所有项目都改造成股票工具、投资助手或知识管理工具。只有确实合理时才写；如果不适合改造，要明确写“只建议学习概念”。
- 形式化验证、编译器、runtime、SDK、binding、底层库这类项目通常不适合用户当前阶段改造，除非它有明确可直接使用的产品形态，否则建议“只学习想法”或“暂不推荐”。

推荐动作克制原则：
- 立即体验：有在线 Demo / 浏览器插件 / 桌面应用，上手很轻
- AI 编程助手、终端助手、会读写文件或运行命令的工具，不要写“立即体验”，统一写“看 README 后在测试目录体验”
- 看 README：有启发但不一定值得部署
- 只学习想法：技术强但当前不应投入时间
- 收藏观察：有潜力仍需观察
- 轻量浏览：有创意参考价值但不建议深入
- 暂不推荐：高风险、无关、不适合用户

仓库信息：{info}
README：{repo.readme_text[:self.max_readme_chars]}

只输出 JSON，字段如下：

{{
  "what_is_it": "用最直白的话解释这个项目是什么，可以用类比（'它就像是……'）。不要从框架、协议、SDK 讲起，先让普通人听懂。",
  "pain_point": "说明没有这个工具时用户会遇到什么麻烦。例如：信息太散、文件太多AI看不完、浏览器操作重复、投资信息来源太杂。",
  "use_case": "假设用户（正在学AI Agent的非程序员，也关注股票投资）遇到了一个具体场景，这个工具能怎么帮到他。必须写成故事形式，比如'你下载了一个GitHub项目想让DeepSeek帮你评审……'",
  "how_it_works": "用三步以内的简单语言解释原理。不要深入源码。如果必须出现术语，用括号解释。",
  "can_normal_people_use": "明确说明：有无网页Demo、桌面应用、浏览器插件；是否需要命令行/Docker/API Key/显卡；是否适合非程序员。格式为两行：上手难度（低/中/高）和推荐体验方式。",
  "personal_meaning": "结合用户本人偏好，从以下角度选1-3条具体说明：AI技能学习、vibe coding、GitHub项目评审、股票投资信息整理、个人知识管理、办公自动化、做自己的小工具。不能泛泛而谈。",
  "transformation_ideas": "提供2-4个具体改造想法，用换行分隔的纯文本，每行一个想法，格式为'想法名称：一句话描述'。不要牵强关联投资或知识管理；如果项目不适合改造，就写'不建议改造，只建议学习概念：原因...'。",
  "brainstorming": "头脑风暴板块。必须按以下格式写：**脑洞想法：**\\n给一个简短名字。\\n\\n**真实场景：**\\n说明这个想法解决什么日常问题。\\n\\n**可以怎么做：**\\n用3-5步说明最小可行版本，不写复杂架构。\\n\\n**为什么有价值：**\\n说明它对用户有什么实际帮助。\\n\\n**适合你现在做吗：**\\n从'适合马上做一个小 Demo/适合收藏，后续再做/只适合学习想法/暂不适合'中明确判断。这个板块要从项目核心机制延伸出新的应用想法，不要重复 transformation_ideas，不要空泛，不要强行关联投资。",
  "investment_perspective": "仅投资类项目需要详细填写，非投资类可留空。包括：1. 数据来源是什么；2. 分析框架是什么；3. 有没有结果展示；4. 适合启发哪类投资思路；5. 和用户当前偏好有什么关系；6. 不能直接用于什么。必须包含固定风险提示：本项目只用于学习信息收集、数据处理、研究框架、回测表达或复盘方法，不构成投资建议，不作为实盘买卖依据。",
  "overinvest_warning": "即使推荐也要说明为什么不应该盲目深入。例如：技术栈太深、自托管复杂、依赖API费用、涉及隐私、适合学想法不适合直接改代码。",
  "risks": "具体风险。AI 编程助手必须写'不要直接在重要项目目录运行，建议先新建测试文件夹，避免误改代码或泄露 API Key。'；投资类必须写'本项目只用于学习信息收集、数据处理、研究框架、回测表达或复盘方法，不构成投资建议，不作为实盘买卖依据。'；数据抓取类必须写'注意网站服务条款、账号安全和数据来源合法性。'；录屏/浏览器类写'注意隐私和账号安全。'；API类写'注意API Key费用和数据外传。'",
  "my_recommendation": "用一句明确建议收尾，并说明为什么。可选：立即体验、看README、收藏观察、只学习想法、轻量浏览、暂不推荐。",
  "three_sentence_summary": "三句话总结：1.它是什么 2.它为什么有趣 3.你应该怎么处理它。",
  "summary_cn": "一句话说明项目是做什么的",
  "innovation_point": "最有启发的地方",
  "inspiration": "能从中学到什么",
  "adaptation_idea": "可改造方向的简要版本",
  "personal_value": "对用户意义的简要版本",
  "suitable_reason": "为什么适合用户",
  "difficulty": "低/中/高",
  "recommended_action": "推荐动作",
  "risk_note": "风险简述",
  "overinvest_reason": "不适合投入的简要原因",
  "scores": {{"creativity": 0-5, "adaptability": 0-5, "friendliness": 0-5, "ai_value": 0-5, "interest_match": 0-5, "risk_control": 0-5}},
  "recommended": true/false,
  "quick_judgment": "一句话快速判断，站在用户角度，直接告诉用户这个项目值不值得看，给出明确判断和原因。示例：'值得看，它可以帮你把一个复杂 GitHub 项目整理成 AI 能读懂的资料包，特别适合你让 Codex、DeepSeek 或 ChatGPT 审查项目。' 或 '不建议深入，但可以看想法，它展示了如何把屏幕记录、语音转写和 AI 搜索结合成个人记忆工具。'"
}}

重要：what_is_it、pain_point、use_case、how_it_works、personal_meaning、transformation_ideas 这些字段是给用户看的报告正文，必须写详细、写具体、不写空话。summary_cn 等旧字段是给机器用的简要版本，可以简短。两个版本都要输出。
"""
