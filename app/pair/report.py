"""Offline HTML presentation of computed pair facts. All imported text is escaped."""
from __future__ import annotations

from datetime import date, timedelta
from html import escape

STYLE = """:root{color-scheme:light;--ink:#352b33;--muted:#82727d;--rose:#bd627f;--paper:#fffaf7;--line:#eadddf}
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;color:var(--ink);background:#f3eae8;font:15px/1.65 system-ui,'Microsoft YaHei',sans-serif}a{color:inherit}main{max-width:1020px;margin:auto;background:var(--paper)}section{padding:58px 7%;border-bottom:1px solid var(--line);scroll-margin-top:15px}.eyebrow{font-size:11px;letter-spacing:.24em;text-transform:uppercase;color:var(--rose);font-weight:700}h1,h2,h3,p{margin:0}h1,h2{font-family:'Songti SC','Noto Serif CJK SC','SimSun',serif;font-weight:500}h1{font-size:clamp(36px,6vw,66px);line-height:1.3;margin:20px 0}h2{font-size:30px;margin:10px 0 25px}h3{font-size:17px}.cover{min-height:560px;display:flex;flex-direction:column;justify-content:center;position:relative;overflow:hidden}.year{font-size:clamp(85px,16vw,170px);line-height:1;font-weight:200;letter-spacing:-.07em;color:#ead8db;position:absolute;right:7%;top:40px}.cover>*:not(.year){position:relative}.names{display:flex;align-items:center;gap:14px;margin:35px 0 22px}.initial{display:grid;place-items:center;width:48px;height:48px;background:#f2dce4;border-radius:50%;font-size:21px}.initial.second{background:#e3e5da}.muted,.note{color:var(--muted)}.note{font-size:12px;margin-top:18px}.lead{max-width:440px;color:var(--muted)}nav{display:flex;gap:16px;flex-wrap:wrap;margin-top:30px;font-size:12px}nav a{text-decoration:none;border-bottom:1px solid #d6a6b7;padding:3px 0}.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:22px}.stat b{display:block;color:var(--rose);font-size:39px;font-weight:400;font-variant-numeric:tabular-nums;line-height:1.3}.stat span{font-size:12px;color:var(--muted)}.two{display:grid;grid-template-columns:1fr 1fr;gap:20px}.card{padding:26px;background:#f7eeeb;border:1px solid var(--line);border-radius:14px}.card strong{font-size:27px;font-weight:500;color:var(--rose)}.row{display:flex;justify-content:space-between;gap:12px;margin:14px 0;border-bottom:1px solid var(--line);padding-bottom:9px}.row:last-child{border:0}.spark{display:flex;align-items:flex-end;gap:7px;height:140px;margin-top:25px}.bar{flex:1;min-width:0;background:#d58ba1;border-radius:3px 3px 0 0;position:relative;min-height:2px}.bar span{position:absolute;top:100%;left:50%;transform:translateX(-50%);font-size:10px;color:var(--muted);padding-top:6px}.chart{padding-bottom:24px}.calendar-wrap{overflow-x:auto;padding-bottom:10px}.calendar{display:grid;grid-template-rows:repeat(7,10px);grid-auto-flow:column;grid-auto-columns:10px;gap:3px;width:max-content;margin-top:20px}.day{border-radius:2px;background:#ece4e1}.day.l1{background:#ecd1dc}.day.l2{background:#dca4ba}.day.l3{background:#c77798}.day.l4{background:#a84e78}.day.blank{background:transparent}.legend{display:flex;gap:6px;align-items:center;font-size:11px;color:var(--muted);margin-top:10px}.legend i{display:inline-block;width:10px;height:10px;background:#a84e78}.words{display:flex;gap:10px;flex-wrap:wrap}.word{padding:10px 16px;border:1px solid #e3cad3;border-radius:30px;background:#fff6f8}.word small{margin-left:8px;color:var(--muted)}blockquote{margin:14px 0;padding:16px 20px;border-left:2px solid #d499af;background:#fff7f8;overflow-wrap:anywhere;white-space:pre-wrap}blockquote cite{display:block;font-size:11px;color:var(--muted);font-style:normal;margin-bottom:5px}.closing{text-align:center;padding-block:75px}.closing h2{font-size:38px}.methods{font-size:12px;color:var(--muted)}details summary{cursor:pointer;color:var(--ink);margin-bottom:14px}footer{padding:22px 7%;font-size:11px;color:var(--muted);text-align:center}.empty{color:var(--muted);padding:15px 0}.couple{--rose:#b55779;--paper:#fff8f9}.friends{--rose:#718466;--paper:#fffdf6}.friends .bar{background:#a8b596}.friends .word{background:#f2f5ec;border-color:#d4ddc9}
@media(max-width:600px){section{padding:36px 6%}.cover{min-height:520px}.stats{grid-template-columns:1fr 1fr;gap:26px}.two{grid-template-columns:1fr}.card{padding:20px}.spark{gap:4px}h2{font-size:26px}.year{top:30px}.closing h2{font-size:29px}}
@media print{@page{size:A4;margin:12mm}body{background:white}main{max-width:none}section{padding:28px 4%;break-inside:avoid}.cover{min-height:440px}nav{display:none}.calendar-wrap{overflow:visible}.day,.bar,.card{-webkit-print-color-adjust:exact;print-color-adjust:exact}details>*{display:block}footer{font-size:10px}}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
.bar span{white-space:nowrap}
"""


def h(value):
    return escape(str(value), quote=True)


def display_date(value):
    return value[:10].replace("-", ".")


def bars(values, labels):
    peak = max(values, default=1) or 1
    return '<div class="spark">' + "".join(
        f'<div class="bar" style="height:{max(1, value / peak * 100):.2f}%" title="{h(label)}：{value:,} 条"><span>{h(label)}</span></div>'
        for value, label in zip(values, labels)) + '</div>'


def calendar_html(report):
    year, daily = report["year"], report["daily"]
    peak = max(daily.values(), default=1)
    start = date(year, 1, 1)
    days = (date(year + 1, 1, 1) - start).days
    cells = ['<span class="day blank"></span>'] * start.weekday()
    for offset in range(days):
        key = (start + timedelta(days=offset)).isoformat()
        count = daily.get(key, 0)
        level = min(4, max(1, round(count / peak * 4))) if count else 0
        cells.append(f'<span class="day l{level}" title="{key}：{count:,} 条" aria-label="{key}：{count:,} 条"></span>')
    return '<div class="calendar-wrap"><div class="calendar" role="img" aria-label="年度每日消息热力图，周一到周日从上到下排列">' + ''.join(cells) + '</div></div>'


def render(report):
    a, b = report["participants"]
    relationship = report["relationship"]
    titles = {"neutral": ("把这一年，留给我们。", "有些日常，值得再读一遍。"),
              "couple": ("这一年，幸好是你。", "把普通日子，过成我们的故事。"),
              "friends": ("这一年，又一起聊了好多。", "有些默契，藏在每天的废话里。")}
    title, ending = titles.get(relationship, titles["neutral"])
    title_html = h(title).replace("，", "，<br>")
    ending_html = h(ending).replace("，", "，<br>")
    year = report["year"]
    stats = [(f'{report["total"]:,}', "条消息，在这一年往返"), (report["activeDays"], "天，记录里有彼此"),
             (report["streak"]["days"], "天，最长连续有消息"), (report["mutualSessions"], "场，双方参与的会话")]
    cards = []
    for person in (a, b):
        seconds = person["responseMedianSeconds"]
        response = "样本不足" if seconds is None else (f"{round(seconds)} 秒" if seconds < 60 else f"{seconds / 60:.1f} 分钟")
        cards.append(f'<article class="card"><h3>{h(person["name"])}</h3><p><strong>{person["messages"]:,}</strong> 条消息</p>'
                     f'<div class="row"><span>文字字符</span><span>{person["characters"]:,}</span></div>'
                     f'<div class="row"><span>记录中的会话开场</span><span>{person["starts"]:,} 次</span></div>'
                     f'<div class="row"><span>凌晨 0—5 点消息</span><span>{person["nightMessages"]:,} 条</span></div>'
                     f'<div class="row"><span>相邻换人间隔中位数</span><span>{response}</span></div>'
                     f'<p class="note">换人间隔样本 {person["responseSamples"]:,} 个，口径见文末。</p></article>')
    words = ''.join(f'<span class="word" title="{h(a["name"])} {word["a"]} 次 / {h(b["name"])} {word["b"]} 次">{h(word["text"])}<small>{word["count"]}</small></span>' for word in report["sharedWords"])
    emojis = ''.join(f'<span class="word">{h(item["text"])}<small>{item["count"]}</small></span>' for item in report["emoji"])
    longest = report["longestSession"]
    session = (f'<p><strong>{longest["minutes"]}</strong> 分钟 · {longest["messages"]:,} 条消息</p><p class="note">{h(display_date(longest["start"]))} {h(longest["start"][11:16])} — {h(longest["end"][:16].replace("T", " "))}</p>'
               if longest else '<p class="empty">还没有足够的双向会话样本。</p>')
    quotes = ''
    if report.get("quotes"):
        quotes = '<section id="moments"><p class="eyebrow">06 / small moments</p><h2>那天，我们这样说。</h2><p class="muted">消息最多那天的前几条文字节选，按时间顺序。</p>' + ''.join(
            f'<blockquote><cite>{h(report["participants"][item["who"]]["name"])} · {h(item["time"])}</cite>{h(item["text"])}</blockquote>' for item in report["quotes"]) + '</section>'
    kinds = {"text": "文字", "image": "图片", "audio": "语音", "video": "视频", "file": "文件", "face": "自带表情", "sticker": "表情包", "other": "其他"}
    media = ' · '.join(f'{h(kinds.get(key, "其他"))} {count:,}' for key, count in report["kinds"].items())
    quality = report.get("quality", {})
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="referrer" content="no-referrer"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><title>{year} · 我们的年度回顾</title><style>{STYLE}</style></head>
<body class="{h(relationship)}"><main><section class="cover"><div class="year" aria-hidden="true">{year}</div><p class="eyebrow">PAIRRECAP / OUR YEAR IN CONVERSATION</p><h1>{title_html}</h1><p class="lead">散落在聊天框里的日常，<br>原来也串起了这么长的一年。</p><div class="names"><span class="initial">{h(a["name"][:1])}</span><span>{h(a["name"])}</span><span class="muted">&amp;</span><span class="initial second">{h(b["name"][:1])}</span><span>{h(b["name"])}</span></div><p class="note">{h(display_date(report["first"]))} — {h(display_date(report["last"]))} · 导入记录覆盖区间</p><nav aria-label="报告章节"><a href="#overview">这一年的我们</a><a href="#calendar">聊天日历</a><a href="#rhythm">日常节奏</a><a href="#words">共同语言</a></nav></section>
<section id="overview"><p class="eyebrow">01 / a year between us</p><h2>一年，被这些小事填满。</h2><div class="stats">{''.join(f'<div class="stat"><b>{h(value)}</b><span>{h(label)}</span></div>' for value, label in stats)}</div><p class="note">连续聊天：{h(report["streak"]["start"])} — {h(report["streak"]["end"])}</p></section>
<section id="calendar"><p class="eyebrow">02 / days we talked</p><h2>每个亮起的格子，都有一句话。</h2>{calendar_html(report)}<div class="legend">少 <span class="day l1" style="width:10px;height:10px"></span><i></i> 多 · 从左到右是时间，从上到下是周一至周日；可横向滚动，悬停查看日期。</div><div class="chart">{bars(report["months"], [f'{m}月' for m in range(1, 13)])}</div><p class="note">有颜色表示至少有一条消息；空白日期仅表示导入记录中没有消息。</p></section>
<section id="rhythm"><p class="eyebrow">03 / our rhythm</p><h2>你一句，我一句。</h2><div class="two">{''.join(cards)}</div><p class="note">会话开场按超过 30 分钟的消息间隔估算；并不代表主动联系意愿或感情投入。</p><div class="chart">{bars(report["hours"], [str(h) if h % 3 == 0 else '' for h in range(24)])}</div><p class="note">24 小时消息分布，按北京时间统计。</p></section>
<section><p class="eyebrow">04 / longer conversations</p><h2>有些话，聊着聊着就很久。</h2><div class="two"><article class="card"><h3>消息最多的一天</h3><p><strong>{report["busiest"]["messages"]:,}</strong> 条</p><p class="note">{h(report["busiest"]["date"])}</p></article><article class="card"><h3>跨度最长的双向会话</h3>{session}</article></div><p class="note">会话跨度是首尾消息的时间差，包含中间空隙，不等于持续在线或通话时长。</p></section>
<section id="words"><p class="eyebrow">05 / our shared language</p><h2>只有我们知道的，日常词汇。</h2><div class="words">{words or '<p class="empty">共同用词样本不足，暂不展示。</p>'}</div><p class="note">仅展示双方都用过的词；数字为合计出现次数。统计词频，不推断话题含义或情感。</p><div class="words" style="margin-top:24px">{emojis}</div><p class="note">Emoji 按基础 Unicode 字符计数，组合表情可能分开计算。</p><p class="note">消息构成：{media}</p></section>{quotes}
<section class="closing"><p class="eyebrow">TO BE CONTINUED</p><h2>{ending_html}</h2><p class="muted">下一年的故事，留给下一次对话。</p></section><section class="methods"><details><summary>统计口径与记录范围</summary><p>{h(report["methods"]["coverage"])}</p><p>{h(report["methods"]["response"])}</p><p>时区：UTC+8；会话间隔阈值：30 分钟。第一段会话可能是被截断记录的延续。</p><p>跳过无效行 {quality.get("invalid", 0)}；系统消息 {quality.get("system", 0)}；重复 ID 消息 {quality.get("duplicates", 0)}；年份外消息 {quality.get("outsideYear", 0)}；其他参与者消息 {quality.get("otherParticipants", 0)}。</p><p>报告不含账号标识、外部头像或图片链接；{'含用户选择的原文节选。' if quotes else '未包含原文节选；共同用词仍来自聊天内容。'}</p></details></section><footer>PairRecap · 基于 ZiHuixi / GroupRecap（GPL-3.0-only） · 可离线阅读，使用浏览器打印保存 PDF</footer></main></body></html>'''
