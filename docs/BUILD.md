# 构建、验证、发布与回滚

本项目交付的是可导入 Anki 的 `.apkg`。构建脚本使用固定版本的词表、模板和媒体清单，生成单向及双向两种包，并用 Anki 官方核心库实际重新导入验证。CI 的执行记录和 Release 附带的验证 JSON 是对应版本的结果依据；本文描述执行流程，不代替一次真实运行。

## 1. 本地准备

CI 使用 Ubuntu 24.04 和 Python 3.12。本地建议使用 Python 3.12 和独立虚拟环境。以下是 Linux / macOS 的命令：

```bash
git clone https://github.com/yingluom/anki-eju-decks.git
cd anki-eju-decks
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Windows 可用 `py -3.12 -m venv .venv` 创建环境，并在 PowerShell 中运行 `.venv\Scripts\Activate.ps1`。依赖版本以根目录的 `requirements.txt` 为准。

主要构建输入：

| 文件或目录 | 用途 |
| --- | --- |
| `VERSION` | 卡片和 Release 的日期版本，例如 `v26.12.10`，同日修订使用 `v26.12.10.1` |
| `data/schema.json` | 固定模型/牌组身份、字段顺序、模板映射及发布日期 |
| `deck-source/notes.json.gz` | 筛选后的完整笔记与固定身份 |
| `deck-source/templates/` | 完整改编自上游的两套正反面和 CSS |
| `data/media-manifest.json` | 上游仓库、固定提交、需要的媒体路径、大小及 Git blob SHA |
| `data/frequency.csv` | 随版本发布的词频表 |
| `docs/RELEASE_NOTES.md` | 对应版本的公开发布说明 |

## 2. 核验词频证据及获取媒体

发布源码中的大型 JSON 和 TSV 使用标准 gzip 压缩；所有加载器可直接读取 `.gz`。下载后的 TSV 可用系统解压工具展开后导入。构建时读取冻结结果，不需要重新下载和 OCR 所有原始真题。

```bash
python scripts/verify_corpus.py --root . --output dist/validation-corpus.json
python -m unittest discover -s tests -p 'test_*.py' -v
```

`data/frozen-inputs.json` 记录该版本实际源文件的 SHA-256。官方公开过去问及用户上传过去问均参与主词频；具体来源、词形归一化、去重及人工审校见 [统计方法](METHOD.md)。

## 3. 获取并核验媒体

```bash
python scripts/fetch_media.py
```

默认根据 `data/media-manifest.json` 获取固定提交的上游归档，缓存在 `.cache/`，将所需上游音频、字体和仓库内已生成的原创词音频放到 `build/media/`，并核验清单中的大小与 Git blob SHA。Git blob SHA 包含 Git 的对象头，不等同于对文件直接执行普通 SHA-1。

已有相同固定提交的 ZIP 时，可显式复用：

```bash
python scripts/fetch_media.py --archive /absolute/path/to/upstream.zip
```

需要更换输入位置时：

```bash
python scripts/fetch_media.py \
  --manifest data/media-manifest.json \
  --output-dir build/media
```

不要重命名音频或把日文文件名转成 ASCII。卡片的 `[sound:...]` 引用和 CSS 的三套字体文件名必须与包内资源一致。许可与来源见 [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)。

## 4. 构建两个可导入包

默认单向版每条笔记启用日→中卡，中→日仍由原模板的 Alt2 控制：

```bash
python scripts/build_deck.py \
  --output dist/anki-eju-decks.apkg \
  --validation-output dist/validation-standard.json \
  --render-dir build/rendered
```

双向版使用同一套笔记和模板，启用中→日卡：

```bash
python scripts/build_deck.py \
  --reverse \
  --output dist/anki-eju-decks-bidirectional.apkg \
  --validation-output dist/validation-bidirectional.json \
  --render-dir build/rendered-bidirectional
```

两条构建命令都包含完整的导入验证；验证失败返回非零状态，不会被 CI 当作成功发布。也可通过 `--notes` 和 `--media-dir` 指定笔记及媒体位置。脚本会生成各自的 `.apkg.sha256`，用于检查对应包文件。

双向版用于希望增加中文回忆日语练习的使用者。不要假设导入单向包会自动删除已经存在的反向卡；从双向模式回到单向模式时，应先备份，并在 Anki 中处理不再需要的反向卡。

## 5. 独立复验与结果内容

对已生成的单向包重新执行验证：

```bash
python scripts/verify_deck.py \
  --package dist/anki-eju-decks.apkg \
  --notes deck-source/notes.json.gz \
  --output dist/validation-standard.json \
  --render-dir build/rendered
```

对双向包复验时增加 `--reverse`，并使用双向包路径、独立的 JSON 和渲染目录。验证输入的词表应与包的版本一致。

验证 JSON 记录所用 Anki 版本、APKG 的 SHA-256、笔记和卡片数量，以及实际执行的字段、模板、媒体、卡片方向、重复导入和已有学习进度保留检查。具体检查项和结果以脚本输出为准。渲染目录便于检查原生 Anki 输出的正反面、振假名和声音引用。

### 为什么使用 Anki 官方库

原模板依赖 `{{^Alt1}}`、`{{#Alt2}}`、`{{FrontSide}}` 及 Anki 的 `furigana`、`kana`、`kanji` 过滤器。普通 Mustache 渲染器或基于占位符的必填字段推断不能完整复现这些行为。使用官方 Anki 核心创建 collection、生成卡片、导出再导入，可以直接验证 Anki 的实际结果。上游机制和保真检查见 [UPSTREAM_AUDIT.md](UPSTREAM_AUDIT.md)。

### 验证的边界

- 官方核心导入验证能检查牌组结构、媒体引用和更新行为，不能代替人工审校词义、OCR 文本或每个发音。
- Anki 渲染输出与浏览器预览不能证明所有移动端 WebView 行为一致。
- 本项目未宣称完成 AnkiMobile 或 AnkiDroid 的实体设备实测。应使用上游支持的官方新版客户端，并在实际设备中检查音频和排版。
- 在线 TTS 默认关闭；依赖第三方服务的可选 TTS 和字典跳转不属于离线媒体完整性的验证范围。

## 6. 频率表与发布校验文件

两个包和验证 JSON 成功生成后，可创建与 CI 相同的发布校验清单：

```bash
cp data/frequency.csv dist/frequency.csv
cd dist
sha256sum \
  anki-eju-decks.apkg \
  anki-eju-decks-bidirectional.apkg \
  frequency.csv \
  validation-standard.json \
  validation-bidirectional.json > SHA256SUMS
sha256sum --check SHA256SUMS
```

macOS 可将 `sha256sum` 替换为 `shasum -a 256`，校验时使用 `shasum -a 256 -c SHA256SUMS`。校验和验证文件的内容属于该次构建；不能把其他版本的 JSON 配在当前 APKG 旁边。

构建身份和输入可以稳定复现，但 SQLite 导出、归档或运行时记录可能含时间信息。因此不要将“相同输入能够重建”表述为每次 APKG 必然逐字节相同。发布后的 `SHA256SUMS` 校验的是该次发布资产的确切字节。

## 7. GitHub Actions 自动构建与发布

工作流为 [`.github/workflows/release.yml`](../.github/workflows/release.yml)。

1. `main` 上的版本、代码、词表、模板、许可或发布说明变更会触发构建；也支持 `workflow_dispatch`。
2. PR 运行相同的两种牌组构建和验证，并保存构建产物；**PR 不发布 Release**。
3. 只有本仓库的 `main` 运行才进入发布 job。构建 job 仅有 `contents: read`；发布 job 单独使用 `contents: write` 和 `actions: read`。
4. 版本 Release 已存在时，工作流保留其 tag 和资产，记录提示后跳过发布。新版本应同步修改 `VERSION`、`data/schema.json` 的 `release` / `release_date` 和发布说明，并重新生成带当前版本标签的词表。工作流会验证三者一致。
5. 如果只有同名 Git tag 而没有 Release，工作流也拒绝重用或移动它，避免把新资产挂到旧提交。
6. 新版本下载本次构建的产物并再次核验 SHA-256，然后执行 `gh release create --target "$GITHUB_SHA" --notes-file docs/RELEASE_NOTES.md`，自动在所构建的提交上创建 tag 和 Release。

**首次发布无需预建 tag，也不需要用户提供个人访问令牌。** 工作流使用 GitHub 为本次运行提供的 `GITHUB_TOKEN`；如果仓库或组织政策禁用了 Actions 的发布权限，应依据实际失败日志调整仓库政策。

每个 Release 包含：

```text
anki-eju-decks.apkg
anki-eju-decks-bidirectional.apkg
frequency.csv
validation-standard.json
validation-bidirectional.json
SHA256SUMS
```

工作流没有上传覆盖参数，也不会移动已存在的版本 tag。发生发布冲突时创建步骤失败；不能通过重跑工作流覆盖历史资产。Actions 的临时构建产物保留 14 天，正式历史版本由 Release 保存。

仅使用官方 Actions，且固定到已核对的完整提交 SHA：

| Action | 已核对版本 | 固定提交 |
| --- | --- | --- |
| `actions/checkout` | v7.0.1 | `3d3c42e5aac5ba805825da76410c181273ba90b1` |
| `actions/setup-python` | v7.1.0 | `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` |
| `actions/upload-artifact` | v7.0.2 | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` |
| `actions/download-artifact` | v8.0.2 | `9000827ccba6bdab643e8b6fd33ac0654aef8333` |

日期版本必须与卡片的版本解析器兼容，当前工作流接受有效日期形式 `vYY.MM.DD`。不要仅将版本改为语义化版本而忽略模板中的检查逻辑。

## 8. 稳定身份与日后更新

上游 UUID 单独保存在 `UpstreamNoteID`，本项目 NoteID 使用 `EJU-` 前缀。构建器使用独立的固定 model/deck 身份和确定性 GUID，避免导入时覆盖原 JLPT 牌组。字段和模板身份也应在后续版本中保持稳定。

维护时应遵守：

- 同一笔记改释义、统计或排序时继续使用原稳定身份，不根据当前词序或版本随机重建 GUID。
- 原 36 字段及追加 6 字段的顺序作为兼容性约定。需要改变模型结构时，先验证 Anki 的导入和迁移行为。
- 发布更新后，重新导入同一身份的笔记应被识别为更新；本项目测试记录其重复导入及学习进度行为。
- 用户在 Anki 中的本地修改可能影响更新选择。Anki 默认根据修改时间处理已存在的笔记，当前客户端也提供额外更新选项，见 [Anki 官方说明](https://docs.ankiweb.net/manual/importing/packaged-decks)。

### 旧版升级后的分组迁移（v26.12.10.1）

导入 `v26.12.10.1` 后，如果既有卡片仍在旧版的子牌组中，可按本版标签移动到新的高频、中频、低频分组。在 Anki 桌面版打开“浏览”，切换到卡片视图，依次执行下表中的查询；每次选中查询结果中的全部卡片，使用“更改牌组 / Change Deck”移动到对应子牌组。

| 浏览器查询 | 移动到的子牌组 |
| --- | --- |
| `tag:anki-eju-decks::v26.12.10.1 tag:EJU::高频` | `EJU 高频词::01 高频` |
| `tag:anki-eju-decks::v26.12.10.1 tag:EJU::中频` | `EJU 高频词::02 中频` |
| `tag:anki-eju-decks::v26.12.10.1 tag:EJU::低频` | `EJU 高频词::03 低频` |

这一步只改变既有卡片所属的牌组，保留学习进度和复习记录；无需删除、重建卡片，也不要使用“遗忘 / Forget”来迁移。双向版应在卡片视图中选中相应笔记的两张卡片，一并移动。

如果某张卡片保留了多个历史频率标签，应先查看本版的 `EjuExamCount` 字段，确认其当前分组：8 回及以上为高频，5–7 回为中频，3–4 回为低频。清理该笔记不再适用的频率标签后，再按上表移动，避免同一卡片在多次查询中被移到不同分组。

旧版收录、但本版未收录的词不会在这一步自动删除。可用以下查询检查本项目同一笔记类型中未带本版标签的笔记及其卡片：

```text
note:"EJU 高频词 · egg rolls 模板 v1" -tag:anki-eju-decks::v26.12.10.1
```

逐项检查这些结果；如果暂时不想继续复习，可选中相应卡片后执行“暂停 / Suspend”，保留笔记及已有学习记录。不要把查询结果直接当作应删除的词表；本地添加的笔记、未成功更新的笔记也可能出现在其中。

## 9. 可回滚的使用与维护方式

### 导入牌组之前

在 Anki 中选择“文件 → 导出”，格式选择 **Anki collection package (`.colpkg`)**，勾选 **包含媒体**。它备份所有牌组及学习进度。自动备份包含卡片和调度，但不包含音频、图片等媒体，见 [Anki 官方备份说明](https://docs.ankiweb.net/manual/backups)。

需要恢复导入前状态时，导入该 `.colpkg`，或通过“切换用户 → 打开备份”恢复对应的自动备份。恢复操作会将**整个收藏库**恢复到备份时点，备份之后其他牌组的修改和学习进度也会回退；恢复前应另存当前状态。包含媒体的手动备份适合完整恢复本牌组字体与音频。

**重新导入旧 `.apkg` 不等于完整回滚。** Anki 默认可能保留修改时间较新的本地笔记；旧包也不能恢复全部原有调度。完整回滚以导入前的收藏库备份为依据。官方导入/导出行为见 [Exporting](https://docs.ankiweb.net/manual/exporting)。

### 回到旧项目版本

每个已发布版本保留不可覆盖的 Release 和 tag。下载该版本的 APKG 与 `SHA256SUMS`，先核验文件；若要重建旧代码，可以在工作目录中切换到基于该 tag 的新分支：

```bash
git fetch --tags origin
git switch -c inspect-v26.12.09 v26.12.09
```

这会创建一个用于检查旧版本的分支，不移动 `main`。应先保存当前未提交修改。不要用强推、移动旧 tag 或覆盖 Release 来执行回滚；需要公开修正版时，发布新的版本并说明变更。
