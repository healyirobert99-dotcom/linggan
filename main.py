import argparse
from pathlib import Path
import sys

from app.analyzer import RadarAnalyzer
from app.config import ROOT, initialize_files, load_config
from app.database import Database


def command_init(root: Path):
    messages = initialize_files(root)
    db = Database(root / "data" / "radar.db")
    db.initialize()
    messages.append("初始化 SQLite 数据库 data/radar.db")
    print("初始化完成。")
    for message in messages:
        print(f"- {message}")


def command_bookmark(db: Database, full_name: str):
    new_state = db.toggle_bookmark(full_name)
    if new_state:
        print(f"已收藏：{full_name}")
    else:
        print(f"已取消收藏：{full_name}")


def command_bookmarks(db: Database, root: Path):
    bookmarks = db.get_bookmarks()
    if not bookmarks:
        print("暂无收藏项目。使用 python main.py bookmark owner/repo 添加收藏。")
        return
    print(f"共 {len(bookmarks)} 个收藏项目：\n")
    for b in bookmarks:
        print(f"- {b['full_name']} | {b['category']} | 评分 {b['final_score']} | {b['quick_judgment'][:80]}")
    _generate_bookmarks_html(bookmarks, root)


def _generate_bookmarks_html(bookmarks: list[dict], root: Path):
    from html import escape
    from datetime import datetime

    def e(v):
        return escape(str(v or ""))

    cards = ""
    for i, b in enumerate(bookmarks, 1):
        detailed = b.get("detailed_report", "") or ""
        quick = b.get("quick_judgment", "") or ""
        cat = b.get("category", "")
        ptype = b.get("popularity_type", "")
        action = b.get("recommended_action", "")
        difficulty = b.get("difficulty", "")
        score = b.get("final_score", 0)
        stars = b.get("stars", 0)
        lang = b.get("language", "")
        desc = b.get("description", "")
        summary = b.get("summary_cn", "")
        risk = b.get("risk_note", "")

        cards += f"""<article class="project" id="project-{i}">
  <div class="project-top">
    <div class="rank">{i:02d}</div>
    <div class="project-title">
      <div class="eyebrow">{e(cat)} · {e(ptype)}</div>
      <h2>{e(b['full_name'])}</h2>
      <p class="lede">{e(summary or desc)}</p>
    </div>
    <div class="score" style="--score:{min(100, score):.0f}"><strong>{score}</strong><span>评分</span></div>
  </div>
  <div class="meta-strip">
    <span><b>{stars:,}</b> Stars</span>
    <span><b>{e(lang or '未知')}</b> 语言</span>
    <span><b>{e(action or '看 README')}</b> 建议</span>
    <span><b>{e(difficulty)}</b> 难度</span>
  </div>
  <blockquote class="quick">{e(quick)}</blockquote>
  <div class="detailed">{detailed}</div>
  <div class="project-foot"><a href="{e(b['html_url'])}" target="_blank" rel="noopener">打开 GitHub ↗</a></div>
</article>"""

    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>收藏归档 · GitHub 灵感雷达</title>
<style>
:root{{--paper:#f3f0e8;--ink:#171914;--muted:#686b62;--line:#c9c7bd;--acid:#c7ff35;--dark:#20241d}}
*{{box-sizing:border-box}}html{{scroll-behavior:smooth}}body{{margin:0;background:var(--paper);color:var(--ink);font-family:"Noto Sans SC","Microsoft YaHei",sans-serif;line-height:1.7}}
body:before{{content:"";position:fixed;inset:0;pointer-events:none;opacity:.16;background-image:radial-gradient(#171914 0.6px,transparent .6px);background-size:5px 5px}}
a{{color:inherit}}.shell{{max-width:1440px;margin:auto;padding:28px}}
.masthead{{border-top:8px solid var(--ink);border-bottom:1px solid var(--ink);padding:18px 0 12px;display:flex;justify-content:space-between;align-items:end}}
.brand{{font:800 13px/1 monospace;letter-spacing:.18em;text-transform:uppercase}}.issue{{font:12px/1.4 monospace;color:var(--muted);text-align:right}}
.hero{{padding:62px 0 52px;border-bottom:1px solid var(--ink)}}
.hero h1{{font-family:Georgia,"Noto Serif SC",serif;font-size:clamp(54px,9vw,128px);line-height:.88;letter-spacing:-.07em;margin:0 0 28px;max-width:900px}}
.hero h1 mark{{background:var(--acid);padding:0 .08em}}.dek{{font-size:18px;max-width:680px;color:#44483e;margin:0}}
.project{{padding:0 0 64px;margin-bottom:68px;border-bottom:3px solid var(--ink);scroll-margin-top:24px}}
.project-top{{display:grid;grid-template-columns:70px 1fr 116px;gap:20px;align-items:start}}
.rank{{font:700 44px/1 Georgia,serif;color:var(--muted)}}.eyebrow{{font:700 11px monospace;letter-spacing:.13em;text-transform:uppercase;margin-bottom:8px}}
.project h2{{font-family:Georgia,"Noto Serif SC",serif;font-size:clamp(34px,5vw,72px);line-height:1;margin:0 0 18px;letter-spacing:-.045em;overflow-wrap:anywhere}}.lede{{font-size:17px;max-width:820px;margin:0;color:#40443b}}
.score{{width:108px;height:108px;border-radius:50%;display:grid;place-content:center;text-align:center;background:conic-gradient(var(--acid) calc(var(--score)*1%),#d7d5cb 0);position:relative}}.score:after{{content:"";position:absolute;inset:9px;border-radius:50%;background:var(--paper)}}.score strong,.score span{{position:relative;z-index:1}}.score strong{{font:700 28px/1 Georgia,serif}}.score span{{font:9px monospace;margin-top:4px}}
.meta-strip{{display:grid;grid-template-columns:repeat(4,1fr);border:1px solid var(--ink);margin:28px 0 12px}}.meta-strip span{{padding:13px 15px;border-right:1px solid var(--ink);font:11px monospace;color:var(--muted)}}.meta-strip span:last-child{{border:0}}.meta-strip b{{display:block;color:var(--ink);font-size:13px;margin-bottom:2px}}
.quick{{margin:20px 0;padding:16px 20px;border-left:4px solid var(--acid);background:#e8e5da;font-size:16px;font-style:italic}}
.detailed{{font-size:14px;line-height:1.9}}.detailed h2{{font-size:20px;margin:32px 0 12px}}.detailed h3{{font-size:16px;margin:24px 0 8px}}
.detailed p{{margin:8px 0}}.detailed ul,.detailed ol{{padding-left:20px}}
.project-foot{{display:flex;justify-content:flex-end;margin-top:20px}}.project-foot a{{background:var(--dark);color:white;padding:13px 18px;text-decoration:none;font:12px monospace}}.project-foot a:hover{{background:var(--acid);color:var(--ink)}}
.empty{{padding:120px 30px;border:1px solid var(--ink);font:32px Georgia,serif;text-align:center;margin:40px 0}}
footer{{border-top:1px solid var(--ink);padding:20px 0 50px;display:flex;justify-content:space-between;font:10px monospace;color:var(--muted)}}
</style>
</head>
<body>
<main class="shell">
<header class="masthead"><div class="brand">GitHub Inspiration Radar / Bookmarks</div><div class="issue">收藏归档<br>{len(bookmarks)} 个项目</div></header>
<section class="hero">
  <h1>我的<br><mark>收藏</mark>项目</h1>
  <p class="dek">已保存的 GitHub 项目及其完整科普内容。所有详细分析和改造建议都归档在此，方便随时回顾。</p>
</section>
{cards}
<footer><span>GitHub 灵感雷达 Lite</span><span>{datetime.now():%Y-%m-%d %H:%M}</span></footer>
</main>
</body></html>"""

    path = root / "reports" / "bookmarks.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    print(f"\n收藏归档已生成：{path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="GitHub 灵感雷达 Lite")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="初始化配置、目录和数据库")
    discover = sub.add_parser("discover", help="发现并生成项目推荐报告")
    discover.add_argument("--mode", choices=["fast", "normal", "deep"], default="normal",
                          help="运行模式：fast 快速浏览 / normal 默认日报 / deep 深度挖掘")
    discover.add_argument("--no-llm", action="store_true", help="不调用 DeepSeek，仅规则评分")
    discover.add_argument("--refresh", action="store_true", help="强制重新拉取 README 和 LLM 分析")
    discover.add_argument("--debug-run", action="store_true", help="调试运行：生成报告但不更新最近推荐记录")
    discover.add_argument("--ignore-dedup", action="store_true", help="本次运行忽略最近推荐去重")
    bookmark = sub.add_parser("bookmark", help="收藏/取消收藏项目")
    bookmark.add_argument("repo", help="例如 openclaw/openclaw")
    sub.add_parser("bookmarks", help="查看收藏列表并生成归档页")
    reset = sub.add_parser("reset-recent", help="清空 last_recommended_at，不删除仓库基础信息")
    reset.add_argument("--yes", action="store_true", help="确认执行")
    analyze = sub.add_parser("analyze", help="分析单个 GitHub 仓库")
    analyze.add_argument("url", help="例如 https://github.com/owner/repo")
    args = parser.parse_args()
    try:
        if args.command == "init":
            command_init(ROOT)
            return 0
        config = load_config(ROOT)
        db = Database(ROOT / "data" / "radar.db")
        db.initialize()
        if args.command == "discover":
            analyzer = RadarAnalyzer(config, ROOT)
            analyzer.discover(
                mode=args.mode,
                use_llm=not args.no_llm,
                force_refresh=args.refresh,
                debug_run=args.debug_run,
                ignore_dedup=args.ignore_dedup,
            )
        elif args.command == "bookmark":
            command_bookmark(db, args.repo)
        elif args.command == "bookmarks":
            command_bookmarks(db, ROOT)
        elif args.command == "reset-recent":
            if not args.yes:
                print("该操作会清空 last_recommended_at，但不会删除仓库基础信息。确认请追加 --yes")
                return 2
            db.reset_recent()
            print("已清空 last_recommended_at。")
        else:
            analyzer = RadarAnalyzer(config, ROOT)
            analyzer.analyze_url(args.url)
        return 0
    except ValueError as exc:
        print(f"输入错误：{exc}")
        return 2
    except Exception as exc:
        print(f"运行失败：{exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
