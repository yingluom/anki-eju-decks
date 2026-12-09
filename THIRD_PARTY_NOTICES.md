# 第三方来源、署名与许可

`anki-eju-decks` 是独立的 EJU 词汇学习项目。词频来自 JASSO 公开过去问和用户提供项目过去问的合并语料。JLPT 等级、词表和教学资料覆盖率不决定入选。模板、字体、声音和试题来源分别保留以下说明。

## 1. egg rolls 模板

- 原作者：**egg rolls**。
- 原项目：<https://github.com/5mdld/anki-jlpt-decks>。
- 固定提交：[`bfcaf2f3829b6aef38bf4eff967f974bf32b2dc2`](https://github.com/5mdld/anki-jlpt-decks/tree/bfcaf2f3829b6aef38bf4eff967f974bf32b2dc2)。
- 许可：**Creative Commons Attribution-NonCommercial 4.0 International（CC BY-NC 4.0）**。
- 许可全文：[LICENSE](LICENSE)；说明：<https://creativecommons.org/licenses/by-nc/4.0/deed.zh-hans>。

本项目复用和改编 Anki 正反面 HTML、CSS、JavaScript、字段结构与学习交互，增加 EJU 词频摘要和出处栏，调整项目链接、状态名称与日期修订号比较。原作者署名、原项目链接和改编说明应随衍生内容保留。CC BY-NC 4.0 不含 ShareAlike 条款，完整条件以许可原文为准。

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

## 3. HTS Voice “Mei” 与本地合成音频

原创词条的单词和例句音频由 Open JTalk / `pyopenjtalk` 在本地合成，使用 **Mei normal** 声音。合成音频不冒充上游真人录音或 JASSO 考试音频。

- 声音名称：**HTS Voice “Mei”**。
- 发布者：**MMDAgent Project Team**，<http://www.mmdagent.jp/>。
- 原版权：**Copyright (c) 2009–2013 Nagoya Institute of Technology, Department of Computer Science**。
- 声音文件许可：**Creative Commons Attribution 3.0（CC BY 3.0）**，<https://creativecommons.org/licenses/by/3.0/>。
- 完整原文：[licenses/HTS-Mei.txt](licenses/HTS-Mei.txt)。
- 固定来源：[pyopenjtalk 许可文件](https://github.com/r9y9/pyopenjtalk/blob/0f0fc44e782a8134cd9a51d80b57b48a7c95bb80/pyopenjtalk/htsvoice/LICENSE_mei_normal.htsvoice)。

生成脚本和媒体清单记录引擎、声音与词典哈希、参数、输入文本及输出文件哈希。声音作者的署名不表示其认可本项目。合成输出没有经过逐条真人听审时应如实标注；未核实的音调留空，不能把自动韵律当作发音审定结论。

## 4. 本项目原创教学内容

原创词条提供假名、简繁释义、日语例句、注音和简繁译文，关联合并语料候选与实际出处。它们不因原 JLPT 牌组未收录而被略过，内容缺口需要继续补齐。例句为教学编写，不复制真题原句。

这些内容与上游素材分别标识；模板仍保留 egg rolls 署名，合成音频另按 Mei 声音声明标注。项目内容使用条件见 [LICENSE](LICENSE)，第三方材料的独立许可及署名同时保留。

## 5. EJU 过去问来源

合并语料由两部分组成：JASSO 官网公开的 **2011 年第 1 回至 2018 年第 1 回，15 回、45 份日本语 PDF**，以及用户项目中的 **8 回过去问转录**。两类共同参与主频率与排名，不能因来源类别不同就将项目转录降为不参与入选的补充。

JASSO 目录：<https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/>。这些是取得网页刊载许可的真题子集，不是每回完整试卷。

用户项目：[yingluom/eju-mock-exam](https://github.com/yingluom/eju-mock-exam/tree/d4cfe355da7decee73fba644a4e276114b0b3743)，固定提交 `d4cfe355da7decee73fba644a4e276114b0b3743`。它们保留项目转录来源标识，未宣称已独立逐字对照全部官方原件。中文解析、范文、界面文案等不作为试题语料。

来源 ID、哈希、回次、页码或 JSON 定位分别记录，见 [CORPUS_SOURCES.md](docs/CORPUS_SOURCES.md)。项目公开派生词汇、统计、出处及方法，不分发官方 PDF、完整题文、听力原文、考试音频或私有核查片段。引用不表示 JASSO 制作、认可或推荐本项目；源材料的权利不随项目许可转移。
