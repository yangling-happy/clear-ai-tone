#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
quick_scan.py — clear-ai-tone · 跨平台机械扫描（纯标准库）。

为什么要它：
  旧版 references/quick-scan-regex.md 给的一键命令里，半角标点那条用了 `grep -P`。
  macOS 自带 BSD grep 没有 -P、不认 `\\x{}`，本机直接报 `grep: invalid option -- P`，
  四条零容忍里唯独这一条在 macOS 上失效。本脚本把它写成纯 stdlib，
  macOS / Linux / Windows(py3) 一份代码通跑，不再依赖 GNU grep 的 PCRE。

扫什么（每条都标明兑现方式，与 references/quick-scan-regex.md 一一对应）：
  half     中文正文里夹半角标点 , ; : .   —— 唯一真硬闸：默认退出码卡它，必须清零
  dash     破折号串 ——                     —— 提示项（正文可留 1-2 个，滥用才改）
  b2       口号式伪二分与翻案体        —— 提示项，机器只报形式、人判意图
  invert   无信息增量的倒装            —— 提示项，机器只报形式、人判意图
  meta     元话语（值得深思/引人深思…） —— 提示项，命中建议删，但默认不卡退出码
  heading  空量词标题                  —— 提示项；普通数字章节编号允许使用
  disclaim 正文里的免责尾巴（以上仅依据/未核实…）—— 提示项，原文本来就有的照留（人判）
  defensive 防御性写作（不要据此/不代表/不等于…）—— 提示项，机器只报形式、人判语义
  selfeval 结构自评与方法自夸（拆分后更容易定位…）—— 提示项，机器只报形式、人判机制
  codedense 代码堆砌长段（单段过长且密布代码符号）—— 提示项，机器只报形式、人判改拆

不误报什么（受保护跨度，扫之前先屏蔽）：
  ``` 围栏代码块整段（含跨行 HTML 注释）、`行内代码`、http(s):// 与 www. 链接、markdown 链接里的 url。
  英文词尾贴的半角标点（如「调用API,完成」）故意不报——只认中文字符直接贴半角标点，
  宁可漏这一处，也不误杀中英混排的合理用法（参见 references/protected-spans.md）。

退出码：
  0 = --fail-on 指定类别（默认 half）零命中
  1 = --fail-on 指定类别有命中
  2 = 用法/文件错误，或输入异常（如未闭合代码围栏）——不静默放行
  默认只有 half 卡退出码；dash/b2/invert/meta/heading/disclaim/defensive/selfeval/codedense 是提示项，默认只报告，
  需要硬卡时用 --fail-on meta,dash,b2,invert,heading,disclaim,defensive,selfeval,codedense 打开。
"""

import argparse
import re
import sys

# 中日韩统一表意文字（含扩展 A、兼容表意文字；繁体如「體/學」也在范围内），
# 外加常见闭引号/闭书名号/闭括号——半角标点贴在这些后面也算"夹在中文里"。
CJK_OR_CLOSE = (
    r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
    r"\u300d\u300f\u300b\u3011\u201d\u2019\uff09]"  # 」』》〕”’）
)

# 1) 半角标点夹中文：中文字符（或闭标点）后直接跟半角逗号/分号/冒号；句号后不接数字（放过 3.14、v1.2）。
RE_HALF = re.compile(CJK_OR_CLOSE + r"[,;:]|" + CJK_OR_CLOSE + r"\.(?![0-9])")

# 2) 破折号串（中文破折号是两个 U+2014 连写 ——）。
RE_DASH = re.compile(r"\u2014{2}")

# 3) B2 口号式伪二分与翻案体（与 quick-scan-regex.md 正则逐字对应）。
#    「X 是 A，不是 B」只做候选提示；真实技术限制由人判断后豁免。
RE_B2 = re.compile(
    r"不是[^，。；\n]{1,30}[，,](而)?是[^，。\n]{1,30}"
    r"|这不是[^，。\n]{1,30}"
    r"|管的是[^，。\n]{1,20}不管"
    r"|(?:^|[。！？；：])[^，。！？；：\n]{1,24}(?:是|的是)[^，。！？；：\n]{1,30}[，,]不是[^，。！？；：\n]{1,30}"
    r"|不在[^，。\n]{1,15}[，,]?而(在|是)"
    r"|你以为[^，。\n]{1,30}[，,]?其实"
    r"|(?:看似|表面上)[^，。\n]{1,30}[，,]?实则"
    r"|回头才(?:发现|明白)"
    r"|真正[^，。\n]{1,20}的是"
    r"|不重要[，,]重要的是"
)

# 4) 无信息增量的倒装：先陈述 A，再用“真正/实际…却/才/反而…”硬造转折。
#    真实反差与必要条件也可能长成相似形式，因此只做候选提示，由人做换序测试。
RE_INVERT = re.compile(
    r"(?:^|[。！？；])[^，。！？；\n]{1,50}[，,](?:真正|实际)"
    r"[^，。！？；\n]{1,35}(?:却|才|反而)[^，。！？；\n]{1,50}"
)

# 5) 元话语：抬姿态的空判断词。
RE_META = re.compile(r"值得深思|值得关注|值得玩味|不禁让人|引人深思|发人深省|令人深思|不禁要问")

# 6) 空量词标题（只在 ATX 标题行 # 上判；普通数字章节编号不报）。
RE_HEADING = re.compile(
    r"^#{1,6}\s*("
    r"其[一二三四五六七八九十]"
    r"|第[一二三四五六七八九十0-9]+[步刀条个板斧维度方面]"
    r"|[一二三四五六七八九十0-9]+个?(?:刀|步|条|板斧|维度|方面)"
    r")"
)

# 7) 正文里的免责尾巴：交代依据、没核实什么，或把已说过的不确定再补一句（症状库结构级第 6 条）。
#    「尚未验证」「还要看测试结果」「未经核实的消息」这类正常说法不报；原文本来就有的，由人判断后照留。
RE_DISCLAIM = re.compile(
    r"(?:以上|上述)[^。！？\n]{0,15}(?:仅|只)(?:依据|根据|基于)"
    r"|(?:以上|上述)[^。！？\n]{0,15}按(?:你|您)的"
    r"|未(?:做|经过?)?(?:额外|进一步|实际)?的?(?:核验|核实|核查|查证)(?!的)"
    r"|(?:无法|没法|没有|尚未|还没)(?:核验|核实|查证)(?!的)"
    r"|还(?:得|要|需要)看[^。！？\n]{0,15}(?:什么时候|何时)"
)

# 8) 防御性写作：先假定读者会误解，再用否定或劝告补边界（症状库结构级第 7 条）。
#    安全禁令、产品限制和真实纠错也会命中，因此只做提示，必须由人判断。
RE_DEFENSIVE = re.compile(
    r"不要据此(?:断定|认为|理解)"
    r"|不能据此(?:断定|认为|说明|推出)"
    r"|并?不(?:代表|等于|意味着)"
    r"|不要(?:一上来|误以为|简单认为|轻易认为)"
    r"|切勿(?:认为|据此)"
    r"|别(?:据此|误以为)"
)

# 9) 结构自评与方法自夸：先评价拆分、分类或框架“更容易、更清楚”，再进入事实。
#    真实机制收益也可能命中，因此只做提示；删除测试和机制判断必须由人完成。
RE_SELFEVAL = re.compile(
    r"(?:把|将)[^，。！？；\n]{1,40}(?:分开|分层|拆开|拆分|分类|分成)"
    r"[^，。！？；\n]{0,12}后[，,]?[^。！？；\n]{0,35}(?:更|会|就|可以|能够|有助于|便于)"
    r"[^。！？；\n]{0,18}(?:容易|方便|清楚|清晰)[^。！？；\n]{0,18}(?:定位|理解|排查|复用|分析)"
    r"|(?:按照|沿着|通过)[^，。！？；\n]{0,30}(?:结构|分类|框架|链路|拆法)"
    r"[^。！？；\n]{0,30}(?:可以|能够|有助于|便于)[^。！？；\n]{0,18}(?:容易|方便|清楚|清晰)"
    r"|(?:这样|这么做|这种拆法|这种分法|如此拆分)[^。！？；\n]{0,30}(?:更容易|更方便|更清楚|更清晰)"
)

# 10) 代码堆砌长段：单段过长且密布行内代码、文件名、方法链、路径或 snake/camel 标识符。
#     对照表行与标题行跳过；只做建议提示，由人判断是否改拆为“对照表 + 短段”。
RE_CODE_TOKEN = re.compile(
    r"`[^`\n]+`"
    r"|/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_.-]+)+"
    r"|[A-Za-z][A-Za-z0-9_]*(?:\(\))?(?:\.[A-Za-z0-9_]+(?:\(\))?)+"
    r"|[a-z]{2,}[A-Z][A-Za-z0-9]*(?:\(\))?"
    r"|[A-Z][a-z0-9]+[A-Z][A-Za-z0-9]*(?:\(\))?"
    r"|[a-z]+_[a-z0-9_]+"
    r"|[A-Z][A-Z0-9_]{2,}"
)

# 受保护跨度：行内代码、链接、HTML 注释（先屏蔽，避免把代码/URL/注释标记里的半角标点当病）。
RE_INLINE_CODE = re.compile(r"`[^`]*`")
RE_URL = re.compile(r"https?://\S+|www\.\S+")
RE_MD_LINK_URL = re.compile(r"(\[[^\]]*\])\(\s*(https?://[^)\s]+|[^)\s]+\.[^)\s]+)\s*\)")
# HTML 注释（含本技能自己的宪法标记 <!-- 底线条款:开始 -->）是结构标记，不是交付正文，剥掉。
RE_HTML_COMMENT = re.compile(r"<!--.*?-->")

CHECKS = ("half", "dash", "b2", "invert", "meta", "heading", "disclaim", "defensive", "selfeval", "codedense")
CN = {
    "half": "半角标点",
    "dash": "破折号串",
    "b2": "B2 伪二分",
    "invert": "无信息增量倒装（人判）",
    "meta": "元话语",
    "heading": "空量词标题",
    "disclaim": "免责尾巴（原文有的照留）",
    "defensive": "防御性写作（人判）",
    "selfeval": "结构自评与方法自夸（人判）",
    "codedense": "代码堆砌长段（人判）",
}


def check_codedense(raw: str) -> str:
    """检测单段是否过长且密布代码符号；跳过标题与 Markdown 表格行。"""
    s = raw.strip()
    if not s or s.startswith("#") or s.startswith("|"):
        return ""
    cleaned = RE_HTML_COMMENT.sub("", s)
    cleaned = RE_MD_LINK_URL.sub(r"\1", cleaned)
    cleaned = RE_URL.sub("", cleaned).strip()
    if not cleaned:
        return ""
    eff_len = len(re.sub(r"\s+", "", cleaned))
    if eff_len < 180:
        return ""
    sym_cnt = len(RE_CODE_TOKEN.findall(cleaned))
    if (eff_len >= 180 and sym_cnt >= 6) or (eff_len >= 300 and sym_cnt >= 4):
        return "%d字/%d个代码符号，建议拆短并先列模块对照表" % (eff_len, sym_cnt)
    return ""


def mask_protected(line: str) -> str:
    """把行内代码和 URL 换成等长空格，使这些位置不参与匹配；返回屏蔽后的行。"""
    masked = RE_INLINE_CODE.sub(lambda m: " " * len(m.group()), line)
    masked = RE_MD_LINK_URL.sub(lambda m: m.group(1) + "(" + " " * (len(m.group(2))) + ")", masked)
    masked = RE_URL.sub(lambda m: " " * len(m.group()), masked)
    masked = RE_HTML_COMMENT.sub(lambda m: " " * len(m.group()), masked)
    return masked


def scan_line(line: str, checks, raw_line: str = ""):
    """对单行跑所选检查，返回 {check: [匹配片段,...]}。line 是屏蔽后的行。"""
    hits = {}
    if "half" in checks:
        ms = RE_HALF.findall(line)
        # findall 在有分组时返回分组；这里整体匹配，用 finditer 拿片段更直观。
        frags = [m.group() for m in re.finditer(RE_HALF, line)]
        if frags:
            hits["half"] = frags
    if "dash" in checks:
        n = len(RE_DASH.findall(line))
        if n:
            hits["dash"] = ["—— x%d" % n]
    if "b2" in checks:
        frags = [m.group() for m in re.finditer(RE_B2, line)]
        if frags:
            hits["b2"] = frags
    if "invert" in checks:
        frags = [m.group() for m in re.finditer(RE_INVERT, line)]
        if frags:
            hits["invert"] = frags
    if "meta" in checks:
        frags = [m.group() for m in re.finditer(RE_META, line)]
        if frags:
            hits["meta"] = frags
    if "heading" in checks and RE_HEADING.match(line):
        hits["heading"] = [line.strip()[:40]]
    if "disclaim" in checks:
        frags = [m.group() for m in re.finditer(RE_DISCLAIM, line)]
        if frags:
            hits["disclaim"] = frags
    if "defensive" in checks:
        frags = [m.group() for m in re.finditer(RE_DEFENSIVE, line)]
        if frags:
            hits["defensive"] = frags
    if "selfeval" in checks:
        frags = [m.group() for m in re.finditer(RE_SELFEVAL, line)]
        if frags:
            hits["selfeval"] = frags
    if "codedense" in checks and raw_line:
        msg = check_codedense(raw_line)
        if msg:
            hits["codedense"] = [msg]
    return hits


def _blank_keep_newlines(m):
    """把匹配块换成等长空格，但保留换行，使行号不漂移。"""
    return re.sub(r"[^\n]", " ", m.group())


def scan_file(path: str, checks):
    """扫一个文件，返回 (per_line_results, error)。per_line_results: list[(lineno, hits)]。"""
    results = []
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        return results, "读取失败: %s" % e

    # 跨行 HTML 注释整体剥除（DOTALL），保留换行以维持行号；块内半角标点一律不当病。
    text = re.sub(r"<!--.*?-->", _blank_keep_newlines, text, flags=re.DOTALL)

    in_fence = False
    fence_marker = None
    fence_open_line = 0
    for i, raw in enumerate(text.split("\n"), 1):
        stripped = raw.strip()
        # 围栏代码块状态机：``` 或 ~~~ 起/止。块内整行不扫。
        if stripped.startswith("```") or stripped.startswith("~~~"):
            marker = stripped[:3]
            if not in_fence:
                in_fence = True
                fence_marker = marker
                fence_open_line = i
            elif marker == fence_marker:
                in_fence = False
                fence_marker = None
            continue
        if in_fence:
            continue
        masked = mask_protected(raw)
        hits = scan_line(masked, checks, raw_line=raw)
        if hits:
            results.append((i, hits, raw.rstrip()))

    if in_fence:
        # 奇数个围栏标记 = 未闭合：其后内容被当代码跳过，会让脏稿假绿，必须报错而非静默放行。
        return results, (
            "第 %d 行起出现未闭合的代码围栏（%s），其后内容被当代码块跳过——"
            "这会让半角标点漏报、脏稿假绿。请先闭合围栏再扫。" % (fence_open_line, fence_marker)
        )
    return results, None


def main(argv=None):
    p = argparse.ArgumentParser(
        description="好好说话 · 跨平台改前逐字扫（纯 stdlib，替代 grep -P）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("files", nargs="+", help="要扫的中文 markdown/文本文件，可多个")
    p.add_argument("--checks", default=",".join(CHECKS),
                   help="逗号选择要跑的检查: %s（默认全部）" % ",".join(CHECKS))
    p.add_argument("--fail-on", default="half",
                   help="哪些类别命中时退出码=1（逗号分隔；默认 half，即硬闸只卡半角标点）")
    p.add_argument("--quiet", action="store_true", help="只输出命中摘要，不打印命中行原文")
    args = p.parse_args(argv)

    checks = tuple(c.strip() for c in args.checks.split(",") if c.strip() in CHECKS)
    if not checks:
        p.error("--checks 没有合法项，可选: %s" % ",".join(CHECKS))
    fail_on = tuple(c.strip() for c in args.fail_on.split(",") if c.strip() in CHECKS)

    total = {c: 0 for c in checks}
    failed = False
    any_file_error = False

    for path in args.files:
        results, err = scan_file(path, checks)
        if err:
            print("[!] %s: %s" % (path, err), file=sys.stderr)
            any_file_error = True
            continue
        print("=== %s ===" % path)
        if not results:
            print("    (clean)")
            continue
        for lineno, hits, raw in results:
            for c, frags in hits.items():
                total[c] += 1
                tag = "硬闸" if c == "half" else "建议/体检"
                print("  [%s·%s] L%d: %s" % (CN[c], tag, lineno, " | ".join(frags)))
                if not args.quiet:
                    print("        %s" % raw[:100])
                if c in fail_on:
                    failed = True

    print("---- 摘要 ----")
    for c in checks:
        print("  %-8s %d 处" % (CN[c], total[c]))
    print("  fail-on=%s -> %s" % (",".join(fail_on) or "(无)", "有命中，退出1" if failed else "零命中，退出0"))

    if any_file_error:
        return 2
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
