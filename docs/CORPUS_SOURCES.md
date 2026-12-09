# EJU 语料来源、清理与复现

本项目的主频率来自 **15 回 JASSO 官方公开 EJU 日本语真题子集与 8 回用户项目过去问转录的合并语料，共 23 个不同考试回次**。两类来源共同参与主频率、入选和排序，来源类别分别标注以便追溯。它不是 JASSO 发布的官方必考词表，也不代表所有历年完整试卷的精确频率。

官网来源核查日期：**2026-12-09**。方法文档于 2026-12-10 恢复更新；这不表示当天重新核查了全部官网文件。逐份 URL、SHA-256、来源类别、页质量和统计角色见 [data/sources.json](../data/sources.json)。

## 1. JASSO 官方公开部分：15 回、45 份 PDF

来源为 [JASSO 过去问题样本目录](https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/)，范围固定为 **2011 年第 1 回至 2018 年第 1 回**。每回包括问题册、听读解原文和听解原文，合计 45 份 PDF。同一回的三个文件合并为一个考试单位，不能当成三套题。

官网栏目名称含“样本”，这里取得的是正式 EJU 过去考试中允许公开的题目子集，不是另行编写的模拟题。2001 年试行题、练习题和其他样题不计入这 15 回。JASSO 来源页说明，只公开取得网页刊载许可的题目；部分阅读与听读解题被移除，PDF 中有版权占位说明。JASSO [常见问题](https://www.jasso.go.jp/faq/ryugaku/eju/examinee/1201407_2756.html) 也说明公开过去问题只包含每回考试的一种试卷，不能外推为该回全部版本。

此前已核查 15 个官方来源页，页面上的 45 个完整 PDF 链接与固定来源索引一致。核查时，2018 年第 2 回、2019 年第 1 回、2020 年第 2 回、2021 年第 1 回的日本语栏目仍显示准备中，不能将同页其他科目的 PDF 或答案表算成已取得的日本语试题。2019 年第 1 回、2021 年第 1 回页面上的“正解”文件也不能为这两回日本语转录提供逐题核验依据。搜索中出现的 2010 年旧官方地址未取得有效 PDF，未计入。

| 回次 | 问题册页数 | 听读解原文页数 | 听解原文页数 | 公开听读解 / 听解题数 | 官方来源 |
| --- | ---: | ---: | ---: | ---: | --- |
| 2011 第 1 回 | 12 | 2 | 9 | 3 / 15 | [JASSO](https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/pastpaper_2011_1.html) |
| 2011 第 2 回 | 12 | 2 | 10 | 3 / 15 | [JASSO](https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/pastpaper_2011_2.html) |
| 2012 第 1 回 | 16 | 3 | 9 | 5 / 15 | [JASSO](https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/pastpaper_2012_1.html) |
| 2012 第 2 回 | 14 | 2 | 9 | 4 / 15 | [JASSO](https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/pastpaper_2012_2.html) |
| 2013 第 1 回 | 19 | 3 | 9 | 6 / 15 | [JASSO](https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/pastpaper_2013_1.html) |
| 2013 第 2 回 | 12 | 1 | 9 | 2 / 15 | [JASSO](https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/pastpaper_2013_2.html) |
| 2014 第 1 回 | 21 | 2 | 9 | 4 / 15 | [JASSO](https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/pastpaper_2014_1.html) |
| 2014 第 2 回 | 47 | 2 | 9 | 3 / 15 | [JASSO](https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/pastpaper_2014_2.html) |
| 2015 第 1 回 | 12 | 1 | 8 | 2 / 15 | [JASSO](https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/pastpaper_2015_1.html) |
| 2015 第 2 回 | 14 | 1 | 9 | 1 / 15 | [JASSO](https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/pastpaper_2015_2.html) |
| 2016 第 1 回 | 21 | 1 | 9 | 1 / 15 | [JASSO](https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/pastpaper_2016_1.html) |
| 2016 第 2 回 | 16 | 2 | 9 | 3 / 15 | [JASSO](https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/pastpaper_2016_2.html) |
| 2017 第 1 回 | 43 | 6 | 9 | 7 / 15 | [JASSO](https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/pastpaper_2017_1.html) |
| 2017 第 2 回 | 50 | 6 | 9 | 6 / 15 | [JASSO](https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/pastpaper_2017_2.html) |
| 2018 第 1 回 | 32 | 1 | 9 | 1 / 15 | [JASSO](https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/pastpaper_2018_1.html) |

表中题数来自核查时官方页面明确列出的音频题号，表示公开范围，不表示完整试卷只有这些题。阅读题的公开数量也随回次变化。

## 2. 用户项目过去问转录：8 回，共同参与主统计

另一部分来源为用户提供的 [yingluom/eju-mock-exam](https://github.com/yingluom/eju-mock-exam/tree/d4cfe355da7decee73fba644a4e276114b0b3743)，固定提交 `d4cfe355da7decee73fba644a4e276114b0b3743`。8 个 JSON 分别为 **2019-1、2020-2、2021-1、2021-2、2022-1、2022-2、2023-1、2023-2**，精确链接与内容哈希记录在 `data/sources.json`。

该仓库的“mock exam”指在线模拟考试的使用方式。README 将内容描述为历年真题，提取脚本也关联本地扫描 PDF；现存部分题图与 JSON 选项可以对应。因此不能仅凭项目名把全部内容断言为编造的模拟题。不过，公开仓库没有提供足以逐字复核全部 JSON 的原始 PDF 哈希和完整页级映射。`scripts/assemble_validate.py` 的题数、选项和答案结构校验不等于原文逐字校对，因此仍保留项目转录的来源标识，不宣称已完成官方原文逐字核对。按用户要求，这 8 回属于主语料，与 JASSO 公开部分共同用于选词和排序。

来源索引用 `kind: user_repository_transcription` 区分项目转录，用 `kind: jasso_official_public_sample` 区分官方公开文件。两类都属于主统计。以唯一 `exam_id` 合并当前 23 回，同一回的多个板块或文件不增加分母；相同文本块与同回重复证据要去重。分来源计数可以作为质量分析列保留，但不能把项目转录排除在主阈值和排名之外。

转录板块不齐全，尤其 2022 年第 2 回、2023 年第 1 回缺听解。某词在缺失板块中未被观察到，不能解释为原试卷没有该词。

`collect_sources()` 采用字段白名单，只读取记述题目、阅读文章、日语题干、选项和听力对话的 `text`。不读取中文解析、范文、评分指导、词汇注释、标签或界面文案。这样也隔离了 2023 年第 2 回 `sampleEssay` 中的异常重复和生成过程文字；它们没有资格作为考试词频。版权占位题干同样要经结构清理后排除。

## 3. 提取方法与质量边界

固定采集记录中，45 个 PDF 的 SHA-256 均不同，共 511 个 PDF 页面，包括封面、说明、空白页和占位页，不能理解成 511 页正文。采集使用 273 页 PDF 文本层和 238 页日文 OCR。各页提取方式和最终清理状态可由来源索引复核；当前保留正文量以 [data/corpus-summary.json](../data/corpus-summary.json) 为准。

原采集使用 Tesseract 5.5.0，通常以 250 dpi 灰度渲染，采用官方 `tessdata_fast` 日文模型。2016 年第 2 回听解的扫描分辨率较低，9 页改用 300 dpi 和 `tessdata_best`，仍保留 `low_resolution_source` 标记。这 9 页的工具置信度为 73.74–78.18；固定记录中全体 OCR 按日文字符加权的工具置信度为 88.86。**这些是工具分数，不是测量得到的文字正确率；原文未经过人工全文校对。**

每页记录 PDF 页码、提取方式、字符数、OCR 置信度和质量标记。部分 PDF 的文字编码映射有问题，能提取版权说明却不能提取正文，因此不能仅凭“存在日文文本层”判断无需 OCR。规范化会处理日文字符间的 OCR 空格和段内软换行，但不保证恢复所有注音、表格和跨行复合词。

## 4. 结构清理与精确局部排除

[data/manual-page-exclusions.json](../data/manual-page-exclusions.json) 包含 **93 个按页排除项**：8 个说明页、1 个封面、1 个练习页、55 个版权占位页、26 个空白或备忘页、2 个扫描噪声页。这是自动清理的补充，不是全部被过滤页面的数量。每项记录 `source_id`、从 1 开始的 PDF 页码、原因、核查依据和 PDF SHA-256。PDF 页码可能与印刷的“日本語－…”编号不同。

另有 6 项 `prefix_trims`，针对 2017 年第 1 回、2017 年第 2 回、2018 年第 1 回的听读解与听解原文第一页。它们同时包含固定练习和正式题：听读解分别从 `1番`、`1番`、`4番` 保留，听解均从 `13番` 保留。裁剪按固定 OCR 文本的边界执行；PDF 哈希或边界不匹配时停止，不能把旧页码规则直接用于新文件。

[data/occurrence-exclusions.json](../data/occurrence-exclusions.json) 另有 **36 条词元用例排除规则，合计绑定 39 个错误出现**。它们针对已定位的 OCR 字片、错误角色字和书目引文，并不代表删除 39 个不同单词。规则以来源 PDF 哈希、来源 ID、页码、候选身份、表层词形和预期次数共同限定，原始与有效词频分开保留。例子与审计行为见 [LEXICAL_REVIEW.md](LEXICAL_REVIEW.md)。

清理遵循以下边界：

- 去除封面须知、固定答题方式、未评分练习、版权占位、页眉页脚、书籍来源引文和独立角色标签。
- `先生：` 这种角色前缀可剥离，正文或提问中的 `先生が…` 仍保留。不会全局删除先生、男子、女子、学生、説明、問題等真实用词。
- 英文版权页脚的 OCR 变体仅在短行、拉丁字母占比和页面边缘等局部条件下处理，不删除正文中正常提及机构的句子。
- 语法组成部分和错误词元在出现位置过滤，保留同一个词在其他位置的真实用例。
- 同回完全相同的文本块只计一次；跨回频率按唯一考试回次计算，不由单篇文章重复次数决定。

## 5. 在本地重新采集

采集由 [scripts/collect_official.py](../scripts/collect_official.py) 完成，依赖 Python、PyMuPDF 和系统 Tesseract 5。脚本直接调用 Tesseract，不需要 `pytesseract`；私有缓存中的日文模型取自官方 [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) 和 [tessdata_best](https://github.com/tesseract-ocr/tessdata_best)，校验模型哈希，不改写系统模型目录。

在项目根目录固定 URL、PDF 哈希及已知提取方法重新取得来源：

```bash
python scripts/collect_official.py \
  --source-manifest data/sources.json \
  --cache-dir .cache/eju-official \
  --workers 4
```

输出的 `.cache/eju-official/official_sources.json` 是重新计算词汇所需的本地清单，指向同一缓存中的 PDF 和逐页文本。只重算官方部分无需 JLPT 词表；正式合并库存还必须纳入固定提交的 8 回项目转录，见 [METHOD.md](METHOD.md#6-复现与恢复构建)。完整组装和从现存库存恢复的输入见 [BUILD.md](BUILD.md)。

不传 `--source-manifest` 时，脚本从官网重新发现固定的 2011-1 至 2018-1 范围，适合检查官网变化，但不再由旧 PDF 哈希固定输入。`--no-ocr` 只检查文本层，遇到扫描页会以不完整状态退出，不能据此宣称完成词频复现。

脚本逐页保存检查点，可复用已完成且哈希匹配的页面。默认 4 个工作线程，每个 OCR 进程限制为 1 个 OpenMP 线程；失败页面明确记录并使任务以不完整状态退出。不同 Tesseract 版本和渲染环境可能产生不同输出，重新采集后仍须检查清理规则和词元差异。

`--public-manifest PATH` 可导出不含原文或本地绝对路径的元数据。复核用原文和短上下文不作为公共词库数据。2026-12-10 的恢复工作保留了先前生成的独立库存与私有核查上下文，不能据此声称全部原始 PDF 或逐页提取缓存仍在当前工作目录中。

## 6. 可公开产物与来源限制

JASSO 来源页说明题目、图像和音频的转载限制。本项目的公开产物为词汇、派生统计、来源链接和方法记录，不包含官方 PDF、整段题文、听力原文或考试音频。卡片例句是教学内容，不把原试题整句复制进牌组；材料的来源与许可分别见 [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)。引用来源不表示 JASSO 制作、认可或推荐本项目。

识别来源必须使用完整 URL 和内容哈希。例如 2018 年第 1 回的两个原文文件都叫 `2018_1script_jaf_lr.pdf`：`2026/02/18` 路径是听读解，`2022/02/04` 路径是听解。按文件名去重会错误丢失一份材料。采集器以回次和板块命名本地文件，保留不同来源。
