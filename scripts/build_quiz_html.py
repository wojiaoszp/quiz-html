# -*- coding: utf-8 -*-
"""题库 + 答案 → 单文件 HTML 答题页（章节/错题本 + 逐题判分 + 响应式 + 记录导出导入）

模板来自数据结构题库项目的实战验证版。用法: 复制本脚本到项目目录, 只改下方 CONFIG,
然后 `python build_quiz_html.py`。校验失败(缺答案/空数不符/章节重复)会直接退出并指出
具体位置 —— 宁可构建失败, 不生成残缺网页。

数据格式约定见 skill 的 references/data-format.md:
  题库JSON:  {章节名: [{qid, number, type, stem, options:[{letter,text}], ...}, ...]}
  答案模块:  ANS = {章节名: {题号: (答案, 解析)}}
             单选 'B' / 判断 True|False / 填空 [每空的可接受答案列表, ...]
"""
import json, os, re, sys, zlib, importlib.util
sys.stdout.reconfigure(encoding='utf-8')

# ======================= CONFIG: 按本项目修改这里 =======================
BASE = r'.'                        # 工作目录(题库/答案/输出文件所在), 相对绝对均可
TITLE = 'XX题库'                    # 页面主标题(h1/<title>/备份文件名都会用到)
SUBTITLE = None                    # 首页副标题; None=自动 '共 N 题 · 逐题判分 · 错题自动记录';
                                   #   自定义支持 {total} 占位: '第 1–7 章 · 共 {total} 题 · 逐题判分'
SOURCES = ['parsed.json']          # 题库JSON列表, 多文件按序合并, 同章节后者覆盖;
                                   #   元素为 'xx.json' → 文件是 {章节: [题]};
                                   #   元素为 ('章名', 'xx.json') → 文件是纯题目列表(补章场景)
ANSWER_MODULES = ['answers_part1'] # 答案模块列表(每个含 ANS), 章节不可重复; 分批写答案防超长
CHAPTER_ORDER = ['第一章']         # 输出章节顺序, 必须与题库JSON里的章节名完全一致
TITLES = {'第一章': '绪论'}         # 章节副标题; 缺省直接用章节名
OUT = None                         # 输出HTML文件名; None = f'{TITLE}答题.html'
STORAGE_KEY = None                 # localStorage键; None=按标题自动派生(多题库页同浏览器不互相覆盖)
EXTRA_ACCEPT = {}                  # {('章', 题号): ['C']}: 除标准答案外同样判对的选项
STEM_OVERRIDE = {}                 # {('章', 题号): '修订题干'}: 消歧义, 只动文字不改选项答案
UI = dict(accent='#3056d3', accentbg='#eff4ff', accent2='#4c7dff',
          bg='#f4f5f7', radius='16px')
# UI 个性化: 默认值即推荐设计(README 截图同款)。换主题色同时改
# accent(主色) + accentbg(主色浅底, 取 accent 的浅色版) + accent2(进度条渐变次色,
# 一般比 accent 亮一档); 页面底色改 bg; 卡片圆角改 radius(带单位如 8px)。
# 更深的定制直接改下方 HTML 模板的 :root 变量块(语义色 ok/bad 建议不动)。
# ========================================================================

BASE = os.path.abspath(BASE)

def load_answers(name):
    p = os.path.join(BASE, name + '.py')
    if not os.path.exists(p):
        raise SystemExit(f'答案模块不存在: {p}')
    spec = importlib.util.spec_from_file_location(name, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.ANS

# ---- 载题库: 多文件合并, 后者覆盖同章节(补章/换章场景) ----
raw, covered = {}, []
for src in SOURCES:
    ch_name, fname = src if isinstance(src, tuple) else (None, src)
    d = json.load(open(os.path.join(BASE, fname), encoding='utf-8'))
    if ch_name is not None:
        d = {ch_name: d}          # 纯题目列表 → 挂到指定章节名下
    for k, v in d.items():
        if k in raw:
            covered.append(f'{k}<-{fname}')
        raw[k] = v
if covered:
    print('章节覆盖(以后文件为准):', ', '.join(covered))
extra_ch = [k for k in raw if k not in CHAPTER_ORDER]
if extra_ch:
    print('警告: 题库中这些章节不在 CHAPTER_ORDER, 已忽略:', ', '.join(extra_ch))

# ---- 载答案: 模块间章节不可重复 ----
ANS = {}
for m in ANSWER_MODULES:
    for k, v in load_answers(m).items():
        if k in ANS:
            raise SystemExit(f'章节重复: {k} 出现在多个答案模块')
        ANS[k] = v
for k in ANS:
    if k not in CHAPTER_ORDER:
        print(f'警告: 答案模块中的章节 {k} 不在 CHAPTER_ORDER, 已忽略')

# ---- 逐题组装 + 硬校验 ----
def clean(stem):
    s = stem
    s = re.sub(r'^\s*\d+\s*[.．、]\s*', '', s)   # 去掉题干开头的 "13."
    s = re.sub(r'[\t\r\n]+', '', s)              # 去掉抓取残留的制表符/换行
    s = re.sub(r' {2,}', ' ', s)
    return s.strip()

chapters, errors = [], []
for name in CHAPTER_ORDER:
    if name not in raw:
        errors.append(f'CHAPTER_ORDER 中的 {name} 在题库JSON里不存在'); continue
    ch_ans = ANS.get(name, {})
    qs = []
    for q in raw[name]:
        n, t = q['number'], q['type']
        stem = STEM_OVERRIDE.get((name, n), clean(q['stem']))
        a = ch_ans.get(n)
        if a is None:
            errors.append(f'{name} 第{n}题 缺少答案'); continue
        ans, exp = a
        item = {'id': q['qid'], 'no': n, 'stem': stem, 'exp': exp}
        if t == '单选题':
            item['t'] = 'single'
            item['opts'] = [{'l': o['letter'], 'x': o['text']} for o in q['options']]
            item['ans'] = ans
            letters = [o['l'] for o in item['opts']]
            if ans not in letters:
                errors.append(f'{name} 第{n}题 答案 {ans!r} 不在选项 {letters} 中'); continue
            acc = EXTRA_ACCEPT.get((name, n))
            if acc:
                if any(x not in letters for x in acc):
                    errors.append(f'{name} 第{n}题 EXTRA_ACCEPT 含不存在的选项'); continue
                item['acc'] = acc
        elif t == '判断题':
            if not isinstance(ans, bool):
                errors.append(f'{name} 第{n}题 判断题答案必须是 True/False (当前: {ans!r})'); continue
            item['t'] = 'judge'
            item['opts'] = [{'l': 'true', 'x': '对'}, {'l': 'false', 'x': '错'}]
            item['ans'] = ans
        else:
            item['t'] = 'blank'
            item['ans'] = ans
            blanks = len(re.findall(r'_{2,}', stem))
            if blanks != len(ans):
                errors.append(f'{name} 第{n}题 空数不符: 题干{blanks}个空, 答案{len(ans)}组')
        qs.append(item)
    chapters.append({'name': name, 'title': TITLES.get(name, name), 'questions': qs})

if errors:
    print('校验失败:')
    for e in errors[:15]:
        print(' -', e)
    if len(errors) > 15:
        print(f'  … 共 {len(errors)} 处, 仅显示前 15 处')
    raise SystemExit(1)

total = sum(len(c['questions']) for c in chapters)
# 防止题目文本含 '</' 破坏 <script> 块(在 JS 字符串里 <\/ 等价)
data_json = json.dumps({'chapters': chapters}, ensure_ascii=False,
                       separators=(',', ':')).replace('</', '<\\/')

TITLE_H = TITLE.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
if SUBTITLE is None:
    SUB_H = f'共 <b>{total}</b> 题 · 逐题判分 · 错题自动记录'
else:
    SUB_H = SUBTITLE.format(total=f'<b>{total}</b>')
if not STORAGE_KEY:
    STORAGE_KEY = f'quiz_{zlib.crc32(TITLE.encode("utf-8")):08x}'
DB_NAME = STORAGE_KEY + '_idb'
BACKUP_NAME = f'{TITLE}-答题记录备份.json'
OUT = OUT or f'{TITLE}答题.html'

HTML = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="__BG__">
<meta name="format-detection" content="telephone=no">
<title>__TITLE__</title>
<style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html{-webkit-text-size-adjust:100%;text-size-adjust:100%}
:root{
  --bg:__BG__;--card:#fff;--line:#e4e8ee;--ink:#20242c;--sub:#7a828f;
  --accent:__ACCENT__;--accentbg:__ACCENTBG__;
  --ok:#189a52;--okbg:#effdf4;--okline:#b5e3cc;
  --bad:#e5484d;--badbg:#fef1f1;--badline:#f2bfc2;
  --radius:__RADIUS__;
}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.8 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;-webkit-font-smoothing:antialiased}
button{font:inherit}
#app{max-width:640px;margin:0 auto;padding:20px 16px calc(150px + env(safe-area-inset-bottom))}

/* ===== 首页 ===== */
.hero{padding:8px 2px 0}
h1{font-size:25px;margin:0;letter-spacing:.5px}
.sub{color:var(--sub);font-size:14px;margin:8px 0 0}
.sub b{color:var(--accent)}
.heroStats{display:flex;gap:10px;margin:16px 0 4px}
.hs{flex:1;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 4px 10px;text-align:center}
.hs b{font-size:22px;display:block;line-height:1.3}
.hs span{font-size:12.5px;color:var(--sub)}
.hs.w b{color:var(--bad)}
.secTitle{font-size:13px;color:var(--sub);font-weight:600;margin:22px 6px 10px;letter-spacing:3px}
.card{display:block;width:100%;background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:16px;margin:12px 0;cursor:pointer;text-align:left;transition:border-color .15s,color .15s,transform .1s;color:var(--ink)}
.card:active{transform:scale(.985)}
.wrongCard{display:flex;align-items:center;gap:14px;border-color:var(--badline)}
.wrongCard .ico{width:46px;height:46px;border-radius:12px;background:var(--badbg);color:var(--bad);display:flex;align-items:center;justify-content:center;font-size:20px;font-weight:700;flex:none}
.wrongCard .tx b{display:block;font-size:17px}
.wrongCard .tx span{font-size:13.5px;color:var(--sub)}
.wrongCard .go{margin-left:auto;color:var(--accent);font-size:14px;font-weight:600;flex:none}
.wrongCard.empty{cursor:default}
.wrongCard.empty .ico{background:#f1f3f7;color:#aab2bf}
.wl{text-align:right;margin:4px 2px 0}
.mini{background:none;border:none;color:#9aa2af;font-size:13px;cursor:pointer;text-decoration:underline;text-underline-offset:3px;padding:2px 4px}
.mini:hover{color:var(--bad)}
.grid{display:grid;grid-template-columns:1fr;gap:12px}
.grid .card{margin:0}
.ch .top{display:flex;align-items:center;gap:12px}
.chNo{flex:none;width:36px;height:36px;border-radius:11px;background:var(--accentbg);color:var(--accent);font-weight:700;font-size:16px;display:flex;align-items:center;justify-content:center}
.ch .top b{font-size:17px;font-weight:700;flex:1;min-width:0}
.ch .top .n{margin-left:auto;font-size:13px;color:var(--sub);flex:none}
.ch .meta{display:flex;align-items:center;gap:10px;margin-top:11px}
.ch .meta .c{font-size:13px;color:var(--sub);flex:none}
.ch .meta .c b{color:var(--ink);font-weight:600;font-size:14px}
.ch .meta .c b.g{color:var(--ok)}
.ch .meta .c b.r{color:var(--bad)}
.bar{height:7px;background:#eceef2;border-radius:99px;overflow:hidden;flex:1}
.bar i{display:block;height:100%;background:var(--accent);border-radius:99px;transition:width .3s}
/* 手机：页脚改为两行居中（说明文字一行 + 按钮一行），避免一行放不下挤乱 */
.foot{display:flex;flex-direction:column;align-items:center;gap:10px;color:#a5adb8;font-size:13px;margin-top:28px}
.foot button{background:none;border:none;color:#a5adb8;text-decoration:underline;text-underline-offset:3px;cursor:pointer;font-size:13px;padding:4px 0}
.footBtns{display:flex;flex-wrap:wrap;justify-content:center;gap:8px 22px}

/* ===== 答题页 ===== */
.quizHead{display:flex;align-items:center;gap:12px;padding:4px 0 12px}
.back{width:42px;height:42px;border-radius:12px;border:1px solid var(--line);background:var(--card);cursor:pointer;font-size:19px;color:var(--sub);flex:none}
.back:hover{border-color:#c9d0dc;color:var(--ink)}
.qt{flex:1;min-width:0}
.qt b{font-size:17px;display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.qt span{font-size:13px;color:var(--sub)}
.badge{font-size:12px;color:#5a6270;background:#eef1f5;border-radius:8px;padding:3px 10px;flex:none}
.pbar{height:5px;background:#e8ebf0;border-radius:99px;overflow:hidden;margin:0 0 16px}
.pbar i{display:block;height:100%;background:linear-gradient(90deg,var(--accent),__ACCENT2__);border-radius:99px;transition:width .25s}
.qcard{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:20px 18px 18px}
.qhead{display:flex;gap:8px;align-items:center;margin-bottom:2px}
.qno{color:var(--sub);font-size:13.5px}
.stem{font-size:17.5px;line-height:2;word-break:break-word;margin:8px 0 16px}
.opts{margin-top:4px}
.opt{display:flex;gap:12px;align-items:flex-start;border:1.5px solid var(--line);border-radius:14px;padding:14px 16px;margin:10px 0;cursor:pointer;background:#fff;transition:border-color .12s,background .12s;min-height:52px}
.opt:active{background:#f6f8fb;border-color:#c5cdd9}
.opt .key{flex:none;width:26px;height:26px;border-radius:50%;border:1.5px solid #ccd3dd;font-size:13px;font-weight:600;display:flex;align-items:center;justify-content:center;color:var(--sub);margin-top:3px}
.opt .tx{flex:1;font-size:16px;word-break:break-word}
.opt.right{border-color:var(--okline);background:var(--okbg)}
.opt.right .key{background:var(--ok);border-color:var(--ok);color:#fff}
.opt.wrong{border-color:var(--badline);background:var(--badbg)}
.opt.wrong .key{background:var(--bad);border-color:var(--bad);color:#fff}
.opt.locked{cursor:default}
.opt.locked:active{background:inherit}
.opts2{display:flex;gap:12px;margin-top:4px}
.opts2 .opt{flex:1;justify-content:center;align-items:center;text-align:center;margin:0;padding:15px}
.opts2 .opt .key{display:none}
.opts2 .opt .tx{flex:none;font-size:17px;font-weight:600}
input.blank{border:none;border-bottom:2.5px solid #c4cbd7;background:#f8fafc;border-radius:8px 8px 0 0;padding:4px 12px;min-width:100px;width:170px;max-width:46%;font:inherit;font-size:16px;margin:0 3px;outline:none;color:var(--ink)}
input.blank:focus{border-color:var(--accent);background:var(--accentbg)}
input.blank.ok{border-color:var(--okline);background:var(--okbg)}
input.blank.bad{border-color:var(--badline);background:var(--badbg)}
input.blank:disabled{color:#5a6270}

/* 反馈 */
.verdict{display:flex;align-items:center;gap:9px;font-weight:700;font-size:16px;border-radius:12px;padding:12px 16px;margin-top:16px}
.verdict.ok{background:var(--okbg);color:var(--ok)}
.verdict.bad{background:var(--badbg);color:var(--bad)}
.corr{font-size:15px;margin:12px 0 0}
.corr b{color:var(--accent)}
.exp{margin-top:12px;background:#f8fafc;border:1px solid #e8ecf2;border-left:3px solid var(--accent);border-radius:0 12px 12px 0;padding:12px 15px;font-size:14.5px;color:#3d4450;line-height:1.9;word-break:break-word}
.exp .tag{font-weight:700;color:var(--accent);margin-right:6px}
details.exp{cursor:pointer}
details.exp summary{list-style:none;outline:none;color:var(--accent);font-weight:600;cursor:pointer;font-size:14.5px}
details.exp summary::-webkit-details-marker{display:none}
details.exp[open] summary{margin-bottom:6px}
details.exp[open]{cursor:default}

/* 底部操作条（移动端贴底、主按钮通栏） */
.barb{position:fixed;left:0;right:0;bottom:0;background:rgba(255,255,255,.98);backdrop-filter:blur(10px);border-top:1px solid var(--line);padding:12px 16px calc(12px + env(safe-area-inset-bottom));z-index:20}
.barb .in{max-width:640px;margin:0 auto;display:flex;gap:12px;align-items:center}
.btn{border:none;border-radius:14px;padding:14px 24px;font-size:16.5px;font-weight:600;cursor:pointer;transition:background .15s,border-color .15s,opacity .15s}
.btn.pri{background:#20242c;color:#fff}
.btn.pri:hover{background:var(--accent)}
.btn.ghost{background:var(--card);border:1px solid #d3d9e2;color:#5a6270;padding:13px 20px}
.btn.ghost:hover{border-color:#b6bfcc}
.btn:disabled{opacity:.4;cursor:default}
.barb .in .btn.pri{flex:1}
.hint{color:var(--sub);font-size:13.5px;margin-left:auto}

/* 结果页 */
.resCard{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:32px 24px 28px;margin-top:7vh;text-align:center}
.resScore b{font-size:48px}
.resScore span{font-size:19px;color:var(--sub)}
.resPct{color:var(--accent);font-weight:700;font-size:16px;margin:2px 0 10px}
.resCard .bar{margin:8px 16px}
.resMsg{color:var(--sub);font-size:15px;margin:16px 0 2px}
.resWrong{color:var(--bad);font-size:14px;margin:6px 0 0}
.resUn{color:var(--sub);font-size:14px;margin:6px 0 0}
.resChips{display:flex;flex-wrap:wrap;gap:6px;justify-content:center;margin-top:12px}
.resChips .c{font-size:13px;background:#f1f3f7;border-radius:8px;padding:3px 10px;color:#5a6270}
.resBtns{display:flex;gap:12px;justify-content:center;margin-top:20px;flex-wrap:wrap}
.resBtns .btn{padding:14px 32px}

/* 存储警示横幅 */
#storeBanner{display:none;background:#fff7e8;border:1px solid #f0dca6;border-radius:14px;color:#7c5a10;padding:11px 14px;font-size:13.5px;line-height:1.75;margin:14px 0 0;word-break:break-word}
#storeBanner.show{display:block}
#storeBanner .x{float:right;background:none;border:none;color:#b99b45;cursor:pointer;font-size:14px;padding:0 1px;margin-left:8px}

/* 导出/导入 弹层 */
.mask{position:fixed;inset:0;background:rgba(18,22,30,.5);z-index:50;display:none;align-items:center;justify-content:center;padding:20px}
.mask.show{display:flex}
.dlg{background:var(--card);border-radius:18px;padding:20px 18px 16px;max-width:520px;width:100%;max-height:86vh;overflow:auto;box-shadow:0 24px 60px rgba(20,26,40,.28)}
.dlg h3{margin:0 0 6px;font-size:18px}
.dlg p{color:var(--sub);font-size:13.5px;margin:4px 0 10px;line-height:1.7}
.dlg textarea{width:100%;height:120px;border:1px solid var(--line);border-radius:12px;background:#f8fafc;font:12.5px/1.5 ui-monospace,Consolas,monospace;padding:10px;color:#3d4450;resize:vertical;box-sizing:border-box}
.dlg textarea:focus{outline:none;border-color:var(--accent)}
.dlgBtns{display:flex;gap:10px;flex-wrap:wrap;margin-top:12px}
.dlgBtns .btn{flex:1;min-width:110px;padding:12px 8px;font-size:15px}

/* toast */
#toast{position:fixed;left:50%;bottom:112px;transform:translateX(-50%) translateY(8px);background:rgba(32,36,44,.93);color:#fff;padding:8px 20px;border-radius:99px;font-size:14px;opacity:0;transition:.25s;z-index:60;pointer-events:none;white-space:nowrap}
#toast.show{opacity:1;transform:translateX(-50%) translateY(0)}

/* 界面模式切换 */
.layRow{display:flex;align-items:center;gap:14px;margin-top:26px;flex-wrap:wrap;justify-content:center}
.layLbl{font-size:13px;color:#9aa2af}
.seg{display:inline-flex;background:#e9ecf1;border-radius:11px;padding:3px}
.seg button{border:none;background:transparent;border-radius:8px;padding:5px 14px;font-size:13px;color:#7a828f;cursor:pointer}
.seg button.on{background:#fff;color:var(--ink);font-weight:600;box-shadow:0 1px 3px rgba(20,26,40,.12)}
.layInfo{width:100%;text-align:center;font-size:12px;color:#aab2bf;margin-top:2px}
@media (prefers-reduced-motion: reduce){
  *{transition:none!important}
}
</style>
<!-- 电脑端布局（独立样式块，可由"界面模式"切换器启用/禁用） -->
<style id="dsDesktop" media="(min-width:760px)">
#app{max-width:800px;padding:40px 32px 140px}
h1{font-size:28px}
.sub{font-size:14px}
.heroStats{max-width:470px}
.grid{grid-template-columns:1fr 1fr;gap:14px}
.card{padding:18px 20px}
.card:hover{border-color:#c9d0dc}
.qcard{padding:26px 28px 22px}
.stem{font-size:17.5px}
.opt{padding:15px 18px}
.opt:hover{border-color:#c5cdd9}
.btn{padding:12px 28px;font-size:15.5px}
.btn.ghost{padding:12px 22px}
/* 电脑：页脚恢复左右分布 */
.foot{flex-direction:row;justify-content:space-between;align-items:center;gap:6px}
.footBtns{justify-content:flex-end}
.barb{left:50%;right:auto;transform:translateX(-50%);bottom:24px;border:1px solid var(--line);border-radius:18px;width:min(736px,calc(100vw - 56px));box-shadow:0 10px 30px rgba(20,26,40,.10);padding:12px 16px}
.barb .in{max-width:none}
.barb .in .btn.pri{flex:none}
.resCard{max-width:540px;margin:13vh auto 0}
#toast{bottom:120px}
/* 手动强制"电脑"模式下的窄屏兜底（仅强制模式会命中） */
@media (max-width:520px){
  #app{padding:24px 16px 140px}
  .barb{width:calc(100vw - 32px);bottom:16px}
  .resCard{margin-top:6vh}
}
</style>
<script>/* 防闪烁：首帧渲染前先应用已保存的界面模式；并预判"手机拿到桌面宽视口"的异常 */
try{var _l=localStorage.getItem('ds_layout');
if(_l==='desktop'||_l==='mobile')document.getElementById('dsDesktop').media=(_l==='desktop'?'all':'not all');
/* 有的手机浏览器打开本地文件时不理会 viewport meta，直接给 ~980px 桌面视口，
   页面被缩小成电脑版渲染。设备是手机(屏宽<600)却拿到 ≥760 的竖屏宽视口 → 先强制手机布局，
   主脚本末尾再尝试重设 meta，无效则用 zoom 把内容放大回手机比例 */
var _dev=Math.min(screen.width,screen.height||screen.width);
if(_dev<600&&window.innerWidth>=760&&window.innerWidth<(window.innerHeight||0)&&_l!=='desktop'){
  document.getElementById('dsDesktop').media='not all';
  window.__vpFix=true;
}
}catch(e){}</script>
</head>
<body>
<div id="app">
  <!-- 首页 -->
  <section id="vHome">
    <header class="hero">
      <h1>__H1__</h1>
      <p class="sub">__SUB__</p>
      <div class="heroStats">
        <div class="hs"><b id="stDone">0</b><span>已答</span></div>
        <div class="hs"><b id="stOk">0</b><span>答对</span></div>
        <div class="hs w"><b id="stWrong">0</b><span>错题待巩固</span></div>
      </div>
    </header>
    <div id="storeBanner"></div>
    <div id="wrongWrap"></div>
    <h2 class="secTitle">章节</h2>
    <div class="grid" id="chGrid"></div>
    <div class="layRow">
      <span class="layLbl">界面模式</span>
      <div class="seg" id="segLayout">
        <button data-l="auto">自适应</button><button data-l="mobile">手机</button><button data-l="desktop">电脑</button>
      </div>
      <span class="layInfo" id="layInfo"></span>
    </div>
    <footer class="foot">
      <span>答案与解析仅供复习参考</span>
      <span class="footBtns">
        <button id="btnExport">导出记录</button><button id="btnImport">导入记录</button><button id="btnWipe">清空全部记录</button>
      </span>
    </footer>
  </section>

  <!-- 答题页 -->
  <section id="vQuiz" hidden>
    <div class="quizHead">
      <button class="back" id="btnBack" title="返回首页">←</button>
      <div class="qt"><b id="qTitle"></b><span id="qPos"></span></div>
      <span class="badge" id="qType"></span>
    </div>
    <div class="pbar"><i id="qProg"></i></div>
    <div class="qcard" id="qCard"></div>
    <div class="barb"><div class="in" id="barIn"></div></div>
  </section>

  <!-- 结果页 -->
  <section id="vResult" hidden></section>
</div>
<div id="toast"></div>
<div class="mask" id="dlgMask"><div class="dlg" id="dlgBox" role="dialog" aria-modal="true"></div></div>
<script>
const DATA = __DATA__;
const TN = {single:'单选题', blank:'填空题', judge:'判断题'};
const KEY = '__KEY__';
let S, hadLocal = false;   // hadLocal：本次打开时 localStorage 里是否已有作答记录
try {
  const raw = localStorage.getItem(KEY);
  S = JSON.parse(raw) || {};
  hadLocal = !!(raw && S.ans && Object.keys(S.ans).length);
} catch(e) { S = {}; }
S.ans = S.ans || {}; S.wrong = S.wrong || [];

let view = 'home';
let session = null;   // {src, title, qs, idx, judgedSet:Set, draft:{}, finished}

const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
const escAttr = s => esc(s).replace(/"/g,'&quot;');
/* ===== 持久化：localStorage 为主，IndexedDB 为镜像备份 =====
   手机浏览器对本地文件(file://)页面的 localStorage 不可靠：关后台/清浏览数据即被清空，
   有的浏览器甚至每次打开都给一个全新的临时存储。因此每次保存都同步镜像到 IndexedDB，
   启动时若 localStorage 空而备份有数据则自动恢复；写入失败立即在页面上警示。 */
const IDB = {
  db: null,
  open(){ return new Promise(res => {
    if (!window.indexedDB) return res(false);
    try {
      const rq = indexedDB.open('__DB__', 1);
      rq.onupgradeneeded = () => { try{ rq.result.createObjectStore('kv'); }catch(e){} };
      rq.onsuccess = () => { IDB.db = rq.result; res(true); };
      rq.onerror = () => res(false);
      rq.onblocked = () => res(false);
    } catch(e){ res(false); }
  }); },
  get(k){ return new Promise(res => {
    if (!IDB.db) return res(null);
    try {
      const rq = IDB.db.transaction('kv').objectStore('kv').get(k);
      rq.onsuccess = () => res(rq.result || null);
      rq.onerror = () => res(null);
    } catch(e){ res(null); }
  }); },
  set(k, v){
    if (!IDB.db) return;
    try { IDB.db.transaction('kv','readwrite').objectStore('kv').put(v, k); } catch(e){}
  }
};
function storeWarn(html){
  const b = document.getElementById('storeBanner');
  if (!b) return;
  b.innerHTML = '<button class="x" title="关闭">✕</button>' + html;
  b.classList.add('show');
}
function save(){
  let ok = true;
  try{ localStorage.setItem(KEY, JSON.stringify(S)); }catch(e){ ok = false; }
  IDB.set('state', {ans:S.ans, wrong:S.wrong});   // 镜像备份
  if (!ok) storeWarn('当前浏览器<b>无法写入本地存储</b>（被禁用或空间已满），答题记录可能随关页面丢失。请点首页底部「导出记录」手动备份，或换 Chrome/Edge 打开本文件。');
}

const QMAP = {};
DATA.chapters.forEach(c => c.questions.forEach(q => { q.chName = c.name; QMAP[q.id] = q; }));
DATA.total = DATA.chapters.reduce((t,c) => t + c.questions.length, 0);
// 清洗可能被手动改坏的错题本数据（无效 id / 重复项）
S.wrong = [...new Set(S.wrong.filter(id => QMAP[id]))];

/* ===== 界面模式：自适应 / 手机 / 电脑 ===== */
const LKEY = 'ds_layout';
let layout = 'auto';
try {
  const v = localStorage.getItem(LKEY);
  if (v === 'auto' || v === 'mobile' || v === 'desktop') layout = v;
} catch(e) {}
function applyLayout(){
  const st = $('#dsDesktop');
  let m = layout === 'desktop' ? 'all' : layout === 'mobile' ? 'not all' : '(min-width:760px)';
  if (window.__vpFix && layout !== 'desktop') m = 'not all';   // 视口纠偏期间保持手机布局
  st.media = m;
  document.querySelectorAll('#segLayout button').forEach(b => b.classList.toggle('on', b.dataset.l === layout));
  updLayoutInfo();
}
function updLayoutInfo(){
  let w = window.innerWidth || 0;
  const z = parseFloat(document.documentElement.style.zoom) || 1;
  if (z > 1) w = Math.round(w / z);                            // zoom 补偿后按有效宽度显示
  const mode = (window.__vpFix || layout === 'mobile' || (layout === 'auto' && w < 760)) ? '手机' : '电脑';
  const el = $('#layInfo');
  if (el) el.textContent = `当前窗口宽度 ${w}px · ${mode}布局${layout === 'auto' ? (window.__vpFix ? '（浏览器给了宽视口，已自动按手机适配）' : '（自动按屏幕宽度选择）') : '（手动指定）'}`;
}
if (window.addEventListener) window.addEventListener('resize', updLayoutInfo);

/* toast */
function toast(msg){
  const t = $('#toast');
  t.textContent = msg; t.classList.add('show');
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.remove('show'), 1600);
}

/* 用户答案归一化：忽略大小写、空格、上下标、全半角符号等 */
function norm(x){
  const m = {'₀':'0','₁':'1','₂':'2','₃':'3','₄':'4','₅':'5','₆':'6','₇':'7','₈':'8','₉':'9',
    '⁰':'0','¹':'1','²':'2','³':'3','⁴':'4','⁵':'5','⁶':'6','⁷':'7','⁸':'8','⁹':'9','ⁱ':'i','ⁿ':'n',
    'ᵢ':'i','−':'-','－':'-','–':'-','—':'-','＋':'+','＝':'=','／':'/','＜':'<','＞':'>',
    '０':'0','１':'1','２':'2','３':'3','４':'4','５':'5','６':'6','７':'7','８':'8','９':'9',
    '⌊':'','⌋':'','⌈':'','⌉':'','Σ':'∑','×':'','·':'','⋅':''};
  let s = String(x==null?'':x).replace(/./gu, c => (c in m) ? m[c] : c);
  s = s.toLowerCase().replace(/\s+/g,'').replace(/[\^_]/g,'');
  s = s.replace(/[，。、；：,.;()（）]/g,'');
  s = s.replace(/(次|个|棵|条|趟|种|阶)$/,'');
  return s;
}
function blankOk(accept, v){ return accept.some(a => norm(a) === norm(v)); }

/* ===== 判分 ===== */
function judgeOne(q, val){
  if (q.t === 'single') return (val === q.ans || (q.acc||[]).includes(val)) ? 'ok' : 'bad';
  if (q.t === 'judge')  return val === String(q.ans) ? 'ok' : 'bad';
  if (!Array.isArray(val) || val.length !== q.ans.length) return 'bad';
  return val.every((v, i) => v && q.ans[i] && blankOk(q.ans[i], v)) ? 'ok' : 'bad';
}
function recordAnswer(q, val, res){
  S.ans[q.id] = {v: val, r: res};
  if (res === 'bad') { if (!S.wrong.includes(q.id)) S.wrong.push(q.id); }
  else S.wrong = S.wrong.filter(id => id !== q.id);
  save();
}

/* ===== 视图切换 ===== */
function show(name){
  view = name;
  $('#vHome').hidden = name !== 'home';
  $('#vQuiz').hidden = name !== 'quiz';
  $('#vResult').hidden = name !== 'result';
  window.scrollTo({top:0});
}

/* ===== 首页 ===== */
function renderHome(){
  let done = 0, ok = 0;
  DATA.chapters.forEach(c => c.questions.forEach(q => {
    const r = S.ans[q.id]; if (r) { done++; if (r.r === 'ok') ok++; }
  }));
  $('#stDone').textContent = done;
  $('#stOk').textContent = ok;
  $('#stWrong').textContent = S.wrong.length;
  const n = S.wrong.length;
  $('#wrongWrap').innerHTML = `
    <button class="card wrongCard ${n?'':'empty'}" id="cardWrong" ${n?'':'disabled'}>
      <div class="ico">✗</div>
      <div class="tx"><b>错题本</b><span>${n ? `${n} 道错题待巩固` : '暂无错题，继续保持'}</span></div>
      ${n ? '<span class="go">去练习 →</span>' : ''}
    </button>
    ${n ? '<div class="wl"><button class="mini" id="btnClearWrong">清空错题本</button></div>' : ''}`;
  $('#chGrid').innerHTML = DATA.chapters.map((c, i) => {
    let d = 0, k = 0;
    c.questions.forEach(q => { const r = S.ans[q.id]; if (r) { d++; if (r.r === 'ok') k++; } });
    const p = Math.round(d * 100 / c.questions.length);
    return `<button class="card ch" data-ch="${i}">
      <div class="top">
        <span class="chNo">${i + 1}</span>
        <b>${esc(c.name)} · ${esc(c.title)}</b>
        <span class="n">${c.questions.length} 题</span>
      </div>
      <div class="meta">
        <div class="bar"><i style="width:${p}%"></i></div>
        <span class="c">已答 <b>${d}</b></span>
        <span class="c">对 <b class="g">${k}</b></span>
        ${d - k ? `<span class="c">错 <b class="r">${d - k}</b></span>` : ''}
      </div>
    </button>`;
  }).join('');
}

/* ===== 答题页 ===== */
function enterChapter(i){
  if (session && !session.finished && session.src.kind === 'ch' && session.src.ch === i) {
    show('quiz'); renderQuiz(); return;
  }
  const c = DATA.chapters[i];
  session = {src:{kind:'ch', ch:i}, title:`${c.name} · ${c.title}`, qs:c.questions.slice(),
             idx:0, judgedSet:new Set(), draft:{}, finished:false};
  show('quiz'); renderQuiz();
}
function enterWrong(){
  const qs = S.wrong.map(id => QMAP[id]).filter(Boolean);
  if (!qs.length) { toast('错题本是空的'); return; }
  if (session && !session.finished && session.src.kind === 'wrong') {
    session.title = `错题本 · ${session.qs.length} 题集中练习`;   // 恢复会话时刷新标题
    show('quiz'); renderQuiz(); return;
  }
  session = {src:{kind:'wrong'}, title:`错题本 · ${qs.length} 题集中练习`, qs,
             idx:0, judgedSet:new Set(), draft:{}, finished:false};
  show('quiz'); renderQuiz();
}

function stemHtml(q, vals, judged){
  if (q.t !== 'blank') return esc(q.stem);
  const parts = q.stem.split(/_{2,}/);
  let h = '';
  parts.forEach((p, i) => {
    h += esc(p);
    if (i < parts.length - 1) {
      let cls = 'blank';
      const v = (vals && vals[i]) || '';
      if (judged && v) cls += (q.ans[i] && blankOk(q.ans[i], v)) ? ' ok' : ' bad';
      h += `<input class="${cls}" data-b="${i}" value="${escAttr(v)}" ${judged?'disabled':''} placeholder="空${i+1}" autocomplete="off">`;
    }
  });
  return h;
}
function optHtml(q, judged, rec){
  const ua = rec ? rec.v : undefined;
  const correct = q.t === 'judge' ? [String(q.ans)] : [q.ans].concat(q.acc || []);
  const two = q.t === 'judge';
  return `<div class="${two ? 'opts2' : 'opts'}">` + q.opts.map(o => {
    let cls = 'opt';
    if (judged) {
      if (correct.includes(o.l)) cls += ' right';
      else if (ua === o.l) cls += ' wrong';
      cls += ' locked';
    }
    return `<div class="${cls}" data-l="${o.l}" role="button" tabindex="0"><span class="key">${two?'':o.l}</span><span class="tx">${esc(o.x)}</span></div>`;
  }).join('') + `</div>`;
}
function fbHtml(q, rec){
  const res = rec ? rec.r : 'bad';
  const verdict = res === 'ok'
    ? `<div class="verdict ok">✓ 回答正确</div>`
    : `<div class="verdict bad">✗ 回答错误</div>`;
  let corr;
  if (q.t === 'single') {
    corr = `正确答案：<b>${q.ans}</b>`;
    if (q.acc) corr += `（${q.acc.join('、')} 同样正确）`;
  } else if (q.t === 'judge') {
    corr = `正确答案：<b>${q.ans ? '对' : '错'}</b>`;
  } else {
    corr = '正确答案：' + q.ans.map((a, i) => `空${i+1}＝<b>${esc(a[0])}</b>`).join('；');
  }
  const exp = res === 'ok'
    ? `<details class="exp"><summary>查看解析</summary><div>${esc(q.exp)}</div></details>`
    : `<div class="exp"><span class="tag">解析</span>${esc(q.exp)}</div>`;
  return `${verdict}<p class="corr">${corr}</p>${exp}`;
}

function renderQuiz(){
  const s = session, q = s.qs[s.idx];
  const judged = s.judgedSet.has(s.idx);
  const rec = S.ans[q.id];
  $('#qTitle').textContent = s.title;
  $('#qPos').textContent = `${s.idx + 1} / ${s.qs.length}`;
  $('#qType').textContent = TN[q.t];
  $('#qProg').style.width = ((s.idx + 1) / s.qs.length * 100) + '%';
  const vals = judged ? (rec ? rec.v : []) : (s.draft[s.idx] || []);
  $('#qCard').innerHTML =
    `<div class="qhead"><span class="qno">第 ${q.no} 题${q.chName ? ` · ${esc(q.chName)}` : ''}</span></div>
     <div class="stem">${stemHtml(q, vals, judged)}</div>
     ${q.t !== 'blank' ? optHtml(q, judged, rec) : ''}
     ${judged ? fbHtml(q, rec) : ''}`;
  // 底部操作条
  let right;
  if (!judged) {
    right = q.t === 'blank'
      ? `<button class="btn pri" id="btnJudge">提交本题</button>`
      : `<span class="hint">点击选项作答</span>`;
  } else {
    right = s.idx === s.qs.length - 1
      ? `<button class="btn pri" id="btnFinish">完成</button>`
      : `<button class="btn pri" id="btnNext">下一题 →</button>`;
  }
  $('#barIn').innerHTML =
    `<button class="btn ghost" id="btnPrev" ${s.idx > 0 ? '' : 'disabled'}>上一题</button>${right}`;
}

function judgeCurrent(val){
  const s = session, q = s.qs[s.idx];
  const res = judgeOne(q, val);
  recordAnswer(q, val, res);
  s.judgedSet.add(s.idx);
  renderQuiz();
  const v = document.querySelector('.verdict');
  if (v) setTimeout(() => v.scrollIntoView({behavior:'smooth', block:'nearest'}), 80);
}
function tryJudgeBlank(){
  const s = session; if (!s) return;
  const q = s.qs[s.idx];
  if (q.t !== 'blank' || s.judgedSet.has(s.idx)) return;
  const d = s.draft[s.idx] || [];
  if (q.ans.some((_, i) => !String(d[i] || '').trim())) { toast('请先填写所有空'); return; }
  judgeCurrent(d.slice());
}
function nextQ(){
  const s = session; if (!s) return;
  if (s.idx >= s.qs.length - 1) return;
  s.idx++; renderQuiz(); window.scrollTo({top:0, behavior:'smooth'});
}
function prevQ(){
  const s = session; if (!s) return;
  if (s.idx <= 0) return;
  s.idx--; renderQuiz(); window.scrollTo({top:0, behavior:'smooth'});
}

/* ===== 结果页 ===== */
function finish(){
  const s = session;
  if (s.finished) return;   // 幂等防护：重复调用直接返回
  s.finished = true;
  let ok = 0, bad = 0, un = 0; const badQs = [];
  s.qs.forEach(q => {
    const r = S.ans[q.id];
    if (r && r.r === 'ok') ok++;
    else if (r) { bad++; badQs.push(q); }   // 真正答错的才计入错题本文案
    else un++;                              // 未作答单独提示，不与答错混计
  });
  const pct = Math.round(ok * 100 / s.qs.length);
  const msg = pct === 100 ? '满分！全部掌握 🎉'
            : pct >= 80 ? '很不错，再接再厉'
            : pct >= 60 ? '基本掌握，查漏补缺'
            : '建议结合解析再练一遍';
  $('#vResult').innerHTML = `
    <div class="resCard">
      <div class="resScore"><b>${ok}</b><span> / ${s.qs.length}</span></div>
      <div class="resPct">正确率 ${pct}%</div>
      <div class="bar"><i style="width:${pct}%"></i></div>
      <p class="resMsg">${msg}</p>
      ${bad ? `<p class="resWrong">本次 ${bad} 道错题已加入错题本</p>
        <div class="resChips">${badQs.map(q => `<span class="c">${esc(q.chName)}·${q.no}</span>`).join('')}</div>` : ''}
      ${un ? `<p class="resUn">另有 ${un} 道题未作答，未计入错题本</p>` : ''}
      <div class="resBtns">
        <button class="btn ghost" id="btnAgain">再练一遍</button>
        <button class="btn pri" id="btnHome2">返回首页</button>
      </div>
    </div>`;
  show('result');
}

/* ===== 记录备份：导出 / 导入 ===== */
function exportText(){
  return JSON.stringify({app:'__APP__', v:1, ans:S.ans, wrong:S.wrong});
}
function openDlg(html){
  $('#dlgBox').innerHTML = html;
  $('#dlgMask').classList.add('show');
}
function closeDlg(){
  $('#dlgMask').classList.remove('show');
}
function copyTaText(ta){
  const done = () => toast('已复制，粘贴到备忘录即可保存');
  ta.focus();
  if (ta.select) ta.select();
  if (ta.setSelectionRange) ta.setSelectionRange(0, ta.value.length);
  const fallback = () => {
    let ok = false;
    try { ok = document.execCommand('copy'); } catch(e){}
    toast(ok ? '已复制，粘贴到备忘录即可保存' : '自动复制失败，请长按文本框手动全选复制');
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(ta.value).then(done, fallback);
  } else fallback();
}
function doExport(){
  openDlg(`
    <h3>导出答题记录</h3>
    <p>把下面内容复制到手机备忘录（或下载备份文件）。以后记录丢失、换浏览器或换手机时，用「导入记录」粘贴回来即可。</p>
    <textarea id="expTa" readonly>${esc(exportText())}</textarea>
    <div class="dlgBtns">
      <button class="btn pri" id="btnCopy">复制</button>
      <button class="btn ghost" id="btnDl">下载备份文件</button>
      <button class="btn ghost" id="btnExpClose">关闭</button>
    </div>
    <p style="margin:10px 0 0">当前共 ${Object.keys(S.ans).length} 条作答记录、${S.wrong.length} 道错题。</p>`);
}
function dlBackup(){
  try {
    const blob = new Blob([exportText()], {type:'application/json'});
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = '__BACKUP__';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
    toast('已开始下载，可在系统「下载」里找到备份文件');
  } catch(e){ toast('下载失败，请改用「复制」方式备份'); }
}
function doImport(){
  openDlg(`
    <h3>导入答题记录</h3>
    <p>粘贴之前导出的备份内容，或选择备份文件。导入后与当前记录合并（同一题以导入为准）。</p>
    <textarea id="impTa" placeholder="粘贴备份内容…" style="height:130px"></textarea>
    <div class="dlgBtns">
      <button class="btn pri" id="btnDoImport">导入</button>
      <button class="btn ghost" id="btnPick">选择文件…</button>
      <button class="btn ghost" id="btnImpClose">关闭</button>
    </div>
    <input type="file" id="impFile" accept=".json,.txt" style="display:none">`);
}
function runImport(text){
  let d = null;
  try { d = JSON.parse(text); } catch(e){}
  if (!d || typeof d !== 'object' || !d.ans || typeof d.ans !== 'object') {
    toast('导入失败：不是有效的备份内容'); return false;
  }
  let n = 0;
  Object.keys(d.ans).forEach(id => { if (QMAP[id] && d.ans[id]) { S.ans[id] = d.ans[id]; n++; } });
  if (Array.isArray(d.wrong)) S.wrong = S.wrong.concat(d.wrong);
  // 维护错题本不变式：错题本 = 当前记录中最新一次答错的题
  S.wrong = [...new Set(S.wrong.filter(id => QMAP[id] && S.ans[id] && S.ans[id].r === 'bad'))];
  save(); renderHome();
  toast(`导入成功：${n} 条作答记录`);
  return true;
}

/* ===== 事件 ===== */
document.addEventListener('click', e => {
  if (e.target.closest('#btnExport')) { doExport(); return; }
  if (e.target.closest('#btnImport')) { doImport(); return; }
  if (e.target.closest('#btnCopy')) { const t = $('#expTa'); if (t) copyTaText(t); return; }
  if (e.target.closest('#btnDl')) { dlBackup(); return; }
  if (e.target.closest('#btnDoImport')) { const t = $('#impTa'); if (t && runImport(t.value)) closeDlg(); return; }
  if (e.target.closest('#btnPick')) { const f = $('#impFile'); if (f) f.click(); return; }
  if (e.target.closest('#btnExpClose') || e.target.closest('#btnImpClose')) { closeDlg(); return; }
  if (e.target.id === 'dlgMask') { closeDlg(); return; }
  if (e.target.closest('#storeBanner .x')) { $('#storeBanner').classList.remove('show'); return; }
  const segB = e.target.closest('#segLayout button');
  if (segB) {
    layout = segB.dataset.l;
    try { localStorage.setItem(LKEY, layout); } catch(err) {}
    applyLayout();
    if (window.__vpFix) {   // 宽视口纠偏下手动切换：电脑=去掉放大还原宽视野，其余=恢复放大
      document.documentElement.style.zoom = (layout === 'desktop') ? '' : ((window.innerWidth || 0) / 390);
    }
    return;
  }
  if (e.target.closest('#btnBack')) { show('home'); renderHome(); return; }
  if (e.target.closest('#btnPrev')) { prevQ(); return; }
  if (e.target.closest('#btnNext')) { nextQ(); return; }
  if (e.target.closest('#btnFinish')) { finish(); return; }
  if (e.target.closest('#btnJudge')) { tryJudgeBlank(); return; }
  if (e.target.closest('#btnHome2')) { show('home'); renderHome(); return; }
  if (e.target.closest('#btnAgain')) {
    if (session && session.src.kind === 'ch') { enterChapter(session.src.ch); return; }
    if (!S.wrong.length) { show('home'); renderHome(); toast('错题已全部巩固，已返回首页'); return; }
    enterWrong();
    return;
  }
  if (e.target.closest('#btnClearWrong')) {
    if (confirm('确定清空错题本？')) { S.wrong = []; save(); renderHome(); }
    return;
  }
  if (e.target.closest('#btnWipe')) {
    if (confirm('确定清空所有答题记录和错题本？')) { S = {ans:{}, wrong:[]}; save(); session = null; renderHome(); }
    return;
  }
  const w = e.target.closest('#cardWrong');
  if (w && !w.disabled) { enterWrong(); return; }
  const ch = e.target.closest('.card.ch');
  if (ch) { enterChapter(+ch.dataset.ch); return; }
  const o = e.target.closest('.opt');
  if (o && view === 'quiz' && session && !o.classList.contains('locked')) {
    judgeCurrent(o.dataset.l);
  }
});

document.addEventListener('input', e => {
  const inp = e.target.closest('input.blank');
  if (!inp || !session || view !== 'quiz') return;
  const s = session;
  if (s.judgedSet.has(s.idx)) return;
  const d = s.draft[s.idx] || (s.draft[s.idx] = []);
  d[+inp.dataset.b] = inp.value;
});

document.addEventListener('change', e => {
  const f = e.target.closest('#impFile');
  if (!f || !f.files || !f.files[0]) return;
  const r = new FileReader();
  r.onload = () => { if (runImport(String(r.result || ''))) closeDlg(); };
  r.onerror = () => toast('读取文件失败');
  r.readAsText(f.files[0], 'utf-8');
});

/* 退到后台/关闭页面前兜底再保存一次 */
window.addEventListener('pagehide', () => save());
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') save(); });

/* 键盘：1-4/A-D 选选项，Enter 下一题/提交 */
document.addEventListener('keydown', e => {
  if ($('#dlgMask').classList.contains('show')) { if (e.key === 'Escape') closeDlg(); return; }
  if (view !== 'quiz' || !session) return;
  const s = session, q = s.qs[s.idx];
  const judged = s.judgedSet.has(s.idx);
  if (e.target.tagName === 'INPUT') {
    if (e.key === 'Enter' && q.t === 'blank' && !judged) { e.preventDefault(); tryJudgeBlank(); }
    return;
  }
  if (e.target.tagName === 'BUTTON' && e.key === 'Enter') return;   // 焦点在按钮上：交给按钮默认激活行为（上一题/下一题/完成/提交各自生效）
  // 焦点在选项上：Enter/空格 = 选中该选项（键盘可访问性）
  const focusOpt = e.target.closest && e.target.closest('.opt');
  if ((e.key === 'Enter' || e.key === ' ') && focusOpt && !focusOpt.classList.contains('locked')) {
    e.preventDefault();
    judgeCurrent(focusOpt.dataset.l);
    return;
  }
  if (e.key === 'Enter') {
    if (judged) { if (s.idx === s.qs.length - 1) finish(); else nextQ(); }
    else if (q.t === 'blank') tryJudgeBlank();
    return;
  }
  if (judged || q.t === 'blank') return;
  const map = {'1':0,'2':1,'3':2,'4':3,'a':0,'b':1,'c':2,'d':3};
  const i = map[e.key.toLowerCase()];
  if (i !== undefined && q.opts[i]) judgeCurrent(q.opts[i].l);
});

/* 启动时校验存储：localStorage 被清空（关后台/清数据）而 IndexedDB 备份仍在 → 自动恢复 */
(async function bootBackup(){
  try {
    if (!(await IDB.open())) return;
    const backup = await IDB.get('state');
    const has = b => !!(b && b.ans && Object.keys(b.ans).length);
    if (!hadLocal && has(backup)) {
      S.ans = backup.ans; S.wrong = backup.wrong || [];
      S.wrong = [...new Set(S.wrong.filter(id => QMAP[id]))];
      save(); renderHome();
      storeWarn('检测到浏览器清掉了本地存储，已自动从备份恢复 <b>' + Object.keys(S.ans).length + '</b> 条作答记录。此浏览器的记录保存不可靠，建议：① 点「导出记录」手动备份一份；② 改用 Chrome/Edge 打开本文件，或通过电脑局域网地址访问。');
      toast('答题记录已从备份恢复');
    } else {
      IDB.set('state', {ans:S.ans, wrong:S.wrong});   // 立即建立/刷新备份
    }
  } catch(e){}
})();

/* ===== 视口纠偏（配合 head 里的预判）=====
   浏览器无视 viewport meta 时（本地文件常见，或开了"电脑版网页"）：先尝试运行时重设 meta；
   仍无效则给根元素设置 zoom，把内容按手机版心放大，恢复手机观感。 */
(function vpFix(){
  if (!window.__vpFix) return;
  try {
    const meta = document.querySelector('meta[name="viewport"]');
    if (meta) meta.setAttribute('content', 'width=device-width, initial-scale=1');
  } catch(e){}
  setTimeout(function(){
    try {
      if (window.innerWidth < 760) { window.__vpFix = false; return; }   // meta 重设已生效
      const dev = Math.min(screen.width, screen.height || 9999);
      const target = (dev > 320 && dev < 600) ? dev : 390;   // 优先按设备实际宽度
      const z = (window.innerWidth || 0) / target;
      if (z > 1.2 && z < 6) document.documentElement.style.zoom = z;
      updLayoutInfo();
    } catch(e){}
  }, 250);
})();

renderHome();
applyLayout();
show('home');
</script>
</body>
</html>'''.replace('__TITLE__', TITLE_H + ' · 答题练习') \
     .replace('__H1__', TITLE_H) \
     .replace('__SUB__', SUB_H) \
     .replace('__KEY__', STORAGE_KEY) \
     .replace('__DB__', DB_NAME) \
     .replace('__APP__', STORAGE_KEY) \
     .replace('__BACKUP__', BACKUP_NAME) \
     .replace('__BG__', UI['bg']) \
     .replace('__ACCENT__', UI['accent']) \
     .replace('__ACCENTBG__', UI['accentbg']) \
     .replace('__ACCENT2__', UI['accent2']) \
     .replace('__RADIUS__', UI['radius']) \
     .replace('__DATA__', data_json)

out = os.path.join(BASE, OUT)
with open(out, 'w', encoding='utf-8', newline='\n') as f:
    f.write(HTML)
print(f'OK: {total} 题, 生成 {out} ({len(HTML)//1024} KB)')
for c in chapters:
    print(f"  {c['name']} {c['title']}: {len(c['questions'])} 题")
