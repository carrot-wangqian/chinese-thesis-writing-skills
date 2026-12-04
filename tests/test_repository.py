"""校验公开文本、相对链接、技能元数据和仓库配图，只使用标准库。"""
import codecs
from collections import Counter
import json
import os
from pathlib import Path
import re
import struct
import unittest
from urllib.parse import unquote, urlsplit
import zlib

from support import ROOT

EXPECTED_SKILLS = {
    "thesis-workspace-init", "thesis-style-anti-ai", "thesis-bracket-revise",
    "thesis-evidence-workflow", "thesis-dedup-paraphrase", "thesis-docx-zotero-publish",
}
PNG_DIMENSIONS = {
    "banner.png": (1280, 640), "workflow-architecture.png": (1600, 900),
    "bracket-revise-demo.png": (1500, 760), "word-zotero-proofing.png": (1500, 720),
}
SKIP = {".git", "work", "private", "__pycache__", ".venv", ".idea", ".vscode", ".pytest_cache"}
PRIVACY = {
    "盘符路径": re.compile(r"(?<![a-zA-Z0-9_])[A-Za-z]:[\\/]"),
    "本机或共享路径": re.compile(r"(?<![\w/])/(?:Users|home|mnt|Volumes|private/var|tmp|var/tmp|root|workspace)/[^\s/]+|"
                          r"(?<!\\)\\\\[A-Za-z0-9_-]+\\[A-Za-z0-9_$-]+"),
    "邮箱": re.compile(r"[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+"),
    "手机号": re.compile(r"(?<![A-Za-z0-9])1[3-9]\d{9}(?![A-Za-z0-9])"),
    "学号或实名栏": re.compile(r"(?:学号|学生编号|真实姓名|作者姓名|导师姓名)\s*[:：]\s*"
                         r"(?:[A-Z]?\d{6,16}(?!\d)|[\u3400-\u9fff]{2,4}(?=[\s，。；|]|$))"),
    "具名院校或个人账号栏": re.compile(r"[\u3400-\u9fff]{2,16}(?:大学|学院)(?=[\s，。、；|）(]|$)|"
                              r"(?:账号|用户名|社交帐号)\s*[:：]\s*[A-Za-z][\w.-]{2,}"),
    "样本或内部编号": re.compile(r"(?<![A-Za-z0-9])(?:[A-Z]{2,4}_\d{1,3}[A-Z]\d*|LOC\d{5,}|"
                          r"[A-Z]\d{4,}_\d{4,}|[A-Z]{2}_\d{6,}\.\d+)(?![A-Za-z0-9])"),
}
FENCES = re.compile(r"^ {0,3}(\x60{3,}|~{3,})")
INLINE = re.compile(r"!?\[(?:[^\[\]\n]|\[[^\]\n]*\])*\]\(\s*(?:<([^>]+)>|"
                    r"((?:[^()\s]|\([^()\s]*\))+))(?:\s+[\"'][^\"']*[\"'])?\s*\)")
DEFINITION = re.compile(r"^ {0,3}\[([^\]\n]+)\]:\s*(?:<([^>]+)>|(\S+))", re.M)
REFERENCE = re.compile(r"!?\[([^\]\n]*)\]\[([^\]\n]*)\]")


def release_files():
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith("Chapter_"))
        for name in sorted(files):
            yield Path(base) / name


def public_text(path):
    return path.read_bytes().decode("utf-8")


def markdown_prose(md):
    fence, output = "", []
    for row in md.splitlines():
        mark = FENCES.match(row)
        if mark and not fence:
            fence = mark[1]
        elif fence:
            if mark and mark[1][0] == fence[0] and len(mark[1]) >= len(fence) and row.strip() == mark[1]:
                fence = ""
        else:
            output.append(row)
    return re.sub(r"(\x60+)(.+?)\1", "", "\n".join(output))


def md_targets(md):
    prose = markdown_prose(md)
    definitions = {m[1].casefold(): m[2] or m[3] for m in DEFINITION.finditer(prose)}
    targets = [m[1] or m[2] for m in INLINE.finditer(prose)]
    for m in REFERENCE.finditer(prose):
        label = (m[2] or m[1]).casefold()
        if label not in definitions:
            raise ValueError("缺少引用式链接定义 " + label)
    return targets + list(definitions.values())


def anchors(md):
    result, seen = set(), Counter()
    for title in re.findall(r"^ {0,3}#{1,6}\s+(.+?)\s*#*\s*$", markdown_prose(md), re.M):
        stem = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
        num = seen[stem]
        seen[stem] += 1
        result.add(stem + (f"-{num}" if num else ""))
    result.update(re.findall(r'<a\s+(?:name|id)="([^"]+)"', md, re.I))
    return result


def check_local_link(source, target):
    dest = urlsplit(target)
    if dest.scheme in ("http", "https", "mailto") or dest.netloc:
        return False
    if dest.scheme or dest.path.startswith(("/", "\\")):
        raise ValueError("期望仓库相对路径 " + target)
    path = Path(os.path.abspath(source.parent / unquote(dest.path))) if dest.path else source
    if not path.resolve().is_relative_to(ROOT) or not path.is_relative_to(ROOT) or not path.exists():
        raise ValueError("相对链接失效 " + target)
    # The same spelling must work on a case-sensitive checkout.
    current = ROOT
    for part in path.relative_to(ROOT).parts:
        if part not in {item.name for item in current.iterdir()}:
            raise ValueError("链接大小写不匹配 " + target)
        current = current / part
    if dest.fragment and path.suffix.lower() == ".md" and unquote(dest.fragment) not in anchors(public_text(path)):
        raise ValueError("锚点失效 " + target)
    return True


def valid_frontmatter(md):
    lines = md.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise ValueError("缺少 YAML 边界")
    fields = {}
    for row in lines[1:lines.index("---", 1)]:
        key, sep, value = row.partition(": ")
        if not sep or key in fields or key not in ("name", "description"):
            raise ValueError("元数据字段重复或格式错误")
        if key == "name" and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value) and len(value) <= 64:
            fields[key] = value
        elif key == "description" and value.startswith('"'):
            # Our single-line, JSON-quoted scalars are a valid subset of YAML double-quoted scalars.
            fields[key] = json.loads(value)
        else:
            raise ValueError("元数据应使用规定的标量格式")
    if set(fields) != {"name", "description"} or not 1 <= len(fields["description"]) <= 1024:
        raise ValueError("技能缺少名称或描述")
    return fields


def png_shape(data):
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("PNG 文件签名错误")
    pos, shape, chunks = 8, None, []
    while pos < len(data):
        size, tag = struct.unpack_from(">I4s", data, pos)
        payload = data[pos+8:pos+8+size]
        crc = struct.unpack_from(">I", data, pos+8+size)[0]
        if zlib.crc32(tag + payload) != crc:
            raise ValueError("PNG 块校验失败")
        if tag == b"IHDR":
            width, height, depth, mode, _, _, _ = struct.unpack(">IIBBBBB", payload)
            if depth != 8 or mode != 2:
                raise ValueError("配图应为不透明 8 位 RGB")
            shape = (width, height)
        chunks.append(tag)
        pos += 12 + size
    if not chunks or chunks[0] != b"IHDR" or chunks[-1] != b"IEND" or b"IDAT" not in chunks:
        raise ValueError("PNG 结构不完整")
    if set(chunks) - {b"IHDR", b"IDAT", b"IEND"}:
        raise ValueError("公开图片含额外数据块，请检查附带的元数据")
    return shape


class RepositoryTests(unittest.TestCase):
    def test_six_discoverable_skills(self):
        seen = set()
        for md in (ROOT / "skills").glob("*/SKILL.md"):
            with self.subTest(skill=md.parent.name):
                meta = valid_frontmatter(public_text(md))
                self.assertEqual(meta["name"], md.parent.name)
                self.assertNotIn(meta["name"], seen)
                seen.add(meta["name"])
                purpose, marker, exclusion = meta["description"].partition("不适用")
                self.assertTrue(purpose and marker and exclusion)
        self.assertEqual(seen, EXPECTED_SKILLS)

    def test_relative_links_and_images(self):
        for path in release_files():
            if path.suffix.lower() == ".md":
                for target in md_targets(public_text(path)):
                    with self.subTest(source=path.relative_to(ROOT), link=target):
                        check_local_link(path, target)

    def test_link_checker_catches_missing_definitions_and_files(self):
        with self.assertRaises(ValueError):
            md_targets("![练习][缺图]")
        with self.assertRaises(ValueError):
            check_local_link(ROOT / "README.md", "examples/missing-paper.md")
        with self.assertRaises(ValueError):
            check_local_link(ROOT / "README.md", "examples/DRAFT_v01.md")
        self.assertEqual(md_targets("![纸样][图]\n\n[图]: assets/paper.png"), ["assets/paper.png"])

    def test_synthetic_privacy_signals(self):
        # Assemble synthetic markers so the test file itself remains publishable.
        examples = {
            "盘符路径": "X" + ":" + "/paper",
            "本机或共享路径": "/" + "tmp" + "/paper",
            "邮箱": "paper" + "@" + "example" + ".invalid",
            "手机号": "139" + "0" * 8,
            "学号或实名栏": "学号" + "：" + "0" * 9,
            "具名院校或个人账号栏": "纸样练习" + "学院",
            "样本或内部编号": "AB" + "_2Z",
        }
        for label, value in examples.items():
            with self.subTest(label=label):
                self.assertRegex(value, PRIVACY[label])

    def test_public_text_encoding_and_privacy_patterns(self):
        for path in release_files():
            relative = path.relative_to(ROOT).as_posix()
            with self.subTest(file=relative):
                text = relative
                if path.suffix.lower() != ".png":
                    data = path.read_bytes()
                    self.assertFalse(data.startswith(codecs.BOM_UTF8))
                    self.assertNotIn(b"\r", data)
                    text += "\n" + data.decode("utf-8")
                for label, pattern in PRIVACY.items():
                    self.assertIsNone(pattern.search(text), label)

    def test_images_have_expected_dimensions_budget_and_no_metadata(self):
        folder = ROOT / "docs" / "assets"
        self.assertEqual({p.name for p in folder.glob("*.png")}, set(PNG_DIMENSIONS))
        for name, size in PNG_DIMENSIONS.items():
            with self.subTest(image=name):
                data = (folder / name).read_bytes()
                self.assertLess(len(data), 500_000)
                self.assertEqual(png_shape(data), size)
