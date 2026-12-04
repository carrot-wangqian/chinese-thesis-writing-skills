# 纸样干燥与回温练习

在工具仓库根目录运行。两份 Markdown、文末两条示范书目和下表均为教学虚构材料。这里的“纸样教学组”是虚构的团体作者。三个记录分别对应一个读数，未进行假设检验。

| 底表行键 | 条件 | 对象 | 测量量 | 读数 |
| --- | --- | --- | --- | --- |
| DRY-A | 干燥后 | 纸样甲 | 面密度 | 64.0 g/m² |
| WARM-A | 回温后 | 纸样甲 | 厚度 | 86 µm |
| WARM-B | 回温后 | 纸样乙 | 厚度 | 89 µm |

命令按下列顺序运行，注释给出各自的预期退出码。首次运行时请使用尚未建立过本练习章的工作目录。工具保留已存在的章节和报告，重跑时可另外选一个工作目录。

## 建章与递增版本

```sh
# exit 0
python scripts/init_chapter_workspace.py init --root work/paper-demo --chapter 2 --topic 纸样回温 --date 20300101
# exit 0
python scripts/init_chapter_workspace.py next "work/paper-demo/Chapter_02_纸样回温_20300101_v01/02_分节文稿/01_结果小节一_v01.md"
```

四个分区建在新章目录内。第二条命令复制指定的分节基线，得到 v02。下文直接读取随仓库发布的[带批注原稿](draft_v01.md)和[清稿](draft_v02.md)。

## 扫描批注与验收清稿

```sh
# exit 0
python scripts/scan_bracket_annotations.py examples/draft_v01.md --format markdown
# exit 1
python scripts/scan_bracket_annotations.py examples/draft_v01.md --check-clean
# exit 0
python scripts/scan_bracket_annotations.py examples/draft_v01.md --check-clean --keep-file examples/keep_list.example.json
# exit 0
python scripts/scan_bracket_annotations.py examples/draft_v02.md --check-clean --output work/paper-demo/clean.json
```

原稿的修改指令、逻辑疑问和核实请求分别在第 3 行第 33 列、第 5 行第 14 列和第 7 行第 36 列。第二条命令故意用原稿验收，报告 3 条未获准残留。第三条演示逐条许可，只有文本与位置都一致才计入。最后一条报告应有 0 条批注。实际处理时，许可由作者决定，逐条答复另存审计区。

本例在 `04_核验与审计` 归档的处理对照表如下。行列号对应作者交回的原稿。

| 序号 | 原稿位置 | 原批注 | 处理动作或明确答复 |
| --- | --- | --- | --- |
| 1 | 第 3 行，第 33 列 | 【删去句首套话】 | 删去套话。纸样甲的面密度仍为 64.0 g/m²，对应 DRY-A。 |
| 2 | 第 5 行，第 14 列 | 【请说明比较的是厚度还是厚度变化量？】 | 比较回温后的厚度。已合并两段，在清稿中写明比较量和两组读数。 |
| 3 | 第 7 行，第 36 列 | 【核对底表中的单位】 | WARM-A 与 WARM-B 的单位均为 µm。清稿保留 86 µm、89 µm 及其组别。 |

## 对照措辞、数值和引文

```sh
# exit 1
python scripts/check_thesis_style_and_dedup.py examples/draft_v01.md --extra-terms examples/extra_terms.example.txt --cite-map examples/cite_map.example.json
# exit 1
python scripts/check_thesis_style_and_dedup.py examples/draft_v02.md --old examples/draft_v01.md
# exit 0
python scripts/check_thesis_style_and_dedup.py examples/draft_v02.md --old examples/draft_v01.md --paragraph-map examples/paragraph_map.example.json --output work/paper-demo/comparison.json
# exit 0
python scripts/check_thesis_style_and_dedup.py examples/draft_v02.md --rules-file skills/thesis-style-anti-ai/references/blacklist_and_replacements.md
```

第一条可定位通用表的“需要说明的是”和附加词“厚度接近”，两条文献按 1、2 首现。第二条提示原稿 3 段与清稿 2 段需要对齐。第三条把原稿第 2、3 段合到清稿第 2 段，数值差异为空。本练习批注没有测量数，真实批注若含数字，先保留原稿并从经确认的无批注基线做数值对照。最后一条显式选择通用表，也可叠加个人增补词。

## 用合成 Word 包验证校对修复

```sh
# exit 0
python scripts/fix_docx_ooxml_proofing.py --help
# exit 0
python -m unittest discover -s tests -p test_docx.py -v
```

测试会在临时目录内构造带引文域的最小 DOCX，调用修复脚本，再校验域代码、书目、关系、图片字节与校对设置。真实稿件封版时仍需在 Word 中用 Zotero 刷新。[排版与活引文手册](../skills/thesis-docx-zotero-publish/references/word_zotero_playbook.md)
