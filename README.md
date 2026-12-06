# quiz-html — 题库 → 单文件 HTML 刷题网页

把**任意来源**的题库（学习通导出 / Word 试卷 / Excel / PDF / 纯文本 / 截图，甚至直接把题目贴给 AI）
变成**一个单文件 HTML 答题页**：题目、答案、解析、判分逻辑全部内嵌，零依赖、无服务器，
拷到手机（微信发送即可）双击离线刷题。

工具链**来源无关**：只要题目能整理成「章节 → 题目数组」的中间 JSON，就能构建答题页——
学习通 docx 有现成脚本自动提取，其他来源手工或让 AI 整理即可。

由「数据结构题库」实战项目沉淀而来，构建模板经过 200+ 题真实题库逐行回归验证。

## 效果预览

手机浏览器实际使用效果（本地文件离线打开）：

<p align="center">
  <img src="docs/screenshot-home.jpg" width="270" alt="首页：总进度统计、章节卡片、错题本入口">
  <img src="docs/screenshot-quiz.jpg" width="270" alt="答题页：填空题作答、逐题即时判分">
</p>

## UI：默认即推荐，可定制

上方截图就是**内置的推荐设计**（浅色卡片风 · 蓝主题 · 16px 圆角，手机/桌面自适应，
含针对手机浏览器的视口纠偏与存储兜底）——经过真实手机长期使用打磨，默认直接用。

想换主题只需改构建脚本 CONFIG 里的 `UI` 几个值（主题色三层 + 底色 + 圆角），
例如酒红学院风：

```python
UI = dict(accent='#b3264f', accentbg='#fbe9ef', accent2='#d6567a',
          bg='#faf5f6', radius='10px')
```

更深的定制（字体、暗色模式等）直接改模板的 `:root` CSS 变量块——判分与存储逻辑
同样式完全解耦，改色不动逻辑。

## 产物网页能力

- **章节练习 + 错题本**：首页章节卡片带进度条；答错自动进错题本，可集中重练
- **三种题型**：单选、判断、填空（多空），逐题即时判分
- **填空归一化判分**：忽略大小写 / 空格 / 上下标（⁰¹²ᵢ）/ 全半角符号 / 量词后缀，
  每空可配置多个可接受写法
- **答题记录持久化**：localStorage 为主 + IndexedDB 镜像备份
  （手机浏览器清掉存储后启动自动恢复）+ 一键导出 / 导入 JSON 备份换机
- **响应式**：桌面 / 手机双布局可切换；针对「手机浏览器打开本地文件给宽视口」
  的常见 bug 有自动 zoom 纠偏
- **键盘操作**：`1-4` / `A-D` 选选项，`Enter` 下一题 / 提交
- 答对时解析折叠、答错时展开——刷题节奏不被打断

## 工作流

```
题库来源 → extract_docx.py 提取 → parsed.json
                                  ↓
                    手工/模型编写 answers_part*.py（答案+解析）
                                  ↓
              build_quiz_html.py 合并 + 硬校验 → 单文件答题.html
```

### 1. 整理题库 → 统一中间格式

唯一要求：把题目整理成 `parsed.json`（schema 见
[references/data-format.md](references/data-format.md)）——「章节 → 题目数组」的 JSON：

- **学习通导出的 docx**：正文本身就是结构化 JSON，一条命令自动提取，零依赖：
  ```powershell
  python scripts/extract_docx.py 数据结构学习通题库.docx .
  ```
  额外产出 `questions_flat.txt`（人类可读核对版）
- **Word 试卷 / Excel / PDF / 纯文本 / 截图 / 口述**：手工或让 AI 按同样的 schema
  整理成 `parsed.json` 即可，单选题长这样：
  ```json
  {"第一章": [{
    "qid": "ch1-q1", "number": 1, "type": "单选题",
    "stem": "栈的操作原则是（　）。",
    "options": [
      {"letter": "A", "text": "先进先出"},
      {"letter": "B", "text": "后进先出"}
    ]
  }]}
  ```

### 2. 编写答案

按章节分批写 `answers_part1.py`、`answers_part2.py`…（单文件全量写容易超长，分批好维护）：

```python
ANS = {
'第一章': {
  1:  ('B', '数据项是数据不可分割的最小单位；数据元素由若干数据项组成，故 A 错。'),  # 单选
  10: ([['树形结构', '树形']], '四类逻辑结构：集合、线性、树形、图状/网状。'),        # 填空(可接受写法列表)
  17: ([['n'], ['0']], '表头插入全部后移；表尾插入无需移动。'),                       # 多空
  19: (False, '算法必须有穷；程序可以不终止。'),                                     # 判断
},
}
```

### 3. 构建校验

复制 `scripts/build_quiz_html.py` 到项目目录，改顶部 `CONFIG`（标题 / 题库文件 /
答案模块 / 章节顺序），然后：

```powershell
python build_quiz_html.py
```

构建带**硬校验，宁可失败不出残缺网页**：缺答案、填空空数与答案组数不符、
判断题答案不是 `True/False`、单选答案不在选项中，都会逐题报错并退出。
全部通过即输出单文件 HTML。

## 用作 AI 助手 skill（任意助手通用）

`SKILL.md` 是标准 Agent Skills 格式（Markdown + frontmatter），**不绑定特定工具**：

- **Claude Code 等支持 skills 目录的助手**——克隆到 skills 目录，之后说
  「把题库做成刷题网页」即自动走完整工作流（整理 → 核对 → 答案 → 构建 → 交付）：
  ```powershell
  # Windows (PowerShell)
  git clone https://github.com/wojiaoszp/quiz-html.git "$env:USERPROFILE\.claude\skills\quiz-html"
  ```
  ```bash
  # macOS / Linux
  git clone https://github.com/wojiaoszp/quiz-html.git ~/.claude/skills/quiz-html
  ```
- **其他 AI 编程助手**（Cursor / Cline / Codex CLI 等）：把 [SKILL.md](SKILL.md) 的内容
  放进项目规则或系统提示，同样生效
- **不用 AI**：按本 README 上方的三步流程手动执行

数据格式规范见 [references/data-format.md](references/data-format.md)。

## 仓库结构

```
SKILL.md                      # skill 主体：六阶段工作流 + 经验坑清单
README.md                     # 本文件
scripts/
  extract_docx.py             # 学习通 docx 自动提取(可选加速器; 其他来源不经过它)
  build_quiz_html.py          # 构建模板（CONFIG 驱动，内含完整答题页 HTML/CSS/JS）
references/
  data-format.md              # 题库 JSON schema + 答案模块格式 + 纠错钩子用法
docs/
  screenshot-home.jpg         # 效果截图：首页
  screenshot-quiz.jpg         # 效果截图：答题页
```

## License

MIT
