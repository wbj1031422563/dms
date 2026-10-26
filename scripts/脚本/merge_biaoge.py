# -*- coding: utf-8 -*-
"""合并 biaoge.md：按 (第1列 MATCODE, 第2列 ITEM_REVISION_ID) 分组，合并第3列 REMARK。

输出两份：
1. biaoge_合并_保留换行.md —— 同一单元格内用 <br> 保留换行
2. biaoge_合并_分号衔接.md —— 不分行，条目之间用"；"衔接

规则：
- 保留文件中出现的顺序（组内按行序，组间按首次出现序）
- 跳过第3列为空的行
- 组内完全相同的内容去重（消除源文件中整段重复的备注块）
"""
import csv
import io
from collections import OrderedDict

DIR = r"C:\Users\Administrator\Desktop\dms\dms\scripts\脚本"
SRC = DIR + r"\biaoge.md"
OUT_BR = DIR + r"\biaoge_合并_保留换行.md"
OUT_SEMI = DIR + r"\biaoge_合并_分号衔接.md"
OUT_CSV_BR = DIR + r"\biaoge_合并_保留换行.csv"
OUT_CSV_SEMI = DIR + r"\biaoge_合并_分号衔接.csv"

rows = OrderedDict()  # (matcode, rev) -> [remark, ...]

with io.open(SRC, encoding="utf-8-sig") as f:
    for line in f:
        line = line.rstrip()
        if not line.strip():
            continue
        parts = line.split(maxsplit=2)
        if len(parts) < 2:
            continue
        matcode, rev = parts[0], parts[1]
        if matcode == "MATCODE":  # 跳过表头行
            continue
        remark = parts[2].strip() if len(parts) > 2 else ""
        if not remark:
            continue
        bucket = rows.setdefault((matcode, rev), [])
        if remark not in bucket:
            bucket.append(remark)


def build_table(join):
    out = ["| MATCODE | ITEM_REVISION_ID | REMARK |",
           "| --- | --- | --- |"]
    for (matcode, rev), remarks in rows.items():
        cell = join(remarks).replace("|", "\\|")
        out.append("| {} | {} | {} |".format(matcode, rev, cell))
    return "\n".join(out) + "\n"


def strip_tail_semi(s):
    s = s.strip()
    while s.endswith("；") or s.endswith(";"):
        s = s[:-1].rstrip()
    return s


with io.open(OUT_BR, "w", encoding="utf-8") as f:
    f.write(build_table(lambda rs: "<br>".join(rs)))

with io.open(OUT_SEMI, "w", encoding="utf-8") as f:
    f.write(build_table(lambda rs: "；".join(strip_tail_semi(r) for r in rs)))


def write_csv(path, join):
    # utf-8-sig 带 BOM，Excel 直接双击打开不乱码
    with io.open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\r\n")
        w.writerow(["MATCODE", "ITEM_REVISION_ID", "REMARK"])
        for (matcode, rev), remarks in rows.items():
            w.writerow([matcode, rev, join(remarks)])


# CSV 保留换行版：单元格内真实换行（Excel 中自动换行显示）
write_csv(OUT_CSV_BR, lambda rs: "\r\n".join(rs))
# CSV 分号衔接版：单行
write_csv(OUT_CSV_SEMI, lambda rs: "；".join(strip_tail_semi(r) for r in rs))

print("唯一分组数:", len(rows))
print("生成:", OUT_BR)
print("生成:", OUT_SEMI)
print("生成:", OUT_CSV_BR)
print("生成:", OUT_CSV_SEMI)
