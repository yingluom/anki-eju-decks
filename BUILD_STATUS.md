# 构建状态 · v26.12.10

完整源码已按23回EJU过去问合并统计实现，分为高频948词、中频637词、低频991词，共2,576条学习笔记。JLPT等级和词表不参与选词或分组。

两种APKG已在本地构建并使用Anki核心实际验证：日→中2,576卡，双向5,152卡，7,047媒体文件无缺失。53项测试全部通过，待补教学项为0。详细结果见 [VERIFICATION](docs/VERIFICATION.md)。

GitHub Actions 已从冻结源码独立构建并验证，构建与发布两个 job 均成功，已发布 [v26.12.10](https://github.com/yingluom/anki-eju-decks/releases/tag/v26.12.10)。[本次运行记录](https://github.com/yingluom/anki-eju-decks/actions/runs/48431008686)对应提交 `e5b8704a08628bed95ed483ad188915173b01d2c`，发行 tag 固定指向该提交。发行资产中的验证报告及 `SHA256SUMS` 对应实际发布包。
