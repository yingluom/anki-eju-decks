# EJU 选词与统计方法

本项目从 **JASSO 公开过去问与用户提供项目中的过去问共同组成的 EJU 语料**独立发现词汇、计算频率，再为入选词补齐学习材料。JLPT 词表、等级和原牌组是否收录某词，都不决定候选、入选、排序或学习分组。卡片样式参考 egg rolls 模板，教学内容的缺口由本项目继续补齐。

当前来源范围包括 2011 年第 1 回至 2018 年第 1 回的 **15 回 JASSO 官方公开子集**，以及用户题库中的 **8 回过去问转录**，合计 **23 个不同考试回次**。两类来源都参与主统计，保留来源类别以便追溯质量差异。它们不是全部历年完整试卷，观察频率不能解释为 JASSO 官方必考词表或未来考试命中概率。来源清单见 [CORPUS_SOURCES.md](CORPUS_SOURCES.md)。

## 1. 先取得候选，再配置教学内容

生产流程由 [build_vocabulary.py](../scripts/build_vocabulary.py)、[assemble_vocabulary.py](../scripts/assemble_vocabulary.py) 和 [corpus_inventory.py](../scripts/corpus_inventory.py) 组织。候选发现与词频统计不得以已有教学词表为输入边界。

| 阶段 | 处理原则 |
| --- | --- |
| 取得与清理语料 | 官方 PDF 与项目过去问转录都纳入；保留来源哈希、回次、板块和页码或 JSON 定位 |
| 独立提取候选 | 只根据 EJU 语料分词和上下文产生候选；不查询 JLPT 等级决定去留 |
| 计算主频率 | 合并两类来源，以唯一考试回次计数；同回多个文件不能重复增加回次数 |
| 逐项处理异常 | 对 OCR 错词、角色残片、语法组成部分等给出具体位置与理由，不用无出处的全局删词掩盖问题 |
| 补齐教学内容 | 为全部有效且达到频率阈值的候选配置读音、简繁释义、原创例句、注音、译文和音频 |
| 构建与核对 | 比较有效入选集合与实际成卡集合，检查未覆盖项及媒体，验收见 [VERIFICATION.md](VERIFICATION.md) |

没有现成教学内容是需要完成的编写任务，不能成为把符合入选阈值的有效词移出最终牌组的理由。中间待处理清单用于安排审查和补写，不作为发布时静默漏词的许可。若某候选最终排除，必须说明语言学或来源质量上的具体原因，并保留审计记录。

## 2. 计数、去重和排序

主回次频率表示一个词至少有一个有效用例的不同考试回次数。主词元频率表示这些有效用例的累计次数。两者都使用 **JASSO + 用户项目过去问**的合并语料。

同一回的题册、听读解原文、听解原文及其他同回文件属于一个考试单位。一个词在一回出现多次，回次频率只增加 1。同回去除空白后完全相同的文本块只计一次；不是完全相同的局部重复，还可能影响累计词元次数，因此主排序先按回次频率，再按累计次数，最后按词形、读音等稳定排序。

主分母是实际纳入的唯一考试回次数，目前范围为 23 回。官方来源与项目转录的分来源计数可以另列作为质量分析，但不得把其中一类降为不参与入选的旁证。覆盖不齐意味着“未观察到”不等于原完整试卷没有该词。

频率门槛、学习分组阈值和稳定排序规则由 [data/selection-rules.json](../data/selection-rules.json) 记录。按用户要求，学习分为以下三类：

| 分组 | 合并 EJU 语料中的不同回次频率 |
| --- | ---: |
| `01 高频` | 8 回及以上 |
| `02 中频` | 5–7 回 |
| `03 低频` | 3–4 回 |

最低入选门槛为 3 回；“低频”表示这个入选范围内的较低频段，不表示把只出现 1–2 回的全部词一并纳入。它们都是此语料范围内的编辑设置，不是 JASSO 或 JLPT 的难度标准。最终数量以本次实际生成的 [corpus-summary.json](../data/corpus-summary.json) 和验收记录为准，不沿用旧版成卡总数。

## 3. 分词与用例有效性

独立库存使用 **SudachiPy 0.6.11 / SudachiDict-core 20251022，B 模式**。B 模式有助于保留部分复合词，但不保证覆盖全部专业术语、固定搭配或语法表达。

候选身份包含词元、读音和词性。同形异音词不能只因汉字相同合并；活用词应从词典原形身份恢复读音，不能把 `走った` 的表层读音作为 `走る` 的读音。多个候选对应同一教学笔记时，回次按并集计算，累计次数合计，并保留候选 ID。

用例过滤处理功能词、数词和题号、非日语页脚、未解决读音及具体上下文中的语法组成部分。例如 `について` 中的 `つく` 不应为独立动词提供证据，但这个词在其他句子中的实义用例仍可计入。OCR 错词使用来源、页码或定位、表层、候选身份和来源哈希限定，不做整词黑名单。详见 [LEXICAL_REVIEW.md](LEXICAL_REVIEW.md)。

库存同时保留原始与有效出现证据。`raw_*` 指结构清理后、词元用例过滤前的计数，不是完全未处理的 PDF 字符数。有效计数用于当前排名；排除原因和局部规则用于解释两者的差异。自动统计资格不等于已经完成词义审查或发音听审。

## 4. 教学内容与音频

符合入选阈值的有效候选全部应得到可学习卡片。不能用已有 JLPT 教学资料的覆盖率替代 EJU 词汇覆盖率。原创教学材料存于 [supplemental-vocabulary.json](../data/supplemental-vocabulary.json)，按候选身份关联词元与出处；已有素材是否采用、是否需要重写，也不能反向改写主词频。

项目编写的释义、日语例句、简繁译文和注音用于教学。例句为原创，不是复制的真题原句。来源字段记录的是词在过去问中的出现证据，不能让学习者误以为卡片例句来自试题。

135 条已核实音调依据开源 BSD 许可的 NINJAL UniDic 2.1.2 单语素及明确规则复合词查证填入；易发生连浊或音拍回退的复合词保持留空，不根据汉字或语音合成结果猜测。本项目原创词条的单词和例句音频由 [generate_supplemental_audio.py](../scripts/generate_supplemental_audio.py) 使用 **Microsoft Edge Neural TTS**（`ja-JP-NanamiNeural` / `ja-JP-KeitaNeural`）离线预生成并经 FFmpeg 响度统一至 `-16 LUFS`（打包为 5 个 ZIP 分片），在模板及清单中明确标记“合成”。生成清单保存输入、参数、声音名称和输出哈希。声音许可与署名见 [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)。

## 5. 来源与成卡覆盖审计

[data/sources.json](../data/sources.json) 保存来源、类别、回次、哈希和提取质量；独立候选库存及其 CSV 视图保存主频率、来源定位、有效性和审查原因；[frequency.csv](../data/frequency.csv) 与 [provenance.json.gz](../data/provenance.json.gz) 记录实际卡片的合并频率和出处。

候选数、笔记数和卡片数是不同量。审计时应比较每个有效入选候选的 ID 与成卡映射，不能只看总数相近。若为一词多义、异形或多个词性建立合并映射，也要保留依据。待审清单可以存在于处理中，但不得以教学材料缺失为由让最终符合入选阈值的有效词静默消失。

私有核查片段、原始题文和 PDF 不进入公开牌组。来源链接、派生词频、排除理由和原创教学内容用于复核；它们不表示全部原始文本已经人工逐字校订。

## 6. 复现与恢复构建

从官方 PDF 重算库存时，使用 `collect_official.py` 的固定来源清单、逐页提取缓存，以及 `corpus_inventory.py` 的分词和局部规则。项目转录须使用固定提交与 JSON 字段白名单。两类语料清理后合并，统一回次与去重规则，再计算主库存。

当前恢复工作可复用已保留的官方独立库存与来源证据，并重新统计项目转录；合并时要保留同一候选身份和回次并集。复用缓存不是今天重新 OCR 或重新核查全部官网文件。完整命令、依赖和实际恢复输入统一见 [BUILD.md](BUILD.md)。

原创例句变化后应重新生成音频、媒体清单和输出哈希。来源、OCR、分词或规则变化后应重算相应统计并比较差异，不能保留旧结果后只替换说明文字。

此前讨论过的“15 回官方主统计、8 回仅作补充”已按用户要求改为 **23 回共同参与主统计**。旧版先匹配 JLPT 词表、按等级分组的办法也不再适用。当前目标是覆盖合并 EJU 语料中全部符合入选阈值的有效候选，再按真实来源和教学质量逐项核对。

## 冻结输入的复现

通常构建直接使用发布的完整笔记，不需要重新 OCR。需要复算项目过去问并重做词汇映射时，先取得两个固定版本：

```bash
git clone https://github.com/yingluom/eju-mock-exam.git /tmp/eju-pastpapers
git -C /tmp/eju-pastpapers checkout d4cfe355da7decee73fba644a4e276114b0b3743
```

从固定版本 `5mdld/anki-jlpt-decks@bfcaf2f3829b6aef38bf4eff967f974bf32b2dc2` 取得 `deck-source/notes.csv` 和递归 Git tree JSON 后，运行：

```bash
python scripts/build_vocabulary.py \
  --inventory data/corpus-official.json.gz \
  --source-metadata data/sources.json \
  --exam-dir /tmp/eju-pastpapers/data/exams \
  --upstream-csv /absolute/path/to/upstream-notes.csv \
  --upstream-tree /absolute/path/to/upstream-tree.json
```

该入口从官方15回的冻结统计快照读取已审查计数，重新分词用户项目8回正文后合并；`data/input-snapshots.json` 核验转录文件集合、SHA-256及教学TSV的Git blob SHA，避免改过的本地文件被错误标为固定提交。加 `--inventory-only` 可先查看候选和教学缺项。两输入若含重复回次，会停止并要求先按题去重。

`data/reference-adjustments.json` 在合并后扣除6次定位、词形和源PDF哈希均已绑定的错误计数，保留同页真实正文及所有raw原始计数；metadata保留逐项调整审计。候选级编辑排除另见 `data/editorial-decisions.json`，它们不构成永久禁用词表。

原创音频已打包，可直接离线恢复。需要重新合成时安装 `requirements-audio.txt` 及FFmpeg，运行 `generate_supplemental_audio.py` 和 `bundle_generated_audio.py`；生成器记录实际读音输入，工具链变化可能改变音频字节。
