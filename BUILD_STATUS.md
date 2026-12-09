# 构建状态 · v26.12.10

完整源码已按23回EJU过去问合并统计实现，分为高频948词、中频637词、低频991词，共2,576条学习笔记。JLPT等级和词表不参与选词或分组。

两种APKG已在本地构建并使用Anki核心实际验证：日→中2,576卡，双向5,152卡，7,047媒体文件无缺失。53项测试全部通过，待补教学项为0。详细结果见 [VERIFICATION](docs/VERIFICATION.md)。

GitHub发行工作流会从这一份冻结源码独立构建和验证，成功后创建v26.12.10发行版。实际线上执行状态以 [Actions](https://github.com/yingluom/anki-eju-decks/actions/workflows/release.yml) 为准；发行资产里的报告和校验和对应发布包。
