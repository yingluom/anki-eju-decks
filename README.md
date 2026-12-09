# anki-eju-decks

**依据 EJU 日本语过去问整理的词汇牌组 · 2,576 个词条 · 高频／中频／低频 · 假名、简繁释义、例句和本地音频**

词表由 **JASSO 官方公开过去问 + 用户上传到项目的过去问**共同统计产生，当前包含 23 个不同考试回次。先从真题发现词汇、统计回次并审查，再整理成学习卡片。JLPT 等级、词表和频率不参与选词、分组或排序。egg rolls 项目提供可复用的卡片模板与部分教学材料，并保留署名。

## 下载与使用

当前版本 **v26.12.10**：[发行页](https://github.com/yingluom/anki-eju-decks/releases/tag/v26.12.10) · [最新发行](https://github.com/yingluom/anki-eju-decks/releases/latest) · [构建记录](https://github.com/yingluom/anki-eju-decks/actions/workflows/release.yml)。

| 文件 | 词条 | 卡片 | 用法 |
| --- | ---: | ---: | --- |
| [日→中牌组](https://github.com/yingluom/anki-eju-decks/releases/download/v26.12.10/anki-eju-decks.apkg) | 2,576 | 2,576 | 看日语，回忆中文含义 |
| [双向牌组](https://github.com/yingluom/anki-eju-decks/releases/download/v26.12.10/anki-eju-decks-bidirectional.apkg) | 2,576 | 5,152 | 增加中文→日语练习 |
| [词频表 CSV](https://github.com/yingluom/anki-eju-decks/releases/download/v26.12.10/frequency.csv) | 2,576 | — | 查词、排序与核对出处 |

在 Anki 中导入所选 `.apkg`，再按需要通过自己的 AnkiWeb 账户同步。两种包共享笔记身份，通常选择一种即可。每张卡片的「EJU 出典・統計」可展开查看出现回次、累计次数、排名和来源链接。

## 高频、中频、低频

以**出现过该词的不同考试回次**为首要指标；同一回出现多次，回次只计 1，累计出现次数另列。

| 子牌组 | 本次入选规则 | 词条数 |
| --- | --- | ---: |
| 01 高频 | 至少 8 回出现 | 948 |
| 02 中频 | 5～7 回出现 | 637 |
| 03 低频 | 3～4 回出现 | 991 |

「低频」指本次入选词中的相对低频。仅在 1～2 回观察到的词保留在完整候选统计中，不进入这一版学习牌组。各组内按出现回次降序、累计次数降序排列；模型以 EJU 排名作为排序字段。

| 示例 | 读音 | 出现回次 | 分组 |
| --- | --- | ---: | --- |
| 調査 | ちょうさ | 20 / 23 | 高频 |
| 分析 | ぶんせき | 14 / 23 | 高频 |
| 研究 | けんきゅう | 18 / 23 | 高频 |
| 環境 | かんきょう | 20 / 23 | 高频 |
| 心理学 | しんりがく | 10 / 23 | 高频 |
| 経済学 | けいざいがく | 5 / 23 | 中频 |
| 生態系 | せいたいけい | 4 / 23 | 低频 |
| 異文化 | いぶんか | 3 / 23 | 低频 |

## 真题范围与统计方式

- **官方公开部分：15 回、45 个 PDF、511 页。** 2011 年第 1 回至 2018 年第 1 回，涵盖取得的题册、听读解和听解脚本。[JASSO 来源索引](https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/)
- **用户上传部分：8 回。** 2019-1、2020-2、2021-1、2021-2、2022-1、2022-2、2023-1、2023-2，来自[固定版本的项目过去问](https://github.com/yingluom/eju-mock-exam/tree/d4cfe355da7decee73fba644a4e276114b0b3743/data/exams)。这些来源参与主频率、入选与排名。
- 去除考场说明、版权占位、题号、中文解释、参考作文等非正文内容；按相同回次和相同文本块去重。分词后保留原始与接受的计数，针对确认的 OCR、语法残片和书目出现留下编辑记录。

这是实际取得文本中的**观测频率**。官方公开内容有省略，项目转录和 OCR 也可能存在错字，因此不能视为全体历年完整试卷的精确统计或未来考试预测。

候选发现独立于教学词表。本次 2,730 个自动达标候选中，121 个因具体的词义、断词或证据问题记录编辑排除；其余 2,609 个候选经必要的同词异写和词性合并，形成 2,576 条学习笔记。**待补教学内容为 0**。候选数与笔记数不同，完整映射可核对。

[统计方法](docs/METHOD.md) · [来源清单](docs/CORPUS_SOURCES.md) · [词义审校说明](docs/LEXICAL_REVIEW.md) · [完整候选 CSV](data/corpus-vocabulary.csv) · [编辑决定](data/editorial-decisions.json)

## 卡片内容

卡片保留 egg rolls 模板的双向机制、简繁释义、假名／振假名、例句、声音播放、设置和反馈入口，并增加 EJU 统计与可展开出处。

已有完整教学材料的词条复用相应释义、例句及音频；另外 **192 条词条由本项目补写中文释义、原创日语例句及译文**。原创词使用已打包的本地 Open JTalk / Mei 合成音频，8 处多音字输入已按卡片注音校正；未核实的音调留空。教学例句不是试题原句。

## 验证与更新

构建使用 Anki 官方核心导出两种 APKG，并重新导入检查字段、模板、每张卡片渲染、媒体、空卡、重复导入和真实复习记录保留。独立的词频验证器检查来源、回次、次数、排序、分组、候选映射和编辑证据。

[验证说明](docs/VERIFICATION.md) · [本地构建](docs/BUILD.md) · [本次发布说明](docs/RELEASE_NOTES.md)

模型、字段、模板和笔记 GUID 保持稳定。同一词条更新不依赖当前排名重新生成身份。**更新不会自动删除旧包中本版未收录的词，也不会把已有卡片自动移动到新的频率组**；新导入的卡片按本版分组。升级前可导出包含媒体的 `.colpkg` 收藏库备份，具体说明见 [构建与更新文档](docs/BUILD.md)。

## 开发与复现

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/fetch_media.py
python scripts/verify_corpus.py --root . --output dist/validation-corpus.json
python scripts/build_deck.py --output dist/anki-eju-decks.apkg
python scripts/build_deck.py --reverse --output dist/anki-eju-decks-bidirectional.apkg
```

大型 JSON／TSV 使用标准 gzip 保存，构建脚本直接读取；合成音频以校验过的 ZIP 分片保存。普通构建不需要重新 OCR 或调用在线 TTS。冻结官方统计与固定项目转录的重算命令见 [METHOD.md](docs/METHOD.md)。

## 许可与署名

项目免费、非商业分享。复用内容保留 egg rolls / `5mdld/anki-jlpt-decks` 的署名与 **CC BY-NC 4.0** 许可；字体和合成声库另有对应许可。详见 [第三方来源与改编说明](THIRD_PARTY_NOTICES.md) 和 [LICENSE](LICENSE)。原始真题全文、整页 OCR 和私有审校片段不随词汇牌组发布。
