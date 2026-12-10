"""Generate an offline report without the workbench, using an export or demo."""
from __future__ import annotations

import argparse
from pathlib import Path

from .analysis import analyze, demo_content, parse
from .report import render


def main():
    parser = argparse.ArgumentParser(description="PairRecap 二人年度回顾 · 离线 HTML")
    parser.add_argument("--input", type=Path, help="QQ、微信或通用聊天导出文件；省略时使用合成示例")
    parser.add_argument("--format", choices=["json", "jsonl", "ndjson", "csv", "txt"])
    parser.add_argument("--encoding", default="utf-8-sig", help="TXT 可指定 gb18030 或 utf-16")
    parser.add_argument("--year", type=int, default=2026)
    parser.add_argument("--names", nargs=2, default=["你", "TA"], metavar=("第一位", "第二位"))
    parser.add_argument("--participants", nargs=2, help="发送者标识；默认要求输入恰有两位参与者")
    parser.add_argument("--style", choices=["neutral", "couple", "friends"], default="neutral")
    parser.add_argument("--include-quotes", action="store_true", help="在报告中收录少量原文节选")
    parser.add_argument("--out", type=Path, default=Path("exports/PairRecap.html"))
    args = parser.parse_args()
    try:
        content = args.input.read_text(encoding=args.encoding) if args.input else demo_content(args.year)
        file_format = args.format or (args.input.suffix[1:].lower() if args.input else "json")
        messages, quality = parse(content, file_format)
        ids = args.participants or list(dict.fromkeys(m.sender for m in messages))
        report = analyze(messages, year=args.year, participants=ids, names=dict(zip(ids, args.names)),
                         relationship=args.style, include_quotes=args.include_quotes, quality=quality)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(render(report), encoding="utf-8")
    except (ValueError, OSError, UnicodeError) as error:
        parser.exit(1, f"无法生成回顾：{error}\n")
    print(f"已生成 {args.out.resolve()}（{report['total']:,} 条消息）")


if __name__ == "__main__":
    main()
