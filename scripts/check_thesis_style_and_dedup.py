"""检查中文论文用语、数值、连续汉字重合和参考文献首现顺序。"""
import argparse
from collections import Counter
from dataclasses import dataclass
from itertools import chain
import json
from pathlib import Path
import re
import sys
import unicodedata


RULES = (Path(__file__).resolve().parents[1] / "skills" / "thesis-style-anti-ai" /
         "references" / "blacklist_and_replacements.md")
HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0002fa1f\U00030000-\U000323af]+")
WIDTH = 13
REF_TITLE = re.compile(r"^(?:第[一二三四五六七八九十百\d]+章\s*|[\d.]+\s*)?"
                       r"(?:本章)?参考文献$|^references$", re.I)
REF_ID = re.compile(r"^\s*(?:[-*]\s+)?(?:\[(\d+)\]|［(\d+)］|(\d+)[.、])\s*")
NUM_CITE = re.compile(r"(?<![!/])[\[［]([0-9][0-9\s,，、;；–—\-]*)[\]］](?!\()")
YEAR = r"(?:18|19|20)\d{2}[a-z]?"
PAREN = re.compile(r"[(（]([^()（）\n]*?(?:18|19|20)\d{2}[a-z]?[^()（）\n]*?)[)）]")
ATOM = (r"(?:[fpnuμµmcdhkMGT]?(?:mol|Hz|Pa|Da|kat|rad|[gmlLsNAWVJKF])|"
        r"min|day|dpi|rpm|ppm|h|d|°[CF]|℃|人次|毫升|千克|毫米|厘米|小时|人|例|份|组|次|天|周|个)")
POWER = r"(?:[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+|\^\{?[+\-−]?\d+\}?|[−-]\d+|[23])?"
FACTOR = ATOM + POWER + r"(?![A-Za-zμµ])"
PRODUCT = FACTOR + r"(?:(?:\s*[·⋅×*]\s*|[ \t]+)" + FACTOR + r")*"
DENOMINATOR = r"(?:\(" + PRODUCT + r"\)|" + PRODUCT + r")"
UNIT = r"(?:" + PRODUCT + r"(?:\s*/\s*" + DENOMINATOR + r")*|[%％‰])"
NUM = re.compile(
    r"(?:[<>≤≥=≈]{1,2}\s*)?[+\-−]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)"
    r"(?:[eE][+\-−]?\d+)?(?:[ \t]*" + UNIT + r")?")
FENCE = re.compile(r"^ {0,3}(\x60{3,}|~{3,})")
IGNORE_INLINE = re.compile(r"<!--.*?-->|(?<=\])\([^()\n]*\)|https?://[^\s）)>\]]+", re.S)
RANGE = re.compile(r"(?<![\w.-])\d+(?:\.\d+)?\s*(?:~|～|—|-)\s*\d+(?:\.\d+)?", re.ASCII)
LABEL_RANGE = re.compile(r"(?<![A-Za-z0-9_])([A-Za-z]{1,6})\d+\s*[-~～—]\s*\1\d+(?![A-Za-z0-9_])")
NO_TEST = re.compile(r"(?:未(?:经|做|作|行|进行|开展)|没有(?:进行|做)?)[^，。；\n]{0,10}检验")
STAT_CONTEXT = re.compile(r"(?:[Pq]\s*(?:值)?\s*[<>=≤≥]|置信区间|置信限|\bCI\b|"
                          r"方差分析|秩和检验|置换检验|[tTFZ]\s*检验|Wilcoxon|Fisher|ANOVA|"
                          r"(?:图|表)\s*\d+)", re.I)


@dataclass
class Block:
    line: int
    text: str


def parse(path):
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    blocks, titles, refs = [], [], []
    buffer = []
    start, fence, in_refs, ref_level, offset = 1, "", False, 0, 0
    if lines and lines[0].strip() == "---":
        for index, row in enumerate(lines[1:], 1):
            if row.strip() in ("---", "..."):
                offset = index + 1
                break

    def flush():
        if buffer:
            blocks.append(Block(start, "\n".join(buffer)))
            buffer.clear()

    for number, raw in enumerate(lines[offset:], offset + 1):
        s = raw.strip()
        mark = FENCE.match(raw)
        if fence:
            if mark and mark[1][0] == fence[0] and len(mark[1]) >= len(fence) and s == mark[1]:
                fence = ""
            continue
        if mark:
            flush()
            fence = mark[1]
            continue
        title = re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", s)
        if title:
            flush()
            level, name = len(title[1]), title[2]
            if in_refs and level <= ref_level:
                in_refs = False
            if REF_TITLE.fullmatch(name):
                in_refs, ref_level = True, level
            elif not in_refs:
                titles.append((number, level, name))
            continue
        if REF_TITLE.fullmatch(s):
            flush()
            in_refs, ref_level = True, 6
            continue
        if in_refs:
            if s:
                refs.append((number, s))
            continue
        if not s or re.fullmatch(r"[\s|:\-]+", s):
            flush()
            continue
        if s.startswith("|") or re.match(r"^(?:[-*+]|\d+[.)])\s+", s):
            flush()
            blocks.append(Block(number, raw))
            continue
        if not buffer:
            start = number
        buffer.append(raw)
    flush()
    return blocks, titles, refs


def numeric_ids(value):
    ids = []
    for group in re.split(r"[,，;；、]", value):
        m = re.fullmatch(r"\s*(\d+)(?:\s*[-–—]\s*(\d+))?\s*", group)
        if not m:
            raise ValueError("数字引文格式错误")
        first, last = int(m[1]), int(m[2] or m[1])
        if first < 1 or last < first or last - first > 10000:
            raise ValueError("引文编号范围不合法")
        ids.extend(range(first, last + 1))
    return ids


def cite_key(s):
    return re.sub(r"[\s,，]+", "", unicodedata.normalize("NFKC", s)).casefold()


def citations(blocks, refs, mapping):
    bib, seen, issues = [], {}, []
    for ln, row in refs:
        m = REF_ID.match(row)
        if m:
            bib.append(int(next(i for i in m.groups() if i is not None)))
        elif not bib:
            issues.append(f"L{ln} 书目首条缺少顺序号")
    if bib != list(range(1, len(bib) + 1)):
        issues.append("书目须从 1 连续排列，检查漏号、倒序与重复")
    for block in blocks:
        text = IGNORE_INLINE.sub("", block.text)
        matches = []
        for m in NUM_CITE.finditer(text):
            try:
                matches.append((m.start(), numeric_ids(m[1])))
            except ValueError as error:
                issues.append(f"L{block.line} {error} {m[0]}")
        for m in PAREN.finditer(text):
            for part in re.split(r"[；;]", m[1]):
                # Author–year contract: a comma before the year, enabling reliable disambiguation.
                if not re.fullmatch(r".+?[,，]\s*" + YEAR, part.strip(), re.I):
                    continue
                k = cite_key(part)
                if k in mapping:
                    matches.append((m.start(), [mapping[k]]))
                else:
                    issues.append(f"L{block.line} 作者年份缺少独立映射：{part.strip()}")
        if re.search(r"\[(?:n|N|\?|待引|@[^\]]+)\]", text):
            issues.append(f"L{block.line} 存在未解析引文占位")
        for _, group in sorted(matches, key=lambda item: item[0]):
            for value in group:
                seen.setdefault(value, block.line)
    order = list(seen)
    if order != list(range(1, len(order) + 1)):
        issues.append("正文首现顺序不连续")
    if set(order) - set(bib):
        issues.append("正文有引无条目")
    if set(bib) - set(order):
        issues.append("文末有条目未在正文识别")
    status = "待更正" if issues else ("通过" if bib else "未检出可核引文")
    return {"status": status, "first_seen": order, "first_lines": seen, "bibliography": bib,
            "missing_entries": sorted(set(order) - set(bib)),
            "uncited_entries": sorted(set(bib) - set(order)), "issues": issues}


def rules(private, rules_file=RULES):
    rows = []
    for number, row in enumerate(rules_file.read_text(encoding="utf-8-sig").splitlines(), 1):
        cells = [x.strip() for x in row.strip("|").split("|")]
        if cells[0] in ("禁用", "需核"):
            if len(cells) != 3 or not cells[1] or not cells[2]:
                raise ValueError(f"措辞表第 {number} 行须填写处理级别、表述与改写方向")
            rows.append(tuple(cells))
    if not rows:
        raise ValueError(f"措辞表未包含可用的禁用或需核条目：{rules_file.name}")
    if private:
        for line in private.read_text(encoding="utf-8-sig").splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                rows.append(("禁用", line.strip(), "按作者的私有术语表复核"))
    return rows


def style(blocks, titles, rule_list):
    hits = []
    for block in blocks + [Block(ln, name) for ln, _, name in titles]:
        for index, line in enumerate(block.text.splitlines(), block.line):
            for level, term, advice in rule_list:
                for m in re.finditer(re.escape(term), line):
                    kind, message = level, advice
                    method_term = line[m.end():].startswith(("性水平", "性阈值", "性检验"))
                    if term == "显著" and not method_term:
                        if NO_TEST.search(block.text) or not STAT_CONTEXT.search(block.text):
                            kind = "需补证"
                            message = "核实同一比较的统计依据及其正式图表引用。描述性比较直接写方向与数值"
                    hits.append({"line": index, "column": m.start() + 1, "level": kind,
                                 "term": term, "advice": message})
            for m in chain(RANGE.finditer(line), LABEL_RANGE.finditer(line)):
                prefix = line[max(0, m.start() - 12):m.start()]
                if not re.search(r"(?:图|表|Fig\.?|Table|GB/T)\s*$", prefix, re.I):
                    hits.append({"line": index, "term": m[0], "level": "需核",
                                 "advice": "若为范围改用 –；日期、负号、标识符保留"})
    for ln, level, title in titles:
        body = re.sub(r"^(?:第[一二三四五六七八九十\d]+章|[\d.]+)\s*", "", title)
        length = len(re.sub(r"\s", "", body))
        bounds = {1: (18, 26), 3: (12, 22), 4: (12, 22)}.get(level)
        if bounds and not bounds[0] <= length <= bounds[1]:
            hits.append({"line": ln, "term": title, "level": "需核",
                         "advice": f"标题长 {length} 个非空字符，建议 {bounds[0]}–{bounds[1]}；结合目录判断"})
    return hits


def numbers(block):
    text = NUM_CITE.sub("", IGNORE_INLINE.sub("", block.text))
    text = PAREN.sub(lambda m: "" if re.search(r"[,，]\s*" + YEAR, m[1]) else m[0], text)
    return [re.sub(r"\s+", "", m[0]).replace("−", "-").replace("％", "%") for m in NUM.finditer(text)]


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def paragraphs(old, new, map_path):
    if map_path:
        groups = read_json(map_path)
        if not isinstance(groups, list):
            raise ValueError("段落映射须为数组")
        for field, target in (("old", old), ("new", new)):
            ids = []
            for g in groups:
                if not isinstance(g, dict) or not isinstance(g.get(field), list):
                    raise ValueError("每组须包含 old 和 new 两个段号数组")
                ids.extend(g[field])
            if any(type(x) is not int for x in ids) or sorted(ids) != list(range(1, len(target) + 1)):
                raise ValueError(f"映射 {field} 侧必须覆盖全部段且恰好一次")
    else:
        groups = [{"old": [n] if n <= len(old) else [], "new": [n] if n <= len(new) else []}
                  for n in range(1, max(len(old), len(new)) + 1)]
    differences = []
    for group in groups:
        a = [v for idx in group["old"] for v in numbers(old[idx - 1])]
        b = [v for idx in group["new"] for v in numbers(new[idx - 1])]
        if a != b:
            differences.append({**group, "before": a, "after": b,
                                "reason": "顺序变化" if Counter(a) == Counter(b) else "数值、符号或单位变化"})
    return {"old_count": len(old), "new_count": len(new), "groups": len(groups),
            "alignment_needed": not map_path and len(old) != len(new), "differences": differences}


def passages(block):
    return HAN.findall(NUM_CITE.sub(" ", IGNORE_INLINE.sub(" ", block.text)))


def grams(run):
    return (run[i:i + WIDTH] for i in range(len(run) - WIDTH + 1))


def overlap(old, new):
    baseline = {g for block in (old or []) for run in passages(block) for g in grams(run)}
    occurrences = {}
    runs = [passages(block) for block in new]
    for pid, parts in enumerate(runs, 1):
        for part in parts:
            for gram in grams(part):
                first = occurrences.setdefault(gram, pid)
                if first != pid:
                    occurrences[gram] = 0  # At least two distinct paragraphs.
    details = []
    for pid, parts in enumerate(runs, 1):
        den = before = repeat = 0
        for part in parts:
            den += len(part)
            end_old = end_self = 0
            for pos, gram in enumerate(grams(part)):
                end = pos + WIDTH
                if gram in baseline:
                    before += end - max(pos, end_old)
                    end_old = end
                if occurrences[gram] == 0:
                    repeat += end - max(pos, end_self)
                    end_self = end
        details.append({"paragraph": pid, "line": new[pid - 1].line, "han": den,
                        "from_old": before, "cross_paragraph": repeat})
    den = sum(d["han"] for d in details)
    a = sum(d["from_old"] for d in details)
    b = sum(d["cross_paragraph"] for d in details)
    return {"window": WIDTH, "han": den, "old_covered": a if old is not None else None,
            "self_covered": b, "old_percent": 100 * a / den if den and old is not None else None,
            "self_percent": 100 * b / den if den else None, "by_paragraph": details}


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("new", type=Path, help="待审 UTF-8 Markdown")
    cli.add_argument("--old", type=Path, help="作者采用的对照稿")
    cli.add_argument("--paragraph-map", type=Path, help='完整映射 JSON，例如 [{"old":[1],"new":[1,2]}]')
    cli.add_argument("--cite-map", type=Path, help='作者年份映射 JSON，例如 {"作者甲, 2001a": 1}')
    cli.add_argument("--extra-terms", type=Path, help="私有禁用词 UTF-8 文件，每行一词")
    cli.add_argument("--rules-file", type=Path, default=RULES, help="替代通用 Markdown 措辞表，默认读取工具仓库内的版本")
    cli.add_argument("--max-old-overlap", type=float, metavar="PCT", help="旧稿重合率须低于此百分数")
    cli.add_argument("--max-self-overlap", type=float, metavar="PCT", help="跨段重复率须低于此百分数")
    cli.add_argument("--fail-review", action="store_true", help="需人工复核的用语也使返回码为 1")
    cli.add_argument("--output", type=Path, help="新建 JSON 报告，默认标准输出")
    args = cli.parse_args()
    try:
        if not args.old and (args.paragraph_map or args.max_old_overlap is not None):
            raise ValueError("段落映射和新旧稿阈值需要 --old")
        if any(v is not None and not 0 <= v <= 100 for v in (args.max_old_overlap, args.max_self_overlap)):
            raise ValueError("百分比范围为 0–100")
        new, titles, refs = parse(args.new)
        old = parse(args.old)[0] if args.old else None
        cite_map = read_json(args.cite_map) if args.cite_map else {}
        if not isinstance(cite_map, dict) or any(type(v) is not int or v < 1 for v in cite_map.values()):
            raise ValueError("作者年份须映射到正整数")
        normalized = {cite_key(k): v for k, v in cite_map.items()}
        if len(normalized) != len(cite_map):
            raise ValueError("引文映射键归一化后重名")
        checks = paragraphs(old, new, args.paragraph_map) if old is not None else None
        citations_report = citations(new, refs, normalized)
        wording = style(new, titles, rules(args.extra_terms, args.rules_file))
        rates = overlap(old, new)
        flags = [name for name, limit in (("old_percent", args.max_old_overlap),
                                         ("self_percent", args.max_self_overlap))
                 if limit is not None and (rates[name] is None or rates[name] >= limit)]
        failed = (not new or citations_report["issues"] or flags or
                  any(row["level"] in ("禁用", "需补证") or args.fail_review for row in wording)
                  or (checks and (checks["differences"] or checks["alignment_needed"])))
        report = {"pass": not bool(failed), "nonempty_body": bool(new), "style": wording,
                  "style_counts": dict(Counter(row["level"] for row in wording)),
                  "numbers": checks, "overlap": rates, "threshold_flags": flags,
                  "citations": citations_report}
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        ascii_json = not args.output and encoding.lower().replace("-", "") != "utf8"
        output = json.dumps(report, ensure_ascii=ascii_json, indent=2)
        if args.output:
            with args.output.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(output + "\n")
        else:
            print(output)
    except (ValueError, OSError) as error:
        cli.exit(2, str(error) + "\n")
    cli.exit(int(bool(failed)))


if __name__ == "__main__":
    main()
