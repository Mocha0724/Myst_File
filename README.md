# 怪谈档案馆

一个用于收集、整理、分析规则类怪谈的本地信息仓库。当前案例：**八爪小喵「大洛山怪谈宇宙合集」** 中的五个系列。

## 收录内容（171 篇原文 + 1 篇解析）

| 系列 | 篇数 | 说明 |
|---|---|---|
| 大洛山系列 | 26 + 解析1 | 规则怪谈入坑作，山神/山鬼/封神体系 |
| 槐坡村系列 | 49 | 槐神篇·三仙篇·洛山学会·终章执勤局 |
| 异常克星系列 | 53 | 异闻会论坛体，羽蛇/空悬神位/人造神明 |
| 永夜诗系列 | 18 | 晶灰市 / 永夜通道 / 露娜城；已整理实体 37 / 关系 51 / 时间线 18（外部 / 晶灰市 / 终局三线）/ 线索 10 / 规则 30 条速查 + 5 篇 38 条规则文档逐条拆解 / 整体分析《永夜叙事诗》 |
| 南苗市系列 | 25 | 南苗市宵禁 / 南苗广场保安室 / 蚩尤庙与太一道；**仅收录原文**（尚未整理知识数据、规则拆解与整体分析） |

素材来源：B 站专栏「八爪小喵」文集 `rl518702`（大洛山怪谈宇宙合集，uid 85766614），原文链接见各篇 frontmatter 的 `source` 字段。版权归原作者所有，本仓库仅作个人学习整理。

## 目录结构

```
data/
  catalog.json          文集完整目录（357 篇）
  catalog_full.json     目录原始数据（含 opus id 等）
  target_list.json      本次收录的 171 篇清单
  knowledge.json        结构化分析数据（实体 90 / 关系 89 / 时间线 166 / 线索 32 / 规则 133 + 阶段档案 / 人物能力 / 能力交互）
  rule_docs_config.json 规则文档清单（篇目 id / 文档名 / 所属阶段 / 角色）
  rule_analysis.json    逐条拆解（按「文章 id → 条号」：表层 / 隐藏），人工整理
  rule_docs.json        规则文档全量条文 + 拆解的合并结果（脚本生成）
  analysis.json         整体分析（4 条：异常克星三关 + 永夜诗全书；谜题 / 一句话答案 / 评分 / 规则演化 / 运行原理 / 已证实 / 推测 / 未解）
  audiobook_voices.json 有声读物多音色角色表（roles / speak_map / speaker_rules；永夜诗、南苗市各一套）
  audiobook_bgs.json    有声读物背景氛围图分配（按篇 id 指定，可换图）
  audiobook_bgs/        背景氛围图（1920×1080 暗调场景，10 张：永夜诗 6 张 + 南苗市 4 张——南苗夜街 / 保安室 / 蚩尤庙 / 红堰山林）
  articles/<系列>/<id>.md   逐篇原文（含 frontmatter）
index.html / style.css / app.js / data.js   可视化工作台（站点根目录，GitHub Pages 直接托管）
tools/build_data.py     把 data/ 打包成根目录的 data.js
tools/build_rule_docs.py  从原文抽规则文档的编号条文，与 rule_analysis.json 合并成 rule_docs.json
tools/render_audiobook.py 把原文渲染成逐句高亮的有声视频读物 MP4（edge-tts 多音色 / say 回退、Chrome、ffmpeg）
tools/audiobook/template.html  视频画面模板（1920×1080，深色档案风，逐句高亮）
tools/audiobook/shot.js        画面模板的逐状态截屏 worker（playwright-core）
tools/build_audiobook_index.py  扫描 renders/ 生成本地观看索引页 renders/index.html（含封面帧）
tools/audiobook_server.py      本地播放服务（127.0.0.1，支持 HTTP Range / 206，解决进度条无法拖动）
有声读物目录.command          双击启动本地服务并打开目录页
```

规则拆解的数据来源：条文原文**不是手打的**，由 `tools/build_rule_docs.py` 从 `articles/` 的规则类篇目（须知 / 手册 / 告示 / 规章 / 报告 / 血书 / 公告）按原文条号逐字抽取（含 (1)(2) 子项）；「表层 / 隐藏」是人工解读，写在 `data/rule_analysis.json`。目前共 51 篇、899 条（异常克星 20 篇 250 条 + 永夜诗 5 篇 38 条 + 大洛山笔记类 15 条已逐条拆完，共 303 条；槐坡村 11 篇 144 条待拆）。

`data/rule_docs_config.json` 每篇可选的抽取配置：
- `parts: [{key, label, begin, end}]`：一篇里含多份独立文档时按 `begin`/`end` 子串切段，拆解键写作 `"{key}:{条号}"`（如血书 + 朱砂批注、三份员工须知、导游 / 巡林规章变更）
- `repeat: "marker"`：同一段清单反复出现时按含 marker 的行切多段（如地铁循环「最近要注意的事情」九则，拆解键 `p1:1` … `p9:5`）
- `mono: true`：条号不递增时视为当前条文的续行（如《某人的笔记二》内嵌的编号子列表）
- `loose: true`：空行后的普通文字并入当前条

补拆解只需改 `rule_analysis.json`，然后依次跑 `build_rule_docs.py`、`build_data.py`。整体分析改 `data/analysis.json` 后跑 `build_data.py`。

## 启动工作台

```bash
python3 -m http.server 8765
# 浏览器打开 http://localhost:8765/index.html
```

数据更新后重新打包：`python3 tools/build_data.py`。

## 有声视频读物（离线渲染）

把原文做成「逐句高亮 + 旁白」的 MP4（画面同站点深色档案风）。语音默认用 **edge-tts**（微软在线语音，需联网，`pip install edge-tts`），支持按角色换音色；也可 `--engine say` 回退到 macOS 本机 `say`（单一音色）。其余依赖：Node + `tools/audiobook/node_modules/playwright-core`（`cd tools/audiobook && npm i`，用系统 Chrome 截屏）、`ffmpeg`（libx264 + aac）。

```bash
python3 tools/render_audiobook.py --series 永夜诗系列 --plan      # 只看每篇角色/句数分配，不渲染
python3 tools/render_audiobook.py --series 永夜诗系列             # 整系列（edge 多音色）
python3 tools/render_audiobook.py 15438677 --voice zh-CN-YunxiNeural --pitch -20   # 只改旁白音色 / 整体音高
python3 tools/render_audiobook.py 15438677 --engine say --rate 190  # 回退本机 say（Tingting）
python3 tools/render_audiobook.py --series 永夜诗系列 --size 1080x1920 --out renders_portrait  # 竖屏
```

流程：原文 md → 行/标题块 → 切句 → `plan_roles` 按行首括号提示/说话人标签分配角色 → 逐句按「角色音色」合成（wav 缓存于 `/tmp/audiobook_work/tts`，edge 的 mp3 原文缓存于 `tts_edge_src`）→ 去掉首尾静音、按 30fps 帧边界拼音轨（时间轴与句子严格对齐）→ 按句分页 → `shot.js` 逐状态截图 → `ffmpeg` concat（每图持续时长 = 该句帧数）+ 音轨。产物在 `renders/<系列>/<序号>_<短名>.mp4` 与 `manifest.json`（含 `engine`、`bg` 与用到的 `roles`；不入 git，`.gitignore` 已忽略）。常用参数：`--crf 23`、`--grain 0.015`（背景颗粒，0 关闭）、`--bed 0.012`（低通噪声底噪）、`--gain`（响度增益 dB，edge 缺省 +5 并带限幅）、`--fps 30`、`--jobs 4`、`--force` 重渲、`--max N` 只渲前 N 篇。

观看方式（本地）：`python3 tools/build_audiobook_index.py` 扫描 `renders/` 与 `renders_say/` 生成 `renders/index.html`（总览，按系列 + 新旧版本用标签切换）、`renders_say/index.html`，并为每个视频从正片抽一帧做封面（`renders/posters/`）。**推荐双击根目录的 `有声读物目录.command`**：它会用 `tools/audiobook_server.py` 起一个只监听 `127.0.0.1` 的本地服务（支持 HTTP Range / 206 分段返回）再打开 `http://127.0.0.1:8765/renders/index.html`，这样播放器进度条可以自由拖动 / 跳转（`file://` 直开时浏览器对本地大视频的分段请求支持不一，进度条常常拖不动，模板同时把 `<video>` 改成了 `preload="metadata"`）；关闭终端窗口即停止服务。也可手动 `python3 tools/audiobook_server.py`（`--port` 指定起始端口，被占用时自动顺延；`--no-open` 不自动开浏览器）。页面里点开即播，可按篇名 / 角色 / 背景 / 引擎过滤。视频与索引页都在 `.gitignore` 的 `renders/` 里，只存在于本机，不会随 Pages 发布；重渲后重新跑一次生成脚本即可刷新列表。

背景氛围：画面可叠一张场景图（`data/audiobook_bgs/` 里的暗调场景，轻微模糊 + 降饱和压低，上面再盖一层渐变暗罩与中央 scrim；正文区再垫一块磨砂玻璃底板——`.main::before` / `.center::before`，`backdrop-filter: blur(16px)` + `rgba(9,11,16,.78)` 渐变 + 细金边 + 柔影，配合文字阴影，把字从图里抬出来、两侧仍透出场景；弱化文字也整体提亮了一档，实测正文页底色 99 分位亮度 26~39，未选中文字对比度 4.77~5.56、选中文字 13~15；片头 / 片尾的暗罩比正文页略轻，让场景露出来）。哪一篇用哪张写在 `data/audiobook_bgs.json`（`series.<系列>.ids` 按篇 id，`default` 兜底）。命令行 `--bg none` 关掉背景，`--bg 议会厅.jpg` 强制指定某张，`--bg-opacity 0.8` 微调背景不透明度（模板缺省 0.96；注意模板里 `brightness(1.02)` 与暗罩透明度是写死的，想整体更亮/更暗改 `template.html` 的 `.bg` 与 `.bgshade` 两处即可）。换背景图：把新图（1920×1080 左右）放进 `data/audiobook_bgs/`，在 `audiobook_bgs.json` 里把对应篇 id 指过去，重渲即可。`--plan` 会顺带打印每篇用哪张背景。

多音色分角色配置在 `data/audiobook_voices.json`：
- `roles`：每个角色 = `voice`（edge 音色名）+ `rate`（语速偏移 %）+ `pitch`（音高偏移 Hz）+ 可选 `fx`（ffmpeg 滤镜，如电子音的 `tremolo`、人声回声 `aecho`）；`transient: true` 表示该角色只读紧随其后的一句。
- `speak_map`：朗读前替换（如 Σ→西格玛、Φ→斐、Ω→欧米伽、Α→阿尔法、&→，）。
- `series.<系列>`：`narrator` 旁白角色 + `speaker_rules`（按顺序匹配提示行文本的正则 → 角色；`cue_self: true` 表示提示行本身也用该角色读）。

永夜诗系列当前角色：旁白 Yunyang；`stage`（括号里的提示音/说话人标签）、`cold`（阴冷的声音，Yunjian 压慢压低）、`flat`（呆滞的声音，Yunxia 放慢）、`young`（云希）、`weak`（晓晓）、`holy`（安魂者）、`self`（我）、`robot`（经过加工的电子音，带无线电滤波 + 颤音）、`system`（【灰光】【系统消息】）、`sen_sigma/phi/omega/alpha`（四名议员各一音色）、`crowd`（混杂人声/听众反应，带回声，只作用一句；后跟诗句或公告时回到旁白）。

南苗市系列当前角色：旁白 Yunyang（公告 / 条例 / 报告）；`reporter`（记者的声音，Xiaoxiao）、`girl`（少女的声音，Xiaoyi）、`worker`（环卫工人的声音，Yunjian 压慢压低）、`stern`（严肃的声音——巽组 / 兑组执勤人员，Yunxi 压低）、`sly`（谄媚的声音，Yunxia）；照旧 `（敲门声）``（？？？）` 等提示行用 `stage` 读。规则未命中的提示行用 `stage` 读，未配置的系列全部用旁白。

## 在线访问（GitHub Pages）

站点通过 GitHub Pages 托管，访问地址：https://mocha0724.github.io/Myst_File/

仓库地址：https://github.com/Mocha0724/Myst_File

## 工作台功能

- **原文库**：按系列/章节浏览全文（五个系列：大洛山 / 槐坡村 / 异常克星 / 永夜诗 / 南苗市），B 站原文跳转，逐章批注；南苗市目前只进原文库，不参与其余分析视图
- **时间线**：按事件先后顺序梳理（大洛山按步数、槐坡村按日、异常克星按挑战、永夜诗按「外部线 / 晶灰市线 / 终局」三线并行）
- **阶段档案**：异常克星五个阶段逐一拆解「场地经过 / 每人行动 / 异常规则」
- **人物能力**：异常克星选手/组织的能力档案、三挑战战绩矩阵、能力 × 异常交互表
- **实体谱**：人物/地点/组织/异常物/概念卡片，可编辑
- **线索板**：未解 / 存疑 / 已解 三态看板，可切换状态
- **规则拆解**：规则文档 → 逐条条文原文（全量，可跳原文）→ 表层含义 → 隐藏含义；一篇多份文档时分段显示；未拆解的条文标「待拆解」
- **整体分析**：异常克星三关（海洋馆 / 雨林 / 七峰寺）与永夜诗全书《永夜叙事诗》的谜题、一句话答案、原文评分（永夜诗无评分环节，改以「六组文档层层揭底」呈现）、规则的变化过程（多版本对照 + 变化在哪）、运行原理步骤、以及明确分层的「原文已证实（附出处）/ 合理推测（附依据）/ 仍未解开」；阶段档案每关底部可一键跳转对应整体分析
- **笔记**：自由笔记 + 标签，本地保存
- **关系图谱**：实体关系力导向图，可拖拽
- **检索**：跨原文/实体/线索/规则/笔记全文搜索
- **主题**：顶栏「☀ 浅色 / ☾ 深色」一键切换，默认跟随系统，选择记在浏览器本地
- 用户编辑内容保存在浏览器 localStorage，可导出/导入 JSON 备份

## 分析思路

规则类怪谈的信息整理围绕五条主线展开（对应工作台五个视图）：

1. **时间线**——怪谈常以静态文档拼凑叙事，时序是被打乱的线索。先把事件归位，再找因果。槐坡村用「第 N 日」、大洛山用「第 N 步」作为时间锚点。
2. **实体谱**——把反复出现的名词（人/组织/地点/神/异常物）建成实体卡，区分阵营与类型。规则怪谈的实体常有「表里两态」（如山神庙金/水制服、影子本体/替身）。
3. **关系图谱**——实体之间的克制、操纵、敌对、转化关系，是解开世界观的骨架。
4. **线索板**——把「谜题」显式化，标注未解/存疑/已解，并关联到原文出处，避免读后遗忘。解析文章中的问号（如「集体食堂的异常是什么」）直接作为未解线索收录。
5. **规则拆解**——规则怪谈的核心读法：每一条规则都有「表层安全提示」与「隐藏真实机制」，二者矛盾处往往就是真相入口（如「不要回头」与终点「请回头示意」的冲突）。
6. **整体分析**——单条规则拼不出全貌：把一关/一章的谜题、规则版本的演变（谁改了哪条、改后受益者是谁）、场景里实际发生的流程串成一条解释链；结论严格分成「原文已证实」「合理推测」「未解」三层，推测必须写明依据，避免把解读当定论。

一线索、一规则都保留 `sources` 字段指向原文 id，可一键跳回核对，形成「结论—证据」闭环。
