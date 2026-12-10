# 上游模板审计与改编记录

恢复更新日期：2026-12-10（`v26.12.10.1`）。本文记录模板来源与兼容边界，实际构建结果见 [VERIFICATION.md](VERIFICATION.md)。

## 1. 固定模板来源

- 原作者与项目：**egg rolls / anki-jlpt-decks**，<https://github.com/5mdld/anki-jlpt-decks>。
- 固定提交：[`bfcaf2f3829b6aef38bf4eff967f974bf32b2dc2`](https://github.com/5mdld/anki-jlpt-decks/tree/bfcaf2f3829b6aef38bf4eff967f974bf32b2dc2)。
- 许可：**CC BY-NC 4.0**。字体、声音和其他来源分别见 [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)。

本项目沿用该提交的 Anki HTML、CSS 和 JavaScript 学习样式与交互。EJU 选词来自 JASSO 公开过去问和用户项目过去问的合并语料，JLPT 等级与词表不参与候选、频率、排名或分组。模板来源不能被误写成词频来源。

| 上游模板 | 本项目模板 |
| --- | --- |
| `eggrolls-JLPT10k-v3.5-日-中-front.html` | `eju-日-中-front.html` |
| `eggrolls-JLPT10k-v3.5-日-中-back.html` | `eju-日-中-back.html` |
| `eggrolls-JLPT10k-v3.5-中-日-front.html` | `eju-中-日-front.html` |
| `eggrolls-JLPT10k-v3.5-中-日-back.html` | `eju-中-日-back.html` |
| `eggrolls-JLPT10k-v3.5-styles.css` | `eju-styles.css` |

## 2. 字段与身份兼容

原模板的 36 个笔记字段依次为词条字段、四组句子字段和控制字段：

```text
NoteID, VocabKanji, VocabPitch, VocabPoS, VocabFurigana,
VocabDefSC, VocabDefTC, VocabPlus, VocabAudio,
SentType1, SentKanji1, SentFurigana1, SentDefSC1, SentDefTC1, SentAudio1,
SentType2, SentKanji2, SentFurigana2, SentDefSC2, SentDefTC2, SentAudio2,
SentType3, SentKanji3, SentFurigana3, SentDefSC3, SentDefTC3, SentAudio3,
SentType4, SentKanji4, SentFurigana4, SentDefSC4, SentDefTC4, SentAudio4,
Sort, Alt1, Alt2
```

EJU 追加字段为 `UpstreamNoteID`、`EjuExamCount`、`EjuTokenCount`、`EjuCorpusSize`、`EjuRank`、`EjuSources`。其中回次数、累计次数和分母对应 **合并 EJU 语料**，来源栏同时反映官方公开材料和用户项目转录的实际证据。`UpstreamNoteID` 仅用于确实采用原教学内容时的追溯；本项目原创内容留空。

候选身份包含词元、读音与词性，教学笔记身份另行稳定生成。不能把 `candidate_id`、原上游笔记 ID 和 Anki 卡片 ID 混为一谈。多个候选合并成一条教学笔记须保留映射，且不能漏掉其他符合入选阈值的有效候选。具体生成与升级规则以构建脚本和验收记录为准。

原上游数据中的词序和 JLPT 分组不是 EJU 频率。即使读取现成学习素材，也只能在 EJU 候选确定后用于内容补齐；素材不存在时继续原创编写，不能据此漏收符合入选阈值的有效词。

## 3. 保留的学习机制

- 日→中由 `{{^Alt1}}` 控制；中→日由 `{{#Alt2}}` 控制，保留方向设置。
- 保留 `{{FrontSide}}`、Anki 原生 `furigana` / `kana` / `kanji` / `text` 过滤器和 `漢字[かな]` 注音。
- 保留原 DOM 类名、音频按钮、`audioStylePatch()`、`forcePlayback()`、`onShownHook` 与正反面显示逻辑。
- 保留四组句子、目标词高亮、类型提示、简繁字段、词性、词典跳转、可选复制及在线 TTS。
- 沿用思源宋体、暗色主题、宽度断点和移动端适配；EJU 来源与统计样式放在专用区域。

新词经 UniDic 2.1.2 明确核验后填写音调，未核实复合词留空，不用合成韵律补填。简繁译文应分别存储，并在模板正反面统一通过 `setLang()` 同步切换，不以运行时简繁转换替代。

## 4. EJU 改动与网络功能

正面显示 EJU 出现回次摘要与板块徽章（`読解` / `聴読解` / `聴解` / `記述`），背面增加可折叠来源和统计区域（限高滚动，保持长词条可浏览），并在正反面均运行 `setLang()` / `setType()` / `markWords()` / `removeSpaces()` 以确保 Desktop / iOS / AnkiWeb / Android 行为一致。来源类别必须如实显示，不能将项目转录署名为 JASSO 原始文件，也不能把原创教学例句说成真题原句。

更新检查、下载、反馈和设置帮助改为本项目仓库地址，状态名称使用 `ejuVersionCheck`、`ejuAudioKeydown`。日期版本比较支持修订号，按数值分段比较，例如 `v26.12.10.1`；这不是对旧模板 JavaScript 完全未改动的拷贝。

`EjuSources` 由受信构建器转义后放入专用 DOM，不插值进 JavaScript 字符串。其他模板字段也应验证实际渲染和转义，不能只检查 JSON 合法。

本地单词与例句音频通过 `[sound:文件名.mp3]` 播放。原可选在线 TTS 的默认设置是 `enable: 'never'`；用户启用后才按模板逻辑向第三方服务发送句子。原地址为：

```text
https://ms-ra-forwarder-for-ifreetime-five-steel.vercel.app/api/aiyue
https://anki.0w0.live/api/aiyue
```

在线 TTS 与本地预生成 Edge Neural MP3 是独立功能；播放本地合成 MP3 不需要开启上述服务。版本检查访问本项目 GitHub Releases API，缓存检查结果；失败不应阻止本地学习。

## 5. 字体、声音与测试边界

保留三个字体文件：`_SourceHanSerifCN-Medium.otf`、`_SourceHanSerifJP-Medium.otf`、`_SourceHanSerifTW-Medium.otf`。字体单独使用 SIL Open Font License 1.1，见 [OFL-SourceHanSerif.txt](../licenses/OFL-SourceHanSerif.txt)。

本项目原创词条音频自 `v26.12.10.1` 起使用 Microsoft Edge Neural TTS（`ja-JP-NanamiNeural` / `ja-JP-KeitaNeural`）离线预生成（`v26.12.10` 曾使用 MMDAgent Project Team 的 HTS Voice “Mei”，保留 [HTS-Mei.txt](../licenses/HTS-Mei.txt)）；音调核验依据 NINJAL UniDic 2.1.2（[BSD-UniDic.txt](../licenses/BSD-UniDic.txt)）。合成媒体与上游媒体分来源记录，不能当作官方考试录音。

保留模板功能不等于所有设备都已实测。网页预览不能替代 AnkiMobile、AnkiDroid 等实机验证。构建应使用实际 Anki 导入检查笔记、卡片、媒体和更新行为；句子槽位顺序、模板脚本、字段转义和音频引用也需验证。结果以 [VERIFICATION.md](VERIFICATION.md) 为准，不沿用旧版本的差异行数或文件哈希证明新版本正确。
