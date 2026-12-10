# anki-eju-decks

<div align="center">

[![Release](https://img.shields.io/github/v/release/yingluom/anki-eju-decks?label=Release&style=for-the-badge&color=2e6ce6)](https://github.com/yingluom/anki-eju-decks/releases/latest)
[![Words](https://img.shields.io/badge/Words-2%2C574-0b7a5c?style=for-the-badge)](#高频中频低频)
[![Corpus](https://img.shields.io/badge/EJU%20Past%20Papers-23%20Sittings-f97316?style=for-the-badge)](#真题范围与统计方式)
[![License](https://img.shields.io/badge/License-CC%20BY--NC%204.0-555555?style=for-the-badge)](LICENSE)

</div>

**依据 EJU 日本语过去问整理的词汇 Anki 牌组 · 2,574 个词条 · 高频／中频／低频 · 题型标签、音调、振假名、简繁释义、例句与离线神经语音**

词表由 **JASSO 官方公开过去问（15 回）+ 用户项目过去问（8 回）**共 23 回真题语料独立统计产生，按真实考试出现回次筛选并排序。JLPT 等级、外部词表和原牌组频率不参与选词、分组或排序。卡片模板与部分教学素材复用自 [egg rolls / `5mdld/anki-jlpt-decks`](https://github.com/5mdld/anki-jlpt-decks)，并保留完整署名。

本牌组**免费**开源分享于 GitHub，遵循 [CC BY-NC 4.0](LICENSE) 协议，禁止用于任何商业售卖。

## 目录

- [卡面预览](#卡面预览)
- [下载与使用](#下载与使用)
- [高频、中频、低频](#高频中频低频)
- [EJU 题型与学习筛选标签](#eju-题型与学习筛选标签)
- [真题范围与统计方式](#真题范围与统计方式)
- [卡片内容与标记说明](#卡片内容与标记说明)
- [推荐设置](#推荐设置)
- [高级选项](#高级选项)
- [更新与回滚](#更新与回滚)
- [常见问题](#常见问题)
- [开发与复现](#开发与复现)
- [致谢与许可](#致谢与许可)

## 卡面预览

浅色与暗色主题均由 Anki 26.9.5 官方核心渲染后在移动端 375px 视口实测截图：

![浅色模式卡面预览](docs/images/preview-light.png)

![暗色模式卡面预览](docs/images/preview-dark.png)

## 下载与使用

当前版本 **v26.12.10.1**：[发行页](https://github.com/yingluom/anki-eju-decks/releases/tag/v26.12.10.1) · [最新发行](https://github.com/yingluom/anki-eju-decks/releases/latest) · [构建记录](https://github.com/yingluom/anki-eju-decks/actions/workflows/release.yml)。

| 文件 | 词条 | 卡片 | 用法 |
| --- | ---: | ---: | --- |
| [日→中牌组](https://github.com/yingluom/anki-eju-decks/releases/latest/download/anki-eju-decks.apkg) | 2,574 | 2,574 | 看日语，回忆中文含义 |
| [双向牌组](https://github.com/yingluom/anki-eju-decks/releases/latest/download/anki-eju-decks-bidirectional.apkg) | 2,574 | 5,148 | 增加中文→日语回忆练习 |
| [词频表 CSV](https://github.com/yingluom/anki-eju-decks/releases/latest/download/frequency.csv) | 2,574 | — | 查词、排序与核对出处 |

在 Anki 中导入所选 `.apkg`，再按需要通过 AnkiWeb 账户多端同步。两种包共享稳定笔记身份，通常选择一种即可（单向版也可随时按[高级选项](#高级选项)开启反向卡）。每张卡片底部的「EJU 出处与统计」可展开查看出现回次、累计次数、排名和原文出处链接。

## 高频、中频、低频

以**出现过该词的不同考试回次**为首要指标；同一回中多次出现时，回次仅计 1，累计出现次数另列。

| 子牌组 | 本次入选规则 | 词条数 |
| --- | --- | ---: |
| `01 高频` | 至少 8 回出现 | 948 |
| `02 中频` | 5～7 回出现 | 639 |
| `03 低频` | 3～4 回出现 | 987 |

「低频」指本次入选词中的相对低频；仅在 1～2 回观察到的词保留在 [完整候选 CSV](data/corpus-vocabulary.csv) 中，不进入本版学习牌组。各组内按出现回次降序、累计次数降序排列；模型以零填充的 `Sort`（`0001`–`2574`）作为 Anki 浏览器排序字段。

| 示例 | 读音 | 音调 | 出现回次 | 分组 |
| --- | --- | :---: | ---: | --- |
| 調査 | ちょうさ | ① | 20 / 23 | 高频 |
| 環境 | かんきょう | ⓪ | 20 / 23 | 高频 |
| 研究 | けんきゅう | ⓪ | 18 / 23 | 高频 |
| 心理学 | しんりがく | ③ | 10 / 23 | 高频 |
| ゼミ | ぜみ | ① | 7 / 23 | 中频 |
| 経済学 | けいざいがく | ④ | 5 / 23 | 中频 |
| 生態系 | せいたいけい | — | 4 / 23 | 低频 |
| 異文化 | いぶんか | — | 3 / 23 | 低频 |

## EJU 题型与学习筛选标签

牌组根据语料实际出现位置和词类属性附带结构化标签（仅用于 Anki 浏览器筛选与卡片展示，不改变选词或排名）：

| 标签 | 数量 | 说明与推荐用法 |
| --- | ---: | --- |
| `EJU::読解` | 2,117 | 在 EJU 読解板块中出现的词汇 |
| `EJU::聴読解` | 1,651 | 在 EJU 聴読解板块中出现的词汇 |
| `EJU::聴解` | 2,280 | 在 EJU 聴解板块中出现的词汇（听力冲刺重点） |
| `EJU::記述` | 137 | 在 EJU 記述题干中出现的词汇 |
| `EJU::基础词` | 182 | 基础日常词汇标记（独立于 JLPT 词表） |
| `カタカナ語` | 136 | 纯片假名外来词 |
| `オノマトペ` | 13 | 拟声拟态词 |
| `EJU::原创教材` / `音频::合成` | 190 | 本项目编写释义例句并打包离线 Edge Neural 语音的词条 |

在 Anki「浏览」中常用组合筛选：

- **只背高频非基础词（适合 N2/N1 水平冲刺 EJU）**：`tag:EJU::高频 -tag:EJU::基础词`
- **专攻听力 / 听读解高频词**：`tag:EJU::高频 (tag:EJU::聴解 OR tag:EJU::聴読解)`
- **暂缓极基础日常词**：搜索 `tag:EJU::基础词`，全选后右键「暂停 / Suspend」（保留笔记，随时可恢复）

## 真题范围与统计方式

- **官方公开部分：15 回、45 个 PDF、511 页。** 2011 年第 1 回至 2018 年第 1 回，涵盖 JASSO 公开的问题册、听读解与听解脚本。[JASSO 来源索引](https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/)
- **用户上传部分：8 回。** 2019-1、2020-2、2021-1、2021-2、2022-1、2022-2、2023-1、2023-2，来自[固定版本的项目过去问](https://github.com/yingluom/eju-mock-exam/tree/d4cfe355da7decee73fba644a4e276114b0b3743/data/exams)。两类来源共同参与主词频与排名。
- 去除考场说明、版权占位、题号、中文解释、参考作文等非正文内容；同回完全相同文本块去重。采用 SudachiPy `SplitMode.B` 分词，保留 `raw_*` 与有效计数并记录定位审计。

> [!NOTE]
> 这是实际取得文本中的**观测频率**。官方公开范围有版权省略，项目转录与 OCR 也可能存在错字，因此统计结果不代表历年完整试卷的精确普查或未来考试预测。

本次 2,730 个自动达标候选中，121 个因具体的词义、断词或来源质量问题记录编辑排除；其余 2,609 个候选经同词合并与消歧（包含合并原 `生まれつき`、`取れる` 两对重复词），最终形成 **2,574 条无重复学习笔记**，**待补教学内容为 0**。

[统计方法](docs/METHOD.md) · [来源清单](docs/CORPUS_SOURCES.md) · [词义审校说明](docs/LEXICAL_REVIEW.md) · [完整候选 CSV](data/corpus-vocabulary.csv) · [编辑决定](data/editorial-decisions.json)

## 卡片内容与标记说明

卡片沿用 egg rolls 模板的布局、高亮配色与学习交互，并结合 EJU 需求全面优化：

- **词条规范化**：2,384 条复用 egg rolls 教学素材（保留 NHK 真人单词音频与 VOICEPEAK 例句音频）；190 条本项目原创词条已统一词性简写（`名` / `ナ形` / `他動1` 等）、补全例句目标词橙色 `<b>` 高亮与 `[補]` 常用搭配说明，其中 **135 条**已通过开源 BSD 许可的 NINJAL **UniDic 2.1.2** 核实并补齐音调（其余 55 条复合词/词缀保持留空，不猜测）。共 **2,517 / 2,574** 词配有音调标记。
- **离线神经语音**：190 条原创词的单词与例句音频升级为 **Microsoft Edge Neural TTS**（`ja-JP-NanamiNeural` / `ja-JP-KeitaNeural`）离线打包 MP3，并经响度统一至 `-16 LUFS`，与上游真人/神经录音听感衔接一致。教学例句均为原创，不是试题原句。

| 标记 | 含义 |
| --- | --- |
| `高频` / `中频` / `低频` | 在 23 回 EJU 样本语料中的出现频次分层 |
| `読解` / `聴読解` / `聴解` / `記述` | 卡片顶部显示的 EJU 真实出题板块徽章 |
| `カタカナ語` / `オノマトペ` | 片假名外来词 / 拟声拟态词 |
| `②` | 东京式音调核标记（`⓪` 为平板型） |
| `[他動1]` | 词性简写（`1`=五段，`2`=一段，`3`=カ変/サ変） |
| `[補]` | 常用搭配、同音异字辨析或可能形说明 |
| `[例]` / `[関]` / `[対]` | 例句（橙色高亮当前词）/ 关联词（青绿）/ 反义词（蓝） |
| `🔍` | 一键跳转本地或网页词典查词 |
| `v26.12.10.1・反馈` | 卡片当前版本与 GitHub Issues 纠错入口（有新版本时显示 `🎉 更新`） |

## 推荐设置

- **记忆算法（强烈推荐）**：在 Anki 牌组选项中开启 **FSRS**，目标保留率（Desired Retention）建议设为 `0.85`–`0.90`，并每月点击一次「优化（Optimize）」以拟合个人记忆曲线。
- **新卡顺序**：子牌组内已按 EJU 出现回次与词频降序排好；可在牌组选项中将「新卡片收集顺序 / Insertion Order」保持默认（按到期/导入顺序），先学 `01 高频`。
- **音频自动播放**：牌组默认设置 `playback: 'force'`（背面仅强制播放单词音频，点击例句旁播放按钮可听整句）；若希望背面不自动朗读，可在模板脚本中改为 `'default'` 并配合 Anki 系统音频选项控制。

## 高级选项

所有卡片界面与功能选项均可直接在 Anki Desktop「浏览 → 卡片...（Cards）」的**正面模板**顶部 `CONFIG()` 中修改（双面使用需同步修改「1：日→中」和「2：中→日」正面模板）：

<details>
<summary>使用繁體中文</summary><br>

本牌组所有词条与界面文案均内置简体中文与繁體中文双版本（切换后卡面标签、EJU 统计、释义与例句译文会同步显示繁體中文）。

1. 在 Anki 中打开「浏览」，任选一张本牌组卡片，点击右侧「卡片...」。
2. 在「正面模板」中找到 `CONFIG()`：
   ```js
   lang: 'zh-Hans', // 显示语言: 'zh-Hans' 简体中文 | 'zh-Hant' 繁体中文
   ```
3. 将 `'zh-Hans'` 改为 `'zh-Hant'`，保存即可（「1：日→中」与「2：中→日」两个模板均需修改）。

</details>

<details>
<summary>开启／关闭「中-日」反向卡片</summary><br>

下载单向包后如需在 Anki 中手动开启「中→日」卡（或下载双向包后想关闭）：

- **开启**：打开卡片模板 → 切换到「2：中→日」→ 将正面和背面模板中的 `{{#Alt2}}` 改为 `{{^Alt2}}` → 保存并重启 Anki。
- **关闭**：将 `{{^Alt2}}` 改回 `{{#Alt2}}` → 保存 → 点击 Anki 菜单「工具 → 空卡片 → 删除」。

</details>

<details>
<summary>正面显示与例句模式设置</summary><br>

在 `CONFIG().settings` 中可调整：

- `display`: `'default'`（显示汉字与注音假名）、`'kana'`（正面仅显示假名）、`'kanji'`（正面仅显示汉字，背面显示振假名）。
- `frontExamples`: `'all'`（正面显示例句与关联词提示）、`'examples'`（仅显示例句）、`'none'`（正面隐藏例句，纯单词回忆）。
- `autoCopy`: 控制在 `ipad` / `iphone` / `ankiweb` 显示背面时是否自动复制当前单词到剪贴板。

</details>

### 修改跳转的链接

点击正面左上角 `🔍` 图标即可跳转词典查询当前单词。默认配置如下（可在 `CONFIG().settings.dict` 中按平台修改为 `dictOptions` 内的任意预设，如 `'mojidict'`、`'eudic'`、`'weblioCJJC'`、`'kotobank'`、`'jisho'` 等）：

```js
dict: {
  ios: 'moji',        // iOS 默认使用 MOJi 辞書
  android: 'moji',    // Android 默认使用 MOJi 辞書
  mac: 'dict',        // macOS 默认使用系统自带词典
  win: 'goldendict',  // Windows 默认使用 GoldenDict-ng
  other: 'weblio',    // 其他平台默认使用 Weblio 国語辞典
}
```

也可以按 `dictOptions` 中的格式 `{query}` 添加自定义 URL Scheme 或网页查词链接。

<details>
<summary>自定义字体与 iOS 振假名显示修复</summary><br>

- 牌组已内置思源宋体（`_SourceHanSerifCN-Medium.otf` / `_SourceHanSerifJP-Medium.otf` / `_SourceHanSerifTW-Medium.otf`）。如需替换字体，可在样式表（CSS）中修改 `@font-face` 与 `.VocabKanji :lang(ja)` 字体族。
- **iOS 若安装了教科书体**并出现振假名位置偏高或重叠：在样式表底部注释掉 `.ios rt, .safari rt { transform: translateY(0.6em); }`，并取消注释 `.ios .VocabKanji rt, .safari .VocabKanji rt { transform: none; }`。

</details>

<details>
<summary>可选在线 TTS 说明</summary><br>

牌组内全部 2,574 个词条和例句均已**自带本地离线 MP3 音频**，无需联网即可学习。模板保留 egg rolls 原生的 `tts` 配置（默认 `enable: 'never'` 保持关闭），仅当你自行开启 `'always'` 或 `'fallback'` 时才会向第三方接口请求朗读文本。

</details>

## 更新与回滚

- 模型、字段（42 个）、模板身份与笔记 GUID 自 v1 起保持固定；`v26.12.10.1` 提升了模型时间戳与 `Sort` 字段，旧版用户直接导入新 `.apkg` 即可按 Anki `IF_NEWER` 规则更新卡片内容、音调、模板与音频，**完整保留既有学习进度和复习日志**。
- **重要提示**：导入不会自动删除旧版中已合并/移除的重复笔记（原项目原创卡 `生まれつき` 与 `取れる`），也不会自动把已有卡片移动到新的频率子牌组。升级前后可在「浏览」中执行：
  - 检查未带本版标签的旧笔记：`note:"EJU 高频词 · egg rolls 模板 v1" -tag:anki-eju-decks::v26.12.10.1`（如出现旧重复卡可核对后暂停或删除）。
  - 按最新频率标签归位子牌组：分别搜索 `tag:anki-eju-decks::v26.12.10.1 tag:EJU::高频`（中频 / 低频），全选后「更改牌组」到对应子牌组。
- **回滚备份**：导入新版前建议选择「文件 → 导出 → Anki collection package (`.colpkg`)」并勾选**包含媒体**。详细步骤见 [BUILD.md](docs/BUILD.md)。

## 常见问题

<details>
<summary>Q：为什么部分低频词或复合词没有显示音调？</summary><br>

本项目坚持宁缺毋滥原则：2,384 条上游词复用已核实音调；190 条原创词中，135 条来自 BSD 许可的 NINJAL UniDic 2.1.2 明确单语素或规则构词核验，其余 55 条易发生连浊/音拍回退的复合词与词缀刻意留空，不根据 TTS 韵律猜测标注。

</details>

<details>
<summary>Q：为什么 `EJU 高频词` 前排会出现「言う」「人」「時」等简单词？</summary><br>

本牌组严格依据 23 回 EJU 过去问**客观观测频率**收录与排序，不做主观剔除，以保证统计完整性。如果你已具备 N2/N1 基础，可直接通过 `-tag:EJU::基础词` 过滤或暂停基础日常词，直奔核心学术高频词。

</details>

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

大型 JSON/TSV 采用标准 gzip 保存，构建脚本直接读取；379 个 Edge Neural 音频以校验过的 5 个 ZIP 分片保存，普通构建与 CI 无需联网调用 TTS 或重新 OCR。

## 致谢与许可

- 感谢 **egg rolls / [`5mdld/anki-jlpt-decks`](https://github.com/5mdld/anki-jlpt-decks)** 提供精良的卡片模板、排版交互与 2,384 条核心词条教学素材（**CC BY-NC 4.0**）。
- 感谢 **JASSO** 公开过去问样本与 [`yingluom/eju-mock-exam`](https://github.com/yingluom/eju-mock-exam) 提供的过去问转录语料。
- 感谢 **NINJAL / The UniDic Consortium** 提供的开源词典 **UniDic 2.1.2**（BSD 3-Clause，用于原创词音调核验，见 [BSD-UniDic.txt](licenses/BSD-UniDic.txt)）。
- 思源宋体（Source Han Serif）采用 **SIL Open Font License 1.1**，离线神经语音由 Microsoft Edge Neural TTS 预生成。完整第三方署名与许可边界见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 和 [LICENSE](LICENSE)。
