# 验证记录 · v26.12.10.1

以下是本次最终源文件在本地的实际执行结果。GitHub 发行工作流会独立重新构建；发行资产中的验证报告和 SHA256SUMS 对应其实际发布包，APKG 字节哈希可能与本地重建不同。

| 检查 | 日→中 | 双向 |
| --- | ---: | ---: |
| Anki 核心 | 26.09.5 | 26.09.5 |
| 笔记 | 2,574 | 2,574 |
| 卡片及实际原生渲染 | 2,574 | 5,148 |
| 媒体文件 | 7,043 | 7,043 |
| 缺失／未引用媒体 | 0 / 0 | 0 / 0 |
| 空卡 | 0 | 0 |
| 重复导入 | 数量不变 | 数量不变 |
| 数据库完整性 | ok | ok |

**61 项测试全部通过，0 跳过**（含新增的 `test_content_quality.py` 词条质检与模板/文档锚点校验）。

## 词频与来源

独立证据验证覆盖 23 个主统计回次（15 官方 + 8 项目过去问）、45 份官方 PDF、9,401 个候选、2,730 个自动达标候选、2,609 个入选候选到 2,574 条笔记的映射（原 `生まれつき`、`取れる` 两对重复词已合并）、121 个有定位的编辑排除及 0 待补教学项。高／中／低频分别为 948 / 639 / 987。6 次局部扣除有源文件哈希、引用定位、词形和前后计数审计，raw 原始计数保留。

## 更新行为

真实 Anki 升级 fixture 含 2 条旧笔记、4 张旧卡及实际复习日志：内容与模板按时间更新（`model.sort_field = "Sort"`，`release_timestamp = 2026-12-10T20:00:00+09:00`），卡片 ID、所属笔记、方向、原牌组、调度和复习日志保留，旧 JLPT 标签移除。

## 音频、音调与浏览器实测

- 190 条原创教学词共 379 个唯一 Edge Neural TTS MP3（`ja-JP-NanamiNeural` / `ja-JP-KeitaNeural`，统一响度 `-16 LUFS`，时长 `0.264s`–`5.088s`）。5 个 ZIP 分片在没有原始 MP3 且禁止网络的隔离目录中实际还原全部文件，大小、Git blob SHA 和 SHA-256 均匹配。其余 6,664 个音频／字体来自固定上游，全部校验 Git blob SHA。
- 190 条原创词条中 135 条已通过开源 BSD 许可的 NINJAL UniDic 2.1.2 核验音调；全部 190 条统一为 egg rolls 词性简写并补齐例句 `<b>` 目标词高亮。
- 实际原生 HTML 中的 10 个 JavaScript 脚本块及真实浏览器渲染实测通过：浅色／暗色／繁體中文／375px 移动端视口及音频点击、`<details>` 展开与长来源列表滚动均实现 **0 JS 控制台报错、0 网络错误**。预览截图见 `docs/images/preview-light.png` 与 `docs/images/preview-dark.png`。

## 机器可读报告

- [词频证据报告](validation-corpus.json)
- [日→中报告](validation-standard.json)
- [双向报告](validation-bidirectional.json)
- [原创音频离线恢复](validation-generated-audio.json)
- [JavaScript检查](validation-javascript.json)

本地标准包 SHA-256：`2a83a69724f49f9d7d93e352b724fddc57889a34b5c8de53d3e7305b36e251d2`。

本地双向包 SHA-256：`eb69799f9be85d44483984bafde7f9d065013c4960b679966e9a72a8cc2a62e2`。
