"""在新文件中修复中文校对。XML 按命名空间识别，以 UTF-8 字节切片修改。"""
import argparse
from copy import copy
from dataclasses import dataclass, field
from pathlib import Path
import re
import sys
import shutil
import tempfile
from xml.parsers import expat
import zipfile


WML = {"http://schemas.openxmlformats.org/wordprocessingml/2006/main",
       "http://purl.oclc.org/ooxml/wordprocessingml/main"}
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
TAG = re.compile(rb"""<(?:[^>"']|"[^"]*"|'[^']*')+>""")
ATTR = re.compile(rb"""\s+([^\s=/>]+)\s*=\s*(["'])(.*?)\2""", re.S)
# CT_Settings order. mathPr and schemaLibrary are foreign-namespace particles.
SETTINGS = """
writeProtection view zoom removePersonalInformation removeDateAndTime doNotDisplayPageBoundaries
displayBackgroundShape printPostScriptOverText printFractionalCharacterWidth printFormsData
embedTrueTypeFonts embedSystemFonts saveSubsetFonts saveFormsData mirrorMargins alignBordersAndEdges
bordersDoNotSurroundHeader bordersDoNotSurroundFooter gutterAtTop hideSpellingErrors
hideGrammaticalErrors activeWritingStyle proofState formsDesign attachedTemplate linkStyles
stylePaneFormatFilter stylePaneSortMethod documentType mailMerge revisionView trackRevisions
doNotTrackMoves doNotTrackFormatting documentProtection autoFormatOverride styleLockTheme styleLockQFSet
defaultTabStop autoHyphenation consecutiveHyphenLimit hyphenationZone doNotHyphenateCaps
showEnvelope summaryLength clickAndTypeStyle defaultTableStyle evenAndOddHeaders bookFoldRevPrinting
bookFoldPrinting bookFoldPrintingSheets drawingGridHorizontalSpacing drawingGridVerticalSpacing
displayHorizontalDrawingGridEvery displayVerticalDrawingGridEvery doNotUseMarginsForDrawingGridOrigin
drawingGridHorizontalOrigin drawingGridVerticalOrigin doNotShadeFormData noPunctuationKerning
characterSpacingControl printTwoOnOne strictFirstAndLastChars noLineBreaksAfter noLineBreaksBefore
savePreviewPicture doNotValidateAgainstSchema saveInvalidXml ignoreMixedContent alwaysShowPlaceholderText
doNotDemarcateInvalidXml saveXmlDataOnly useXSLTWhenSaving saveThroughXslt showXMLTags
alwaysMergeEmptyNamespace updateFields hdrShapeDefaults footnotePr endnotePr compat docVars rsids mathPr
uiCompat97To2003 attachedSchema themeFontLang clrSchemeMapping doNotIncludeSubdocsInStats
doNotAutoCompressPictures forceUpgrade captions readModeInkLockDown smartTagType schemaLibrary
shapeDefaults doNotEmbedSmartTags decimalSymbol listSeparator
""".split()
RANK = {name: i for i, name in enumerate(SETTINGS)}


def parts(name):
    fields = name.split("|")
    if len(fields) == 1:
        return "", name, ""
    return fields[0], fields[1], fields[2] if len(fields) == 3 else ""


@dataclass(eq=False)
class Node:
    uri: str
    name: str
    prefix: str
    start: int
    head_end: int
    bindings: dict
    attrs: dict
    children: list = field(default_factory=list)
    close: int = 0
    end: int = 0

    def qname(self):
        return ((self.prefix + ":" if self.prefix else "") + self.name).encode()


def xml_index(data, *, story=False):
    if b"\x00" in data[:128]:
        raise ValueError("待改 XML 需要 UTF-8 编码")
    parser = expat.ParserCreate(namespace_separator="|")
    parser.namespace_prefixes = True
    stack, scopes, pending, selected = [], [{}], {}, []

    def declaration(version, encoding, standalone):
        if encoding and encoding.lower().replace("-", "") != "utf8":
            raise ValueError("待改 XML 需要 UTF-8 编码")

    def reject_dtd(*_):
        raise ValueError("Word XML 不应包含文档类型声明")

    def start(name, attributes):
        uri, local, prefix = parts(name)
        scope = scopes[-1]
        if pending:
            scope = {**scope, **pending}
            pending.clear()
        scopes.append(scope)
        node = None
        if not story or (uri in WML and local == "proofErr"):
            pos = parser.CurrentByteIndex
            tag = TAG.match(data, pos)
            if not tag:
                raise ValueError("无法定位 XML 起始标签")
            attrs = {}
            for key in attributes:
                ns, attr, pre = parts(key)
                if ns == uri:
                    attrs[attr] = (pre + ":" + attr if pre else attr).encode()
            node = Node(uri, local, prefix, pos, tag.end(), scope, attrs)
            if story or not stack:
                selected.append(node)
            else:
                stack[-1].children.append(node)
        stack.append(node)

    def end(_):
        node = stack.pop()
        scopes.pop()
        if node is None:
            return
        if data[node.head_end - 2:node.head_end] == b"/>":
            node.close = node.end = node.head_end
        else:
            node.close = parser.CurrentByteIndex
            node.end = data.index(b">", node.close) + 1

    parser.XmlDeclHandler = declaration
    parser.StartDoctypeDeclHandler = reject_dtd
    parser.StartNamespaceDeclHandler = lambda prefix, uri: pending.update({prefix or "": uri})
    parser.StartElementHandler, parser.EndElementHandler = start, end
    parser.Parse(data, True)
    return selected


def root_of(data, expected):
    root = xml_index(data)[0]
    if root.name != expected or root.uri not in WML:
        raise ValueError("非受支持的 Word 部件：" + expected)
    return root


def local_prefix(node):
    if node.prefix:
        return node.prefix.encode() + b":", b""
    for key, uri in node.bindings.items():
        if key and uri == node.uri:
            return key.encode() + b":", b""
    key = "wpfix"
    while key in node.bindings:
        key += "x"
    return key.encode() + b":", b' xmlns:' + key.encode() + b'="' + node.uri.encode() + b'"'


def new_element(parent, name, values):
    prefix, declaration = local_prefix(parent)
    attributes = b"".join(b" " + prefix + k.encode() + b'="' + v.encode() + b'"'
                          for k, v in values.items())
    return b"<" + prefix + name.encode() + declaration + attributes + b"/>"


def patched_header(data, node, values):
    head = data[node.start:node.head_end]
    missing = dict(values)
    keys = {q: k for k, q in node.attrs.items()}

    def update(match):
        key = keys.get(match[1])
        if key not in missing:
            return match[0]
        value = missing.pop(key).encode()
        a, b = match.start(3) - match.start(), match.end(3) - match.start()
        return match[0][:a] + value + match[0][b:]

    head = ATTR.sub(update, head)
    if missing:
        prefix, declaration = local_prefix(node)
        extra = declaration + b"".join(b" " + prefix + k.encode() + b'="' + v.encode() + b'"'
                                      for k, v in missing.items())
        i = -2 if head.endswith(b"/>") else -1
        head = head[:i] + extra + head[i:]
    return head


def child(parent, name):
    found = [n for n in parent.children if n.uri == parent.uri and n.name == name]
    if len(found) > 1:
        raise ValueError("重复的单例元素：" + name)
    return found[0] if found else None


def edits(data, operations):
    chunks, end = [], 0
    for start, stop, value in sorted(operations, key=lambda op: op[0]):
        if start < end:
            raise ValueError("XML 修改位置重叠")
        chunks.extend((data[end:start], value))
        end = stop
    chunks.append(data[end:])
    return b"".join(chunks)


def insert(data, parent, payload, anchor=None):
    if data[parent.head_end - 2:parent.head_end] == b"/>":
        return edits(data, [(parent.head_end - 2, parent.head_end,
                             b">" + payload + b"</" + parent.qname() + b">")])
    pos = anchor.start if anchor is not None else parent.close
    return edits(data, [(pos, pos, payload)])


def fix_styles(data):
    chain = ("docDefaults", "rPrDefault", "rPr", "lang")
    for depth, name in enumerate(chain):
        parent = root_of(data, "styles")
        for existing in chain[:depth]:
            parent = child(parent, existing)
        if any(n.uri == MC and n.name == "AlternateContent" for n in parent.children):
            raise ValueError("默认样式含条件分支，请先确定采用的分支")
        node = child(parent, name)
        if node:
            if name == "lang":
                head = patched_header(data, node, {"eastAsia": "zh-CN"})
                data = edits(data, [(node.start, node.head_end, head)])
            continue
        if name == "lang":
            later = {"eastAsianLayout", "specVanish", "oMath", "rPrChange"}
            anchor = next((n for n in parent.children if n.name in later or n.uri != parent.uri), None)
        else:
            anchor = next(iter(parent.children), None)
        attrs = {"eastAsia": "zh-CN"} if name == "lang" else {}
        data = insert(data, parent, new_element(parent, name, attrs), anchor)
    return data


def rank(node):
    if node.uri in WML:
        if node.name not in RANK:
            raise ValueError("遇到未知 CT_Settings 子项：" + node.name)
        return RANK[node.name]
    if node.name == "mathPr" and node.uri.endswith("/math"):
        return RANK["mathPr"]
    if node.name == "schemaLibrary" and node.uri.endswith("/schemaLibrary"):
        return RANK["schemaLibrary"]
    if node.uri == MC and node.name == "AlternateContent":
        raise ValueError("settings 含条件分支，无法唯一确定插入位置")
    return len(RANK)


def fix_settings(data):
    root = root_of(data, "settings")
    target = {"hideSpellingErrors": {}, "hideGrammaticalErrors": {},
              "proofState": {"spelling": "clean", "grammar": "clean"},
              "themeFontLang": {"eastAsia": "zh-CN"}}
    originals, payloads = {}, {}
    for name, fields in target.items():
        node = child(root, name)
        if node:
            originals[name] = node
            if name.startswith("hide") and "val" in node.attrs:
                fields = {"val": "1"}
            payloads[name] = patched_header(data, node, fields) + data[node.head_end:node.end]
        else:
            payloads[name] = new_element(root, name, fields)
    order = [rank(n) for n in root.children]
    if len(originals) == len(target) and order == sorted(order):
        return edits(data, [(n.start, n.end, payloads[key]) for key, n in originals.items()])
    data = edits(data, [(n.start, n.end, b"") for n in originals.values()])
    others = [rank(n) for n in root_of(data, "settings").children]
    if others != sorted(others):
        raise ValueError("其他 CT_Settings 子项已乱序，请先核对原件")
    for name, payload in payloads.items():
        root = root_of(data, "settings")
        anchor = next((n for n in root.children if rank(n) > RANK[name]), None)
        data = insert(data, root, payload, anchor)
    positions = [rank(n) for n in root_of(data, "settings").children]
    if positions != sorted(positions):
        raise ValueError("设置子项次序校验失败")
    return data


def remove_marks(data):
    marks = xml_index(data, story=True)
    if any(data[n.head_end:n.close].strip() for n in marks):
        raise ValueError("proofErr 意外含有内容，已停止")
    return edits(data, [(n.start, n.end, b"") for n in marks]), len(marks)


PROOF_MARKERS = tuple("proofErr".encode(e) for e in ("utf-8", "utf-16le", "utf-16be"))


def rewrite(source, output):
    if source.suffix.lower() != ".docx" or output.suffix.lower() != ".docx":
        raise ValueError("输入与新输出均须为 .docx")
    if output.exists() or output.is_symlink() or source.resolve() == output.resolve():
        raise FileExistsError("输出必须是尚不存在的新版本")
    required = {"[Content_Types].xml", "_rels/.rels", "word/document.xml",
                "word/settings.xml", "word/styles.xml"}
    changed, removed = [], 0
    with tempfile.TemporaryDirectory(dir=output.parent) as stage:
        temp = Path(stage) / "result.docx"
        with zipfile.ZipFile(source) as src, zipfile.ZipFile(temp, "w") as dest:
            names = src.namelist()
            if not required <= set(names) or len(names) != len(set(names)):
                raise ValueError("缺少常规 Word 部件或含重复 ZIP 成员")
            if any(n.lower().startswith("_xmlsignatures/") for n in names) or b"digital-signature" in src.read("_rels/.rels"):
                raise ValueError("文件带数字签名，应由签署方处理")
            dest.comment = src.comment
            for info in src.infolist():
                name = info.filename
                if name.startswith("word/") and name.endswith(".xml"):
                    original = src.read(info)
                    data = original
                    if name == "word/settings.xml":
                        data = fix_settings(data)
                    elif name == "word/styles.xml":
                        data = fix_styles(data)
                    if any(marker in data for marker in PROOF_MARKERS):
                        data, count = remove_marks(data)
                        removed += count
                    if data != original:
                        xml_index(data, story=True)
                        changed.append(name)
                    dest.writestr(copy(info), data)
                else:
                    with src.open(info) as inp, dest.open(copy(info), "w") as out:
                        shutil.copyfileobj(inp, out)
        with zipfile.ZipFile(temp) as check:
            if check.testzip() is not None:
                raise ValueError("输出包 CRC 校验失败")
        with temp.open("rb") as inp:
            out = output.open("xb")
            try:
                with out:
                    shutil.copyfileobj(inp, out)
            except BaseException:
                output.unlink()
                raise
    return changed, removed


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input", type=Path, help="已有 Word 或 Zotero 活域版")
    cli.add_argument("output", type=Path, help="尚不存在的新版本 .docx")
    args = cli.parse_args()
    try:
        changed, removed = rewrite(args.input, args.output)
    except (ValueError, OSError, RuntimeError, expat.ExpatError, zipfile.BadZipFile) as error:
        cli.exit(2, str(error) + "\n")
    print(f"已另存 {args.output.name}，清除 {removed} 个校对标记，修改 {len(changed)} 个部件。")
    for name in changed:
        print(name)


if __name__ == "__main__":
    main()
