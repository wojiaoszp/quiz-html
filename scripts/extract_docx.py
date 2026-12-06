# -*- coding: utf-8 -*-
"""学习通导出的 docx 题库 → parsed.json + questions_flat.txt

用法:
    python extract_docx.py <题库.docx> [输出目录]

适用对象: 正文中为 "章节名 + JSON 题目数组" 文本的学习通导出 docx。
可选加速器: 其他来源的题库(Word 试卷/Excel/纯文本/截图)不必经过本脚本,
按 references/data-format.md 整理成同样的 parsed.json 即可。
零第三方依赖 (zipfile + re 直接解析 OOXML)。

产出:
    parsed.json        {章节名: [题对象]} 中间格式 (schema 见 references/data-format.md)
    questions_flat.txt 人类可读核对版
    raw.txt            仅当 JSON 模式识别失败时输出全文, 供人工解析

docx 里若混有封面/说明文字没关系 —— 扫描器只认 "第X章" 行和括号平衡的 JSON 块。
"""
import json, os, re, sys, zipfile

sys.stdout.reconfigure(encoding='utf-8')

CH_RE = re.compile(r'^\s*第[一二三四五六七八九十百千两0-9]{1,6}\s*章\s*$')


def docx_paragraphs(path):
    """读 docx, 返回段落文本列表 (保留段落边界, 反转义 XML 实体)。"""
    with zipfile.ZipFile(path) as z:
        xml = z.read('word/document.xml').decode('utf-8')
    paras = []
    for pm in re.finditer(r'<w:p[ >].*?</w:p>|<w:p[^>]*/>', xml, re.S):
        texts = re.findall(r'<w:t[^>]*>(.*?)</w:t>', pm.group(0), re.S)
        line = ''.join(texts)
        # XML 实体反转义; &amp; 必须最后, 避免二次解包
        for a, b in (('&lt;', '<'), ('&gt;', '>'), ('&quot;', '"'), ('&apos;', "'")):
            line = line.replace(a, b)
        line = line.replace('&amp;', '&')
        paras.append(line)
    return paras


def split_json_blocks(lines):
    """逐行扫描: 章节行开新章, '[' 起累计到括号平衡 (跳过字符串字面量) 后 json.loads。
    返回 [(章节名 or None, [题对象])], 顺序保持。"""
    out, cur_ch, buf, depth, in_str, escape = [], None, [], 0, False, False

    def flush():
        nonlocal buf, depth, in_str, escape
        if not buf:
            return None
        text = '\n'.join(buf)
        buf, depth, in_str, escape = [], 0, False, False
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            print(f'  ! JSON 解析失败 (疑似在 {cur_ch}): {e}')
            return None

    for line in lines:
        if depth == 0 and CH_RE.match(line):
            cur_ch = line.strip()
            continue
        if depth == 0 and not line.strip():
            continue
        if depth == 0:
            # 章节行之外的非空行: 要么是 JSON 起始 '[', 要么是无关文本
            if line.strip().startswith('['):
                buf.append(line)
                depth = _scan_depth(line, depth)
            # else: 无关文本, 跳过
            continue
        buf.append(line)
        depth = _scan_depth(line, depth)
        if depth <= 0:
            items = flush()
            if isinstance(items, list):
                out.append((cur_ch, items))
            elif buf is not None:
                pass  # 解析失败已在 flush 里报告
    if depth > 0:
        print(f'  ! 文件结尾仍有未闭合的 JSON 块 (疑似 {cur_ch}), 已丢弃')
    return out


def _scan_depth(line, depth):
    """累计一行里的 [ ] 深度, 跳过 JSON 字符串字面量内部 (处理 \\" 转义)。
    注意 depth 跨行延续时 in_str 状态无法简单按行独立判断 —— 因此本函数要求
    调用方只在"行首不在字符串内"的前提下使用; 学习通导出的 JSON 字符串内
    不会出现裸换行 (json.loads 也不允许), 故按行独立扫描是安全的。"""
    in_str, esc = False, False
    for c in line:
        if in_str:
            if esc:
                esc = False
            elif c == '\\':
                esc = True
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == '[':
            depth += 1
        elif c == ']':
            depth -= 1
    return depth


def flat_text(chapters):
    """生成人类可读核对版。"""
    out = []
    for name, items in chapters:
        out.append(f'===== {name} =====')
        for q in items:
            out.append(f"[{q.get('type', '?')}#{q.get('number', '?')}] {q.get('stem', '')}")
            for o in q.get('options', []):
                out.append(f"  {o.get('letter', '?')}. {o.get('text', '')}")
        out.append('')
    return '\n'.join(out)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)
    docx = sys.argv[1]
    outdir = sys.argv[2] if len(sys.argv) > 2 else os.path.dirname(os.path.abspath(docx))
    os.makedirs(outdir, exist_ok=True)

    paras = docx_paragraphs(docx)
    print(f'读取 {docx}: {len(paras)} 个段落')
    blocks = split_json_blocks(paras)

    if not blocks:
        raw = os.path.join(outdir, 'raw.txt')
        open(raw, 'w', encoding='utf-8', newline='\n').write('\n'.join(paras))
        print(f'未识别到 "章节名 + JSON" 模式。全文已存 {raw}\n'
              f'请阅读 raw.txt 后手写解析脚本, 转成 references/data-format.md 描述的 parsed.json 格式。')
        raise SystemExit(2)

    # 合并同名章节 (docx 里同一章可能分多块出现), 保留出现顺序
    merged, order = {}, []
    for name, items in blocks:
        key = name if name else f'未命名章节{len(merged) + 1}'
        if key not in merged:
            merged[key] = []
            order.append(key)
        merged[key].extend(items)

    for k in order:
        qs = merged[k]
        kinds = {}
        for q in qs:
            kinds[q.get('type', '?')] = kinds.get(q.get('type', '?'), 0) + 1
        detail = ', '.join(f'{t}{n}题' for t, n in kinds.items())
        print(f'  {k}: {len(qs)} 题 ({detail})')

    pj = os.path.join(outdir, 'parsed.json')
    with open(pj, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(merged, f, ensure_ascii=False, indent=1)
    ft = os.path.join(outdir, 'questions_flat.txt')
    open(ft, 'w', encoding='utf-8', newline='\n').write(flat_text([(k, merged[k]) for k in order]))

    total = sum(len(v) for v in merged.values())
    print(f'OK: {len(order)} 章 {total} 题 → {pj}\n核对版: {ft}')


if __name__ == '__main__':
    main()
