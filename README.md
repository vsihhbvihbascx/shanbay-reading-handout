# 扇贝阅读 · A4 精读复习讲义生成器

把**扇贝阅读 App 的长截图**（原文 + 右侧生词卡）整理成可直接打印的 **A4 精读讲义**：
标题 → 正文（生词在文内标出）→ 长难句 → 右栏笔记横线。

给「想认真复习一篇精读，而不是划完就忘」的人用。全程本地运行，**不联网、不调用任何 API、不需要账号**。

![预览](docs/preview-page1.png)

> 上图由本仓库的 `demo.json`（自写演示短文）生成，1 页 A4。真实使用场景通常为 2 页 A4。

## 为什么只做扇贝阅读的精读整理

扇贝阅读的长截图版式有四个稳定特征，正好可以被脚本吃掉：

| 扇贝截图特征 | 工具如何处理 |
|---|---|
| 三栏版式：正文左栏 + 正文右栏 + 右侧生词卡 | 只取正文两栏，按段落号 ¶1…¶n 顺排 |
| 文内被划线/高亮的生词 | 用 `**word**` 标记 → 印成绿色下划线，**不单独列词汇表** |
| 右侧生词卡（11 个词 + 中文释义） | 只用来确认「哪些词要画线」，成品不印词义（留白给自测） |
| 出处行（日期 / 商业 / 雅思托福专四 / 717 词） | 原样印在标题上方，作为复习档案索引 |
| 717 词量级的正文 | 自动量高 + 分页 → 通常正好 2 页 A4（双面 1 张纸） |

刻意**不做**的东西：词汇表、复述表、反思区、间隔复习表、方格附录页、长难句翻译横线。
一张纸只放「原文 + 画词 + 长难句 + 笔记栏」，其余留白。

## 输出规格

| 项 | 值 |
|---|---|
| 纸张 | A4（210×297mm），每节高 296mm |
| 正文列 | 132mm，Georgia 10.4pt / 行距 1.48 / 两端对齐 |
| 右栏笔记区 | 44mm，横线 8mm 行距，自动铺到页底 |
| 长难句 | 每句右侧标 ¶ 段号，无横线无译文 |
| 打印设置 | 缩放 100%、边距「无」、关闭浏览器页眉页脚 |
| 产出 | `xxx.pdf` + `xxx-p1.png …`（150dpi 预览） |

## 快速开始

```powershell
# 依赖：Python 3.9+ 、PyMuPDF，以及本机已装的 Edge 或 Chrome（用于无头打印）
python -m pip install -r requirements.txt

python build_handout.py demo.json --out Demo-Handout-A4
```

输出：`Demo-Handout-A4.pdf`、`Demo-Handout-A4-p1.png`，并在控制台报告每页填充率。

## 输入 JSON

把一篇扇贝精读的转写结果写成 JSON（照 `demo.json` 抄）：

| 字段 | 说明 |
|---|---|
| `slug` | 输出文件名（不含扩展名） |
| `source` | 标题上方小字：出处 · 日期 · 分类 · 词数 |
| `title_en` | 英文标题，换行写 `\n` |
| `title_cn` | 中文标题 |
| `footer` | 页脚左侧文字 |
| `notes_label` | 右栏标题，默认 `笔记` |
| `paragraphs` | 正文数组，一段一条；生词用 `**word**` 包住 |
| `sentences` | 长难句 `[{"text": "...", "ref": "¶11"}]`，建议 3–4 句 |

**生词怎么定**：扇贝截图右侧生词卡里的词 + 正文里被划线的那几处，就是该标 `**word**` 的词。
**长难句怎么选**（按优先级）：嵌套定语/状语从句 → 连接词链（Because…, they can…）→ 冒号/分号 + 从句 → 作者亮观点的收尾句。

## 作为 DSH Skill 使用

本仓库同时是一个 [DSH](https://github.com/) skill：装好后在 DSH 里直接说「用 reading-handout 把这张截图做成讲义」，
Agent 会自己切片读图、写 JSON、跑脚本、验收预览。

```powershell
# 复制到工作区技能目录
New-Item -ItemType Directory -Force -Path .dsh\skills\reading-handout | Out-Null
Copy-Item skill\SKILL.md .dsh\skills\reading-handout\SKILL.md
```

或者 `pwsh ./install.ps1`。

Skill 的输入是**截图**（不是 JSON）：Agent 用 Pillow 按投影找栏边界 → 切条 → 放大 → 逐块读图转写 →
写 JSON → 跑 `build_handout.py` → 看预览图验收。

## 可调参数

`build_handout.py` 顶部常量：

| 常量 | 默认 | 作用 |
|---|---|---|
| `LINE_MM` | 8 | 右栏笔记横线行距（字大改 9–10） |
| `NOTE_W_MM` | 44 | 右栏宽度（改后把 `ART_W_MM` 同步为 `182 - 新值 - 6`） |
| `PAGE_H` | 296mm | 别改 297，会串出空白页 |
| 正文样式 | 10.4pt / 1.48 | CSS 里 `.art`、`.ap` |

## 已知限制

1. **只适配扇贝阅读的长截图版式**。其他外刊 App 的截图需要另调版面参数（分栏缝隙、段落判定阈值），本仓库暂不提供。
2. **不含 OCR**。转写由人（或 Agent 读图）完成，工具负责排版。离线 OCR 可行性已单独验证过，但尚未集成。
3. 排版依赖本机 Edge / Chrome 的无头打印；没有浏览器时请用 `--keep-html` 出 HTML 再手动打印为 PDF。
4. 只保证中文 + 英文混排的默认字体（Segoe UI / Microsoft YaHei / Georgia）；macOS、Linux 未测试。

## 两个踩过的坑（改代码前先看）

1. **Chromium 打印会丢掉 `repeating-linear-gradient`** —— 横线必须用 SVG data-URI 背景，
   且要写 `preserveAspectRatio="none"` + `vector-effect="non-scaling-stroke"`，否则线只画中间一小段。
2. **量高标记要用零高度绝对定位 div** —— 标记单独占一行会给每段多算约 9pt，最终多出一页。

## 版权与免责

- 本仓库**不包含任何出版物原文**：`demo.json` 是为演示自写的短文，预览图也由它生成。
- 工具只做排版。用它转换你**自己付费订阅、个人学习**的扇贝文章没有分发行为；
  但请勿把转换结果上传、分享或再发布，文章版权属于原出版方（Financial Times / 扇贝阅读等）。
- 本项目与扇贝（南京贝湾信息科技）无关，未使用其商标或接口。

## License

MIT，见 [LICENSE](LICENSE)。
