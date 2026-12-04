"""仅用虚构纸样、临时 OOXML 包和标准库验证 Word 校对修复。"""
import hashlib
import struct
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile
import zlib

from support import CliCase, FIX

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
TYPES = "http://schemas.openxmlformats.org/package/2006/content-types"
MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml."
DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
MARK1 = b'<q:proofErr q:type="spellStart"/>'
MARK2 = b'<q:proofErr q:type="spellEnd"></q:proofErr>'


def word_xml(tag, body):
    return (DECL + f'<q:{tag} xmlns:q="{W}" xmlns:mc="{MC}" xmlns:demo="urn:paper:markup" '
            f'mc:Ignorable="demo">{body}</q:{tag}>').encode()


def relationships(rows):
    body = "".join(f'<Relationship Id="{key}" Type="{R}/{kind}" Target="{target}"/>'
                   for key, kind, target in rows)
    return (DECL + f'<Relationships xmlns="{PKG}">{body}</Relationships>').encode()


def field(parts, shown):
    instruction = "".join('<q:r><q:instrText xml:space="preserve">' + part + '</q:instrText></q:r>'
                          for part in parts)
    return ('<q:r><q:fldChar q:fldCharType="begin"/></q:r>' + instruction +
            '<q:r><q:fldChar q:fldCharType="separate"/></q:r><q:r><q:t>' + shown +
            '</q:t></q:r><q:r><q:fldChar q:fldCharType="end"/></q:r>')


def paper_pixel():
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(b"\x00\xf1\xec\xe0")) + chunk(b"IEND", b""))


def fixture():
    types = ('<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             '<Default Extension="png" ContentType="image/png"/>')
    for name, kind in [("document", "document.main"), ("settings", "settings"),
                       ("styles", "styles"), ("header1", "header")]:
        types += f'<Override PartName="/word/{name}.xml" ContentType="{MIME}{kind}+xml"/>'
    citation = field([" ADDIN ZOTERO_ITEM ", 'CSL_CITATION {"citationID":"PAPER",'
                      '"citationItems":[{"id":1}]} '], "[1]")
    bibliography = field([' ADDIN ZOTERO_BIBL {"uncited":[],"omitted":[]} CSL_BIBLIOGRAPHY '],
                         "纸样教学组. 回温读数记录.")
    story = ("<q:body><q:p>" + MARK1.decode() + "<q:r><q:t>纸样回温</q:t></q:r>" + MARK2.decode() +
             citation + "</q:p><q:p>" + bibliography + '</q:p><q:sectPr><q:headerReference '
             f'xmlns:r="{R}" q:type="default" r:id="rId3"/></q:sectPr></q:body>')
    return {
        "[Content_Types].xml": (DECL + f'<Types xmlns="{TYPES}">{types}</Types>').encode(),
        "_rels/.rels": relationships([("rId1", "officeDocument", "word/document.xml")]),
        "word/document.xml": word_xml("document", story),
        "word/_rels/document.xml.rels": relationships([
            ("rId1", "styles", "styles.xml"), ("rId2", "settings", "settings.xml"),
            ("rId3", "header", "header1.xml"), ("rId4", "image", "media/paper.png"),
            ("rId5", "customXml", "../customXml/item1.xml")]),
        "word/header1.xml": word_xml("hdr", "<q:p>" + MARK1.decode() + MARK2.decode() + "</q:p>"),
        "word/styles.xml": word_xml("styles", '<q:docDefaults><q:rPrDefault><q:rPr>'
                                    '<q:lang q:val="en-GB" q:eastAsia="ja-JP"/>'
                                    '</q:rPr></q:rPrDefault></q:docDefaults>'
                                    '<q:style q:type="character" q:styleId="Paper"><q:rPr>'
                                    '<q:lang q:eastAsia="ja-JP"/></q:rPr></q:style>'),
        "word/settings.xml": word_xml("settings", '<q:gutterAtTop/><q:hideSpellingErrors q:val="0"/>'
                                      '<q:defaultTabStop q:val="720"/><q:themeFontLang q:eastAsia="ja-JP"/>'),
        "word/media/paper.png": paper_pixel(),
        "customXml/item1.xml": b'<paper xmlns="urn:paper:demo">dry</paper>',
    }


class WordTests(CliCase):
    def package(self, parts, name="paper_v01.docx"):
        path = self.folder / name
        with ZipFile(path, "w", ZIP_DEFLATED) as archive:
            archive.comment = "纸样练习".encode()
            for key, data in parts.items():
                archive.writestr(key, data)
        return path

    def test_story_fields_media_styles_and_schema_order(self):
        parts = fixture()
        original = self.package(parts)
        digest = hashlib.sha256(original.read_bytes()).digest()
        new = self.folder / "纸样µm_v02.docx"
        out = self.cli(FIX, original, new, gbk=True)[0]
        self.assertIn("清除 4 个校对标记", out)
        self.assertEqual(hashlib.sha256(original.read_bytes()).digest(), digest)
        with ZipFile(new) as got:
            self.assertEqual(got.comment, "纸样练习".encode())
            self.assertIsNone(got.testzip())
            self.assertEqual(set(got.namelist()), set(parts))
            for key, data in parts.items():
                if key not in ("word/styles.xml", "word/settings.xml"):
                    self.assertEqual(got.read(key), data.replace(MARK1, b"").replace(MARK2, b""), key)
            styles = parts["word/styles.xml"].replace(b'ja-JP', b'zh-CN', 1)
            self.assertEqual(got.read("word/styles.xml"), styles)
            settings = ET.fromstring(got.read("word/settings.xml"))
            self.assertEqual([x.tag.split("}")[-1] for x in settings],
                             ["gutterAtTop", "hideSpellingErrors", "hideGrammaticalErrors",
                              "proofState", "defaultTabStop", "themeFontLang"])
            self.assertEqual(settings[1].get(f"{{{W}}}val"), "1")
            self.assertEqual(settings[3].attrib, {f"{{{W}}}spelling": "clean", f"{{{W}}}grammar": "clean"})
            self.assertEqual(settings[-1].get(f"{{{W}}}eastAsia"), "zh-CN")
        again = self.folder / "paper_v03.docx"
        self.assertIn("修改 0 个部件", self.cli(FIX, new, again)[0])
        with ZipFile(new) as a, ZipFile(again) as b:
            self.assertEqual({k: a.read(k) for k in a.namelist()}, {k: b.read(k) for k in b.namelist()})

    def test_empty_settings_and_default_namespace_styles(self):
        parts = fixture()
        parts["word/styles.xml"] = f'<styles xmlns="{W}"/>'.encode()
        parts["word/settings.xml"] = f'<settings xmlns="{W}"/>'.encode()
        target = self.folder / "paper_v02.docx"
        self.cli(FIX, self.package(parts), target)
        with ZipFile(target) as z:
            styles = ET.fromstring(z.read("word/styles.xml"))
            lang = styles.find("w:docDefaults/w:rPrDefault/w:rPr/w:lang", {"w": W})
            self.assertEqual(lang.get(f"{{{W}}}eastAsia"), "zh-CN")
            self.assertEqual(len(ET.fromstring(z.read("word/settings.xml"))), 4)

    def test_collision_invalid_and_signed_packages_preserve_inputs(self):
        parts = fixture()
        source = self.package(parts)
        before = source.read_bytes()
        self.cli(FIX, source, source, code=2)
        self.assertEqual(source.read_bytes(), before)
        target = self.folder / "paper_v02.docx"
        target.write_bytes(b"keep")
        self.cli(FIX, source, target, code=2)
        self.assertEqual(target.read_bytes(), b"keep")
        target.unlink()
        for label in ("missing", "signed", "broken"):
            changed = parts.copy()
            if label == "missing":
                del changed["word/styles.xml"]
            elif label == "signed":
                changed["_xmlsignatures/sig1.xml"] = b"<demo/>"
            else:
                changed["word/settings.xml"] = b"<settings"
            with self.subTest(label=label):
                self.cli(FIX, self.package(changed), target, code=2)
                self.assertFalse(target.exists())
