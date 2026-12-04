# 中文学位论文写作 Skills

![中文学位论文写作 Skills，从数据底表到可刷新 Word 与 Zotero](docs/assets/banner.png)

![MIT License · Python 3.9+ · Zero Dependencies](docs/assets/badges.svg)

Chinese Thesis Writing Skills is a set of six Agent Skills for writing and revising Chinese-language theses. Four Python standard-library tools help authors track evidence, resolve inline comments, compare numerical claims across drafts, and preserve live Zotero fields in Word.

一套可在本地运行的中文博士论文写作工作流。从一张有行键的底表开始，把分节稿、作者批注、全章合稿与可刷新的 Word 引文连起来。六个 Agent Skills 可以分别调用，四个命令行工具仅使用 Python 3.9 及以上版本的标准库。

## 这套工作流解决什么问题

| 场景 | 使用的 Skill | 可检查的交付物 |
| --- | --- | --- |
| 新章或多轮交接 | [thesis-workspace-init](skills/thesis-workspace-init/SKILL.md) | 四区章目录、独立分节稿、递增版本和采用索引 |
| 正文有汇报口吻，标题或图注需要统稿 | [thesis-style-anti-ai](skills/thesis-style-anti-ai/SKILL.md) | 面向读者的正文、通用措辞对照与独立审计记录 |
| 作者在 Markdown 中就地提问和改稿 | [thesis-bracket-revise](skills/thesis-bracket-revise/SKILL.md) | 全文批注清单、逐条答复、新稿及零残留检查 |
| 小节需要从数据走到可引用的结果 | [thesis-evidence-workflow](skills/thesis-evidence-workflow/SKILL.md) | 任务单、面板底表、证据索引、同轮签发与复盘 |
| 合稿重复，担心改写改变数字或引文 | [thesis-dedup-paraphrase](skills/thesis-dedup-paraphrase/SKILL.md) | 结果与讨论双向去重、逐段数值差及两类汉字重合率 |
| 学位论文 Word 封版或增量返修 | [thesis-docx-zotero-publish](skills/thesis-docx-zotero-publish/SKILL.md) | 双语图表、学位版式、Zotero 活域与校对修复规范 |

## 工作流全景

![六个写作阶段、四区目录与四个命令行工具的关系](docs/assets/workflow-architecture.png)

建章后先把底表、终图与证据索引放入 01 区，签发后在 02 区起草。遇到核数或换图请求，回到 01 区重新签发；局部改写回到分节稿。合稿、降重和 Word 校样在 03 区推进，逐条答复、数值差和修改依据集中放在 04 区。

## 五分钟开始

解压或克隆完整仓库，进入含本 README 的目录。以下命令通用于装有 Python 的终端；Windows 如使用 Python Launcher，可将 `python` 换成 `py -3`。

```sh
python scripts/init_chapter_workspace.py init --root work --chapter 2 --topic 形态变化 --date 20300101
python scripts/init_chapter_workspace.py next "work/Chapter_02_形态变化_20300101_v01/02_分节文稿/01_结果小节一_v01.md"
```

打开生成的 v02 草稿，可先练习一句虚构材料的审改：“回温后两种纸样的厚度接近。【请说明比较的是厚度还是厚度变化量？】”。然后运行全文扫描。

```sh
python scripts/scan_bracket_annotations.py "work/Chapter_02_形态变化_20300101_v01/02_分节文稿/01_结果小节一_v02.md" --format markdown
```

给 Agent 的第一句话可以是：“按 thesis-bracket-revise 处理这份 Markdown。先逐条读出我的批注，用我给的底表回答疑问，另存下一版，交付逐条对照表和残留检查。”尚无底表时，问题记录在审计区。真实数据不随示例仓库分发。

想立即看到扫描结果，可直接使用[纸样练习及命令清单](examples/README.md)。原稿含三条批注，清稿保留三项测量记录；两份文稿均有可核对的预期输出。Windows 终端建议使用 UTF-8。若旧终端不能显示上标或数学符号，两个报告工具可用 `--output` 写出保留原字符的 UTF-8 文件。

![从三条原位批注到带位置的扫描清单、清稿与审计对照表](docs/assets/bracket-revise-demo.png)

## 在四种客户端中启用

把完整仓库放在论文项目根目录下并命名为 `thesis-tools/`。共享脚本、通用词表及模板均从这一目录取用。将下表中的六个 Skill **子目录**连同各自的 references 复制到所选客户端的发现目录。同一客户端只登记一次，以免同名入口重复出现。

| 本地客户端 | 论文项目中的发现目录 | 启用后如何核对 |
| --- | --- | --- |
| Codex CLI／IDE | `.agents/skills/` | 从论文项目启动，在技能选择器或显式请求中选择 thesis-bracket-revise |
| Google Antigravity | `.agents/skills/`；旧版项目也可用 `.agent/skills/` | 在项目的 Customizations／Skills 中查看，显式请求读一份指定技能 |
| Claude Code | `.claude/skills/` | 在论文项目启动，输入 `/thesis-bracket-revise` 查看或调用 |
| Cursor | `.cursor/skills/` | 在支持 Agent Skills 的版本中打开项目，从 Agent 的技能列表或斜杠菜单选用 |

Windows PowerShell 安装示例，在**论文项目根目录**执行。只改第一行就能切换客户端。目标已存在时先比较，不会覆盖已有技能或项目入口。

```powershell
$skillDir = '.agents/skills'
$source = Get-Item -LiteralPath './thesis-tools/skills'
$skills = @(Get-ChildItem -LiteralPath $source.FullName -Directory)
if ($skills.Count -ne 6) { throw '请检查 thesis-tools 是否为完整仓库' }
foreach ($skill in $skills) {
    if (Test-Path -LiteralPath (Join-Path $skillDir $skill.Name)) {
        throw "发现同名技能，请先核对已有版本 $($skill.Name)"
    }
}
New-Item -ItemType Directory -Force -Path $skillDir | Out-Null
foreach ($skill in $skills) {
    Copy-Item -LiteralPath $skill.FullName -Destination $skillDir -Recurse -ErrorAction Stop
}
if (-not (Test-Path -LiteralPath './AGENTS.md')) {
    Copy-Item -LiteralPath './thesis-tools/AGENTS.example.md' -Destination './AGENTS.md'
}
```

macOS／Linux 可在项目根运行 `mkdir -p .agents/skills`，确认各目标技能名尚未占用后，运行 `cp -R thesis-tools/skills/thesis-* .agents/skills/`；Claude Code 或 Cursor 将目标换为上表目录。可以通过文件管理器完成同样的复制。

若已有 AGENTS.md，手动合并[入口模板](AGENTS.example.md)中适用的规则。Claude Code 可在 CLAUDE.md 里引入 `@AGENTS.md`；其他客户端可在已有项目规则中明确要求读该文件。重新打开项目或按客户端提供的刷新方式重新加载，然后让 Agent 报出技能名和实际找到的脚本。执行共享工具时切换到 `thesis-tools/`，或从论文根目录使用 `python thesis-tools/scripts/…`。离线使用命令行检查无需接入模型或 Zotero。

个人禁用词优先放在每行一词的 UTF-8 文本中，通过 `--extra-terms` 加载。直接改通用措辞表时，应同步工具仓库与已安装 Skill 中的对应副本，也可用 `--rules-file` 指定双方采用的那一份。省略该参数时，脚本读取工具仓库随附的表。[规则表格式](skills/thesis-style-anti-ai/references/blacklist_and_replacements.md)

安装依据见[Agent Skills 规范](https://agentskills.io/specification)、[Codex](https://developers.openai.com/codex/skills/)、[Antigravity](https://antigravity.google/docs/skills)、[Claude Code](https://code.claude.com/docs/en/skills) 和 [Cursor](https://cursor.com/docs/context/skills)。

## 工具与模板

| 命令入口 | 输入和输出 |
| --- | --- |
| [init_chapter_workspace.py](scripts/init_chapter_workspace.py) | init 从模板建章；next 从作者选定的基线独占新建版本副本 |
| [scan_bracket_annotations.py](scripts/scan_bracket_annotations.py) | 输入单份 UTF-8 Markdown，生成带行列和原批注的 JSON／Markdown；--check-clean 验收清稿 |
| [check_thesis_style_and_dedup.py](scripts/check_thesis_style_and_dedup.py) | 输入新稿，可加旧稿、段落映射与引文映射。输出措辞、逐段数字、连续 ≥13 汉字覆盖率及文献首现顺排报告 |
| [fix_docx_ooxml_proofing.py](scripts/fix_docx_ooxml_proofing.py) | 输入常规 UTF-8 OOXML 的未签名 DOCX，另存校对修复版，保全引文域与其他部件 |

每个程序自带 `--help`。质检脚本的重合比例是本地文本指标，与知网正式报告的语料和算法不同。Word 活域验收需在具备 Zotero Word 插件的环境实际刷新。目录布局、逐段映射、命令退出码与完整示例见[端到端工作指南](docs/workflow_overview.md)。

## 在自己的论文中使用专业术语与范文

复制[领域词典示例](templates/domain_profile.example.md)到论文项目的 `private/domain_profile.private.md`，填入自己的中英术语、命名依据和采样层级。将认可范文存为 `private/style_anchors.private.md`，记录信息顺序、推断强度及认可原因。[风格锚示例](skills/thesis-style-anti-ai/references/style_anchors_template.md)提供记录格式。仓库的 [.gitignore](.gitignore) 已忽略这些私有文件；论文另用 Git 时，把同样的条目加入论文项目自己的忽略文件。已有文件若已被 Git 跟踪，需要另行处理其跟踪状态。

工作表可在[分节模板目录](templates/section_templates/)中单独取用。已有小节也可只补[复盘表](templates/lessons_learned.template.md)。通用规则与示例按 [MIT License](LICENSE) 发布。

提交改动前可运行 `python -m unittest discover -s tests -v`。贡献方式与发布范围见[贡献指南](CONTRIBUTING.md)和[版本记录](CHANGELOG.md)。
