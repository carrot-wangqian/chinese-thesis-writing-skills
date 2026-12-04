import json
from concurrent.futures import ThreadPoolExecutor

from support import CliCase, EXAMPLES, FIX, INIT, SCAN, STYLE


class WorkspaceTests(CliCase):
    def test_build_and_refuse_overwrite(self):
        args = ("init", "--root", self.folder, "--chapter", 2, "--topic", "纸样回温", "--date", "20300101")
        self.cli(INIT, *args)
        chapter = self.folder / "Chapter_02_纸样回温_20300101_v01"
        data, drafts, merged, audit = sorted(chapter.iterdir())
        self.assertEqual([p.name for p in (data, drafts, merged, audit)],
                         ["01_数据与图表", "02_分节文稿", "03_全章合稿与校样", "04_核验与审计"])
        self.assertEqual(len(list(drafts.glob("*_v01.md"))), 6)
        self.assertFalse(list(merged.iterdir()))
        self.assertEqual(len(list(data.rglob("02_evidence_index.md"))), 6)
        self.assertEqual(len(list(audit.rglob("03_ready_manifest.md"))), 6)
        for page in chapter.rglob("*.md"):
            self.assertNotIn(b"\r", page.read_bytes(), page.name)
        note = next(drafts.iterdir())
        note.write_bytes(b"adopted")
        self.cli(INIT, *args, code=2)
        self.assertEqual(note.read_bytes(), b"adopted")
        self.assertEqual(list(self.folder.iterdir()), [chapter])

    def test_invalid_date_and_topic_leave_no_chapter(self):
        for topic, date in [("纸样回温", "20300230"), ("纸样/回温", "20300101")]:
            with self.subTest(topic=topic):
                self.cli(INIT, "init", "--root", self.folder, "--topic", topic, "--chapter", 2,
                         "--date", date, code=2)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_next_preserves_selected_baseline_under_concurrency(self):
        source = self.file("纸样_v01.md", "原始读数\n")
        newer = self.file("纸样_v03.md", "另一轮记录\n")
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(self.cli, INIT, "next", source) for _ in range(2)]
            for future in futures:
                future.result()
        for name in ("纸样_v04.md", "纸样_v05.md"):
            self.assertEqual((self.folder / name).read_bytes(), source.read_bytes())
        self.assertEqual(newer.read_text("utf-8"), "另一轮记录\n")
        self.cli(INIT, "next", self.file("无版号.md", ""), code=2)


class BracketTests(CliCase):
    def test_positions_categories_keep_and_stale(self):
        a, b = EXAMPLES / "draft_v01.md", EXAMPLES / "draft_v02.md"
        keep = EXAMPLES / "keep_list.example.json"
        r = self.report(SCAN, a, "--check-clean", code=1)
        self.assertEqual([(x["id"], x["line"], x["column"], x["categories"]) for x in r["items"]],
                         [(1, 3, 33, ["修改指令"]), (2, 5, 14, ["学术或逻辑疑问"]), (3, 7, 36, ["数据核实"])])
        self.assertEqual(self.report(SCAN, a, "--keep-file", keep, "--check-clean")["approved"], 3)
        self.assertEqual(self.report(SCAN, b, "--check-clean")["items"], [])
        self.assertEqual(self.report(SCAN, b, "--keep-file", keep, "--check-clean", code=1)["stale_permissions"], 3)

    def test_duplicate_text_requires_distinct_positions_and_handles_newline(self):
        source = self.file("纸样.md", "甲【删去】乙【删去】\n【核查\n底表？】\n")
        keep = self.file("keep.json", json.dumps([{"line": 1, "column": 2, "text": "【删去】"}]))
        r = self.report(SCAN, source, "--check-clean", "--keep-file", keep, code=1)
        self.assertEqual((r["approved"], r["unapproved"]), (1, 2))
        self.assertEqual((r["items"][2]["end_line"], r["items"][2]["end_column"]), (3, 4))
        self.assertEqual(r["items"][2]["categories"], ["数据核实", "学术或逻辑疑问"])

    def test_malformed_brackets_and_permissions(self):
        source = self.file("纸样.md", "】甲【外【内】】乙【】丙【未闭")
        r = self.report(SCAN, source, code=1)
        self.assertEqual({e["reason"] for e in r["syntax_errors"]},
                         {"孤立闭括号", "嵌套开括号", "空批注", "未闭合开括号"})
        invalid = self.file("keep.json", '[{"line":true,"column":1,"text":"【】"}]')
        self.cli(SCAN, source, "--keep-file", invalid, "--check-clean", code=2)


class StyleTests(CliCase):
    def test_default_rules_private_additions_and_override(self):
        source = self.file("纸样.md", "需要说明的是，厚度接近，纸样出现干纹。")
        extra = EXAMPLES / "extra_terms.example.txt"
        r = self.report(STYLE, source, "--extra-terms", extra, code=1)
        self.assertEqual({x["term"] for x in r["style"]}, {"需要说明的是", "厚度接近"})
        rules = self.file("rules.md", "| 禁用 | 干纹 | 记录纹路位置 |\n")
        r = self.report(STYLE, source, "--rules-file", rules, "--extra-terms", extra, code=1)
        self.assertEqual({x["term"] for x in r["style"]}, {"干纹", "厚度接近"})
        for rule in ("空表", "| 禁用 | 演示 | |\n"):
            self.cli(STYLE, source, "--rules-file", self.file("rules.md", rule), code=2)
        self.cli(STYLE, source, "--rules-file", self.folder / "missing.md", code=2)

    def test_significance_requires_evidence(self):
        source = self.file("纸样.md", "回温后纸样的厚度显著增加，未做检验。")
        self.assertEqual(self.report(STYLE, source, code=1)["style_counts"]["需补证"], 1)
        self.file("纸样.md", "显著性水平用于设定纸样比较的判据。")
        self.assertEqual(self.report(STYLE, source)["style_counts"].get("需补证", 0), 0)
        self.cli(STYLE, source, "--fail-review", code=1)

    def test_compound_units_sign_precision_and_order(self):
        text = "面密度 64.0 g/m²，厚度 86 µm，体积 4 cm³，变化 −2.0%，通量 3 mg/(m²·h)。"
        old = self.file("原稿.md", text)
        new = self.file("清稿.md", text.replace("−2.0", "-2.0"))
        self.assertFalse(self.report(STYLE, new, "--old", old)["numbers"]["differences"])
        for before, after in [("64.0", "64"), ("g/m²", "g/m³"), ("µm", "mm"),
                              ("cm³", "cm²"), ("−2.0%", "+2.0%"), ("m²·h", "m²·s")]:
            with self.subTest(change=after):
                self.file("清稿.md", text.replace(before, after))
                r = self.report(STYLE, new, "--old", old, code=1)
                change = r["numbers"]["differences"][0]
                self.assertNotEqual(change["before"], change["after"])
        self.file("清稿.md", "乙为 89 µm，甲为 86 µm。")
        self.file("原稿.md", "甲为 86 µm，乙为 89 µm。")
        self.assertEqual(self.report(STYLE, new, "--old", old, code=1)["numbers"]["differences"][0]["reason"],
                         "顺序变化")

    def test_alignment_and_invalid_maps(self):
        old, new = EXAMPLES / "draft_v01.md", EXAMPLES / "draft_v02.md"
        self.assertTrue(self.report(STYLE, new, "--old", old, code=1)["numbers"]["alignment_needed"])
        report = self.report(STYLE, new, "--old", old, "--paragraph-map", EXAMPLES / "paragraph_map.example.json")
        self.assertEqual(report["numbers"], {"old_count": 3, "new_count": 2, "groups": 2,
                                            "alignment_needed": False, "differences": []})
        for ids in ([1, 1, 3], [1, 2]):
            bad = self.file("map.json", json.dumps([{"old": ids, "new": [1, 2]}]))
            self.cli(STYLE, new, "--old", old, "--paragraph-map", bad, code=2)

    def test_thirteen_han_boundaries_and_both_percentages(self):
        run = "两种纸样均在室温条件下静置回温"
        unit = run[:13]
        self.assertEqual(len(unit), 13)
        old = self.file("原稿.md", unit + "。\n\n丙。")
        new = self.file("清稿.md", unit + "甲。\n\n" + unit + "乙。")
        r = self.report(STYLE, new, "--old", old)["overlap"]
        self.assertEqual((r["window"], r["han"], r["old_covered"], r["self_covered"]), (13, 28, 26, 26))
        self.assertAlmostEqual(r["old_percent"], 2600 / 28)
        self.assertAlmostEqual(r["self_percent"], 2600 / 28)
        self.cli(STYLE, new, "--old", old, "--max-self-overlap", 90, code=1)
        single = self.file("单段.md", unit + "，" + unit)
        self.assertEqual(self.report(STYLE, single)["overlap"]["self_covered"], 0)
        self.file("清稿.md", unit[:6] + "，" + unit[6:] + "。\n\n乙。")
        self.assertEqual(self.report(STYLE, new, "--old", old)["overlap"]["old_covered"], 0)

    def test_reference_order_ranges_and_author_year(self):
        bib = "\n\n## 参考文献\n\n[1] 干燥记录。\n[2] 回温记录。\n"
        source = self.file("纸样.md", "纸样有两项记录[1–2]。" + bib)
        self.assertEqual(self.report(STYLE, source)["citations"]["first_seen"], [1, 2])
        self.file("纸样.md", "核对纸样[2,1,3]。" + bib)
        r = self.report(STYLE, source, code=1)["citations"]
        self.assertEqual(r["missing_entries"], [3])
        self.assertIn("正文首现顺序不连续", r["issues"])
        self.file("纸样.md", "读取干燥与回温记录（纸样教学组，2030a；纸样教学组，2030b）。" + bib)
        self.assertEqual(self.report(STYLE, source, code=1)["citations"]["uncited_entries"], [1, 2])
        self.assertEqual(self.report(STYLE, source, "--cite-map", EXAMPLES / "cite_map.example.json")
                         ["citations"]["status"], "通过")


class LegacyConsoleTests(CliCase):
    def test_scan_gbk_text_json_and_lossless_file(self):
        note = "【核对 g/m²、cm³、µm、− 与 ⁺⁻⁰¹²³】"
        source = self.file("纸样.md", "读数" + note)
        for flags, code in [((), 0), (("--check-clean",), 1)]:
            text = self.cli(SCAN, source, "--format", "markdown", *flags, code=code, gbk=True)[0]
            self.assertIn("批注 1 条", text)
        self.assertEqual(self.report(SCAN, source, gbk=True)["items"][0]["text"], note)
        output = self.folder / "报告.md"
        self.cli(SCAN, source, "--format", "markdown", "--output", output, gbk=True)
        data = output.read_bytes()
        self.assertIn(note, data.decode("utf-8"))
        self.assertFalse(data.startswith(b"\xef\xbb\xbf") or b"\r" in data)
        self.cli(SCAN, source, "--output", output, code=2, gbk=True)
        self.assertEqual(data, output.read_bytes())

    def test_style_gbk_findings_and_lossless_file(self):
        old = self.file("原稿.md", "称量 64.0 g/m²，厚度 86 µm，变化 −2 cm³。")
        new = self.file("清稿.md", "称量 64.0 g/m³，厚度 86 µm，变化 −2 cm³。")
        terms = self.file("用词.txt", "−2 cm³\n")
        options = ("--old", old, "--extra-terms", terms)
        report = self.report(STYLE, new, *options, code=1, gbk=True)
        self.assertEqual(report["style"][0]["term"], "−2 cm³")
        self.assertIn("64.0g/m²", report["numbers"]["differences"][0]["before"])
        self.assertEqual(self.report(STYLE, old, "--old", old, gbk=True)["pass"], True)
        dest = self.folder / "质检.json"
        self.cli(STYLE, new, *options, "--output", dest, code=1, gbk=True)
        data = dest.read_bytes()
        self.assertEqual(json.loads(data), report)
        self.assertIn("86µm".encode(), data)
        self.assertIn("−2 cm³".encode(), data)
        self.assertFalse(data.startswith(b"\xef\xbb\xbf") or b"\r" in data)
        self.cli(STYLE, new, "--output", dest, code=2, gbk=True)
        self.assertEqual(data, dest.read_bytes())

    def test_other_entries_gbk_stdout_and_stderr(self):
        source = self.file("纸样µm_v01.md", "纸样")
        self.cli(INIT, "next", source, gbk=True)
        self.assertTrue((self.folder / "纸样µm_v02.md").exists())
        self.cli(FIX, self.folder / "纸样µm.docx", self.folder / "新稿.docx", code=2, gbk=True)
