"""逐个定位 Markdown 全文的全角方头括号，导出批注或核验清稿。"""
import argparse
from bisect import bisect_right
from collections import Counter
import json
from pathlib import Path
import re
import sys


def categories(body):
    result = []
    if re.search(r"核查|核实|核对|查表|底表|重算|数值|分母|来源|出处|查证", body):
        result.append("数据核实")
    if re.search(r"为何|为什么|如何|是否|能否|何以|[？?]|解释|疑问", body):
        result.append("学术或逻辑疑问")
    if re.search(r"删|改|补写|移到|移入|合并|拆分|精简|重写|换成|保留", body):
        result.append("修改指令")
    return result or ["待判读"]


def scan(source):
    starts = [0] + [m.end() for m in re.finditer("\n", source)]
    def position(offset):
        line = bisect_right(starts, offset)
        return line, offset - starts[line - 1] + 1

    heading_lines, headings = [0], [""]
    for m in re.finditer(r"(?m)^#{1,6}\s+([^\n]+)", source):
        heading_lines.append(position(m.start())[0])
        headings.append(m[1].strip())

    items, errors, stack = [], [], []
    for match in re.finditer("[【】]", source):
        pos = match.start()
        line, col = position(pos)
        if match[0] == "【":
            if stack:
                errors.append({"line": line, "column": col, "reason": "嵌套开括号"})
            stack.append(pos)
        elif not stack:
            errors.append({"line": line, "column": col, "reason": "孤立闭括号"})
        else:
            start = stack.pop()
            row, column = position(start)
            text = source[start:pos + 1]
            if not text[1:-1].strip():
                errors.append({"line": row, "column": column, "reason": "空批注"})
            items.append({"line": row, "column": column, "end_line": line, "end_column": col,
                          "heading": headings[bisect_right(heading_lines, row) - 1],
                          "text": text, "categories": categories(text[1:-1])})
    for pos in stack:
        line, col = position(pos)
        errors.append({"line": line, "column": col, "reason": "未闭合开括号"})
    items.sort(key=lambda item: (item["line"], item["column"]))
    for number, item in enumerate(items, 1):
        item["id"] = number
    return items, errors


def key(row):
    if (not isinstance(row, dict) or type(row.get("line")) is not int
            or type(row.get("column")) is not int or not isinstance(row.get("text"), str)):
        raise ValueError("保留清单每项须有 line、column 整数和 text 完整批注")
    return row["line"], row["column"], row["text"]


def render(report):
    def cell(value):
        return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", "<br>")
    lines = ["| 序号 | 位置 | 原【】批注 | 建议类别 |", "| --- | --- | --- | --- |"]
    for row in report["items"]:
        loc = f'{row["heading"]} {row["line"]}:{row["column"]}'
        lines.append("| " + " | ".join(map(cell, (row["id"], loc, row["text"],
                                                  "、".join(row["categories"])))) + " |")
    for err in report["syntax_errors"]:
        lines.append(f'\n- {err["line"]}:{err["column"]} {err["reason"]}')
    lines.append("\n批注 {} 条，已获准保留 {} 条，未获准残留 {} 条，失效许可 {} 条。".format(
        len(report["items"]), report["approved"], report["unapproved"], report["stale_permissions"]))
    return "\n".join(lines)


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("file", type=Path, help="一份 UTF-8 Markdown 原稿或清稿")
    cli.add_argument("--check-clean", action="store_true", help="残留批注使返回码为 1")
    cli.add_argument("--keep-file", type=Path, help="经作者确认的 JSON 数组，按新版 line、column、text 精确匹配")
    cli.add_argument("--format", choices=("json", "markdown"), default="json")
    cli.add_argument("--output", type=Path, help="新建报告文件，默认标准输出")
    args = cli.parse_args()
    try:
        notes, errors = scan(args.file.read_text(encoding="utf-8-sig"))
        permissions = []
        if args.keep_file:
            if not args.check_clean:
                raise ValueError("--keep-file 与 --check-clean 配合")
            permissions = json.loads(args.keep_file.read_text(encoding="utf-8-sig"))
            if not isinstance(permissions, list):
                raise ValueError("保留清单须为数组")
        allowed = Counter(key(x) for x in permissions)
        actual = Counter(key(x) for x in notes)
        report = {"items": notes, "syntax_errors": errors, "approved": sum((allowed & actual).values()),
                  "unapproved": sum((actual - allowed).values()),
                  "stale_permissions": sum((allowed - actual).values())}
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        ascii_json = not args.output and encoding.lower().replace("-", "") != "utf8"
        output = render(report) if args.format == "markdown" else json.dumps(report, ensure_ascii=ascii_json, indent=2)
        if args.output:
            with args.output.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(output + "\n")
        else:
            print(output)
    except (OSError, ValueError) as error:
        cli.exit(2, str(error) + "\n")
    if errors or (args.check_clean and (report["unapproved"] or report["stale_permissions"])):
        cli.exit(1)


if __name__ == "__main__":
    main()
