"""建立章节四区，或为已选基线创建下一个版本。"""
import argparse
import datetime as dt
import os
from pathlib import Path
import re
import sys
import shutil
import tempfile


TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
ZONES = ("01_数据与图表", "02_分节文稿", "03_全章合稿与校样", "04_核验与审计")
SECTIONS = ("00_前言与方法", "01_结果小节一", "02_结果小节二",
            "03_结果小节三", "04_结果小节四", "05_讨论与小结")
VERSION = re.compile(r"(?:^|(?<=_))v(\d{2,})(?=_|\.|$)")


def build(stage):
    data, drafts, merged, audit = (stage / name for name in ZONES)
    for folder in (data / "终图", data / "底表", data / "预览", drafts, merged, audit):
        folder.mkdir(parents=True, exist_ok=True)
    for section in SECTIONS:
        ledger = audit / section / "v01"
        evidence = data / "证据索引" / section / "v01"
        ledger.mkdir(parents=True)
        evidence.mkdir(parents=True)
        for source in sorted((TEMPLATES / "section_templates").glob("*.md")):
            dest = evidence if source.name.startswith("02_") else ledger
            shutil.copyfile(source, dest / source.name)
        with (drafts / (section + "_v01.md")).open("x", encoding="utf-8", newline="\n") as draft:
            draft.write("# " + section.split("_", 1)[1] + "\n\n")
    with (audit / "章级索引_v01.md").open("x", encoding="utf-8", newline="\n") as index:
        index.write("# 章级采用记录\n\n| 小节 | 采用稿 | 签发轮次 | 定论与图号 | 待核项 |\n"
                    "| --- | --- | --- | --- | --- |\n")
    shutil.copyfile(TEMPLATES / "lessons_learned.template.md", audit / "复盘_v01.md")


def init(args):
    if not 1 <= args.chapter <= 999:
        raise ValueError("章号取 1 至 999")
    topic = args.topic
    if (not topic.strip() or topic != topic.strip() or topic.endswith(".")
            or topic in (".", "..") or re.search(r'[<>:"/\\|?*\x00-\x1f]', topic)):
        raise ValueError("主题应为一个可移植的文件名片段")
    if not re.fullmatch(r"\d{8}", args.date):
        raise ValueError("日期采用 YYYYMMDD")
    dt.datetime.strptime(args.date, "%Y%m%d")
    expected = {"00_dossier.md", "01_task_brief.md", "02_evidence_index.md",
                "03_ready_manifest.md", "04_draft_and_audit.md"}
    if {p.name for p in (TEMPLATES / "section_templates").glob("*.md")} != expected:
        raise ValueError("请从保留完整 templates/ 的工具仓库运行")
    parent = args.root.resolve()
    parent.mkdir(parents=True, exist_ok=True)
    dest = parent / f"Chapter_{args.chapter:02d}_{topic}_{args.date}_v01"
    # An exclusive lock coordinates concurrent initializers before the atomic rename.
    lock = parent / ("." + dest.name + ".init-lock")
    with lock.open("x", encoding="utf-8") as handle:
        handle.write(str(os.getpid()))
    try:
        if os.path.lexists(dest):
            raise FileExistsError(f"章节已存在，原样保留：{dest.name}")
        with tempfile.TemporaryDirectory(dir=parent) as tmp:
            stage = Path(tmp) / "chapter"
            stage.mkdir()
            build(stage)
            if os.path.lexists(dest):
                raise FileExistsError(dest)
            stage.rename(dest)
    finally:
        lock.unlink()
    return dest


def next_version(source):
    if not source.is_file():
        raise ValueError("基线必须是已有文件")
    candidates = list(VERSION.finditer(source.name))
    if len(candidates) != 1:
        raise ValueError("文件名应含一个独立的 vNN，如 观察_v01.md 或 v01_合稿.md")
    match = candidates[0]
    a, b = match.span(1)
    family = re.compile(re.escape(source.name[:a]) + r"(\d{2,})" + re.escape(source.name[b:]))
    numbers = [int(m[1]) for p in source.parent.iterdir()
               for m in [family.fullmatch(p.name)] if m]
    number = max(numbers) + 1
    while True:
        dest = source.with_name(source.name[:a] + str(number).zfill(b - a) + source.name[b:])
        try:
            stream = dest.open("xb")
            break
        except FileExistsError:
            number += 1
    try:
        with stream, source.open("rb") as original:
            shutil.copyfileobj(original, stream)
    except BaseException:
        dest.unlink()
        raise
    return dest


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="cmd", required=True)
    start = subs.add_parser("init", help="新建章节及分节模板")
    start.add_argument("--root", type=Path, default=Path("."), help="章节的父目录")
    start.add_argument("--chapter", type=int, required=True, help="章号")
    start.add_argument("--topic", required=True, help="主题短名")
    start.add_argument("--date", default=dt.date.today().strftime("%Y%m%d"), help="YYYYMMDD，默认本地日期")
    copy = subs.add_parser("next", help="由指定基线生成下一个可用版本")
    copy.add_argument("file", type=Path, help="带 vNN 的文件")
    args = cli.parse_args()
    try:
        print(init(args) if args.cmd == "init" else next_version(args.file))
    except (ValueError, OSError) as error:
        cli.exit(2, str(error) + "\n")


if __name__ == "__main__":
    main()
