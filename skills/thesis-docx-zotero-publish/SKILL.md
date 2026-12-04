---
name: thesis-docx-zotero-publish
description: "生成学位论文 Word 初版、接入 Zotero 活引文、用已有活域稿增量返修或修复东亚校对设置时使用。不适用于只需润色 Markdown 或执行正式查重的任务。"
---

# 封装与返修 Word

1. 读取[排版与活引文手册](references/word_zotero_playbook.md)和[首次生成及增量返修口令](references/gpt_word_prompt_template.md)。锁定学校模板、已采用的 Markdown、图表和文献映射。有 `【…】` 时先按 thesis-bracket-revise 验收。
2. 首次从定稿转换，套用 Word 的标题 1–4、图表题注、三线表、双页眉和页码样式；按实测可用高度检查每一完整图块。已有挂好活域的稿件，直接在它的新版本上增量修改。
3. 以 DOI、PMID、ISBN 或库内已核条目键定位出处。MCP 负责已暴露权限内的元数据检索或校正；用具备 Word 活域能力的 Zotero 插件或受支持集成落地并刷新。凡未刷新或无法回连库的引文在审计区列待验。
4. 在新输出上运行 `python scripts/fix_docx_ooxml_proofing.py 输入_v01.docx 输出_v02.docx`。该工具修复校对标记，元数据或引文问题仍按手册处理。
5. 同一校样用 Word 打开并刷新，复核活引文、书目、字体、双语图表和分页。交付采用的 DOCX、校样状态和实际复核记录；软件不可用时写清尚待完成的检查。
