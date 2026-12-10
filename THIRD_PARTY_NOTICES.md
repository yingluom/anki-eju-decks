# 第三方来源、署名与许可

`anki-eju-decks` 是独立的 EJU 词汇学习项目。词频来自 JASSO 公开过去问和用户提供项目过去问的合并语料。JLPT 等级、词表和教学资料覆盖率不决定入选。模板、字体、词典音调、声音和试题来源分别保留以下说明。

## 1. egg rolls 模板与教学素材

- 原作者：**egg rolls**。
- 原项目：<https://github.com/5mdld/anki-jlpt-decks>。
- 固定提交：[`bfcaf2f3829b6aef38bf4eff967f974bf32b2dc2`](https://github.com/5mdld/anki-jlpt-decks/tree/bfcaf2f3829b6aef38bf4eff967f974bf32b2dc2)。
- 许可：**Creative Commons Attribution-NonCommercial 4.0 International（CC BY-NC 4.0）**。
- 许可全文：[LICENSE](LICENSE)；说明：<https://creativecommons.org/licenses/by-nc/4.0/deed.zh-hans>。

本项目复用和改编 Anki 正反面 HTML、CSS、JavaScript、字段结构与学习交互，增加 EJU 词频摘要、题型徽章和出处栏，调整项目链接、状态名称与日期修订号比较。原作者署名、原项目链接和改编说明应随衍生内容保留。CC BY-NC 4.0 不含 ShareAlike 条款，完整条件以许可原文为准。

EJU 词汇独立提取，不能把原项目的 JLPT 分组或原词序宣传为 EJU 统计。若实际使用某条上游教学素材，其释义、例句和音频仍保留来源标识；本项目原创内容不冒用上游作者署名。任何教学例句都不能因为词有 EJU 出处，就被描述为试题原句。

沿用上游相关贡献记录：iPumpkin 的模板维护，ShihHsing Chen 的部分繁体资料，YonezawaSama 的可选在线 TTS 及相关脚本，Z 的词源资料，星のカービィ的字体描述。完整致谢以固定提交的 [README](https://github.com/5mdld/anki-jlpt-decks/blob/bfcaf2f3829b6aef38bf4eff967f974bf32b2dc2/README.md#致谢) 为准。本项目改编细节见 [UPSTREAM_AUDIT.md](docs/UPSTREAM_AUDIT.md)。

## 2. Adobe Source Han Serif / 思源宋体

保留字体文件：

```text
_SourceHanSerifCN-Medium.otf
_SourceHanSerifJP-Medium.otf
_SourceHanSerifTW-Medium.otf
```

字体项目为 <https://github.com/adobe-fonts/source-han-serif>。原版权与保留名称说明：

```text
Copyright 2017-2022 Adobe (http://www.adobe.com/), with Reserved Font
Name 'Source'. Source is a trademark of Adobe in the United States
and/or other countries.
```

字体采用 **SIL Open Font License 1.1**，自身不重新许可为 CC BY-NC。完整原文见 [licenses/OFL-SourceHanSerif.txt](licenses/OFL-SourceHanSerif.txt)，来源为 [Adobe 官方许可证](https://github.com/adobe-fonts/source-han-serif/blob/release/LICENSE.txt)。

## 3. 离线神经语音与历史声库说明

### 3.1 Microsoft Edge Neural TTS（v26.12.10.1 起）

自 `v26.12.10.1` 起，190 条本项目原创词条的单词与例句音频采用 **Microsoft Edge Neural TTS**（日语神经语音 `ja-JP-NanamiNeural` 与 `ja-JP-KeitaNeural`，语速 `-4%`）离线预生成，并经 FFmpeg 响度统一至 `-16 LUFS`（单声道 24 kHz 48 kbps MP3），以确定性 ZIP 分片形式打包，构建与学习时无需联网调用在线语音服务。

生成脚本与媒体清单记录引擎、声音名称、输入文本及输出文件哈希。合成音频不冒充上游 NHK 真人录音或 JASSO 考试音频。

### 3.2 历史声库保留说明（HTS Voice “Mei”）

`v26.12.10` 曾使用 MMDAgent Project Team 发布的 HTS Voice “Mei”（Nagoya Institute of Technology, CC BY 3.0，许可全文保留于 [licenses/HTS-Mei.txt](licenses/HTS-Mei.txt)）合成音频；当前版本已切换为 Edge Neural TTS 预打包音频。

## 4. NINJAL UniDic 2.1.2（音调核验来源）

190 条本项目原创词条中，135 条已核实的东京式音调标记（`VocabPitch`）依据日本国立国语研究所（NINJAL）与 UniDic Consortium 发布的 **UniDic 2.1.2**（经由 `unidic-lite` / `fugashi` 解析）核对单语素及明确规则复合词后填入；未核实或易发生特殊音拍回退的复合词保持留空。

- 版权：**Copyright (c) 2011-2017, The UniDic Consortium**。
- 许可：**BSD 3-Clause License**（与 CC BY-NC 4.0 兼容）。
- 完整许可原文：[licenses/BSD-UniDic.txt](licenses/BSD-UniDic.txt)。

## 5. 本项目原创教学内容

原创词条提供假名、音调（经 UniDic 核验部分）、标准化词性、简繁释义、常用搭配注释、带目标词高亮的日语例句、注音、简繁译文及出处定位。例句均为教学原创，不复制真题原句。

## 6. EJU 过去问来源

合并语料由两部分组成：JASSO 官网公开的 **2011 年第 1 回至 2018 年第 1 回，15 回、45 份日本语 PDF**，以及用户项目中的 **8 回过去问转录**。两类共同参与主频率与排名。

JASSO 目录：<https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/>。这些是取得网页刊载许可的真题子集，不是每回完整试卷。

用户项目：[yingluom/eju-mock-exam](https://github.com/yingluom/eju-mock-exam/tree/d4cfe355da7decee73fba644a4e276114b0b3743)，固定提交 `d4cfe355da7decee73fba644a4e276114b0b3743`。中文解析、范文、界面文案等不作为试题语料。

来源 ID、哈希、回次、页码或 JSON 定位分别记录，见 [CORPUS_SOURCES.md](docs/CORPUS_SOURCES.md)。项目公开派生词汇、统计、出处及方法，不分发官方 PDF、完整题文、听力原文、考试音频或私有核查片段。引用不表示 JASSO 制作、认可或推荐本项目；源材料的权利不随项目许可转移。
