#!/usr/bin/env python3
"""
script-dedup: Detect duplicate loops and longest common substrings
across a batch of TikTok digital-human live-stream scripts.

Supports XLSX exports and ZIP archives of plain-text scripts.

Usage:
    python dedup.py <file.xlsx>
    python dedup.py <file.zip>
    python dedup.py <file.xlsx> --min-len 100   # raise LCS threshold
    python dedup.py <file.xlsx> --top 20        # show more LCS pairs
"""

import argparse
import re
import sys
import time
import zipfile

try:
    import openpyxl
except ImportError:
    sys.exit("openpyxl is required: pip install openpyxl")


# ── helpers ───────────────────────────────────────────────────────────────────

def split_loops(content: str) -> list[str]:
    """Split a script into loops on blank lines."""
    return [b.strip() for b in re.split(r"\n\n", content) if b.strip()]


def normalize(text: str) -> str:
    """Strip all whitespace for comparison."""
    return re.sub(r"\s+", "", text)


# ── loaders ───────────────────────────────────────────────────────────────────

def load_xlsx(path: str) -> dict[str, str]:
    """
    Load scripts from an XLSX export.

    Supports two column layouts:
      Format A: col0=task_id  col1=seq  col2=content
      Format B: col0=seq      col1=content
    """
    wb = openpyxl.load_workbook(path, read_only=True)
    ws = wb.active
    scripts: dict[str, str] = {}
    for row in ws.iter_rows(values_only=True):
        if row[0] is None:
            continue
        col0 = str(row[0]).strip()
        col1 = str(row[1]).strip() if row[1] is not None else ""
        if col1.isdigit():                          # Format A
            seq = col1
            content = str(row[2]).strip() if len(row) > 2 and row[2] is not None else ""
        elif col0.isdigit():                        # Format B
            seq = col0
            content = col1
        else:
            continue
        if content:
            scripts[seq] = content
    return scripts


def load_zip(path: str) -> dict[str, str]:
    """Load scripts from a ZIP archive (one plain-text file per script)."""
    scripts: dict[str, str] = {}
    with zipfile.ZipFile(path, "r") as zf:
        seq = 1
        for name in sorted(zf.namelist()):
            if name.endswith("/") or name.startswith("__MACOSX"):
                continue
            with zf.open(name) as f:
                raw = f.read()
                try:
                    content = raw.decode("utf-8").strip()
                except UnicodeDecodeError:
                    content = raw.decode("gbk", errors="replace").strip()
            if content:
                scripts[str(seq)] = content
                seq += 1
    return scripts


# ── analysis ──────────────────────────────────────────────────────────────────

def exact_loop_duplicates(scripts: dict[str, str]):
    """Find loops that appear verbatim in more than one script."""
    all_loops: list[tuple[str, str, str]] = []  # (seq, norm, original)
    loop_index: dict[str, list[str]] = {}

    for seq, content in scripts.items():
        for loop in split_loops(content):
            norm = normalize(loop)
            all_loops.append((seq, norm, loop))
            loop_index.setdefault(norm, []).append(seq)

    total = len(all_loops)
    dup_groups = {k: v for k, v in loop_index.items() if len(set(v)) > 1}
    dup_rate = (
        sum(len(v) - 1 for v in loop_index.values() if len(set(v)) > 1)
        / total * 100
        if total else 0
    )
    return all_loops, loop_index, dup_groups, total, dup_rate


def lcs_pairs(scripts: dict[str, str], min_len: int = 50):
    """
    Find the longest common substring between every pair of scripts.

    Uses a sliding-window ngram hash: iterates from max_len down to min_len
    in steps of 10, recording the longest match per pair.
    """
    texts = [(seq, normalize(content)) for seq, content in scripts.items()]
    seen_pairs: dict[tuple[str, str], tuple[int, str]] = {}

    t0 = time.time()
    for length in range(500, min_len - 1, -10):
        ngram_map: dict[str, str] = {}
        for seq, text in texts:
            for i in range(len(text) - length + 1):
                ng = text[i: i + length]
                if ng in ngram_map:
                    other = ngram_map[ng]
                    if other != seq:
                        pair = tuple(sorted([other, seq], key=int))
                        if pair not in seen_pairs or seen_pairs[pair][0] < length:
                            seen_pairs[pair] = (length, ng)
                else:
                    ngram_map[ng] = seq
    elapsed = time.time() - t0
    return seen_pairs, elapsed


# ── output ────────────────────────────────────────────────────────────────────

SEP = "=" * 72
DIV = "─" * 72

RATING = [
    (0,   "✅ 无重复问题"),
    (10,  "🟡 轻微重复，可接受"),
    (30,  "🟠 中度重复，建议优化"),
    (101, "🔴 严重重复，影响平台推流，需重新生成"),
]

def rating(dup_rate: float) -> str:
    for threshold, label in RATING:
        if dup_rate <= threshold:
            return label
    return RATING[-1][1]


def print_report(scripts, all_loops, dup_groups, total, dup_rate,
                 seen_pairs, elapsed, top: int = 10):
    lengths = [len(v) for v in scripts.values()]
    sample = list(scripts.values())[0][:80] if scripts else ""

    print(f"脚本数: {len(scripts)}")
    print(f"语言样本: {sample}")
    print(f"长度范围: {min(lengths)} ~ {max(lengths)} 字符")
    print(f"平均长度: {sum(lengths) // len(lengths)} 字符")

    global_pair = max(seen_pairs.items(), key=lambda x: x[1][0], default=None)
    global_max = global_pair[1][0] if global_pair else 0

    print(f"\nLoop 分析:")
    print(f"  总 loop 数: {total}  唯一: {total - sum(len(v)-1 for v in {} .values())}  "
          f"重复组: {len(dup_groups)}  重复率: {dup_rate:.1f}%  {rating(dup_rate)}")
    print(f"  >=50字符重复脚本对: {len(seen_pairs)}  (耗时 {elapsed:.1f}s)")
    if global_pair:
        print(f"  全局最长重复: {global_max} 字符，"
              f"脚本#{global_pair[0][0]} ↔ #{global_pair[0][1]}")

    # exact duplicate loops
    print(f"\n{SEP}")
    print(f"完全相同的跨脚本 Loop（共 {len(dup_groups)} 个）")
    print(SEP)
    for i, (norm, seqs) in enumerate(
        sorted(dup_groups.items(), key=lambda x: -len(set(x[1]))), 1
    ):
        unique_seqs = sorted(set(seqs), key=int)
        orig = next((loop for s, n, loop in all_loops if n == norm), norm)
        print(f"\n【重复#{i}】出现在 {len(unique_seqs)} 个脚本: "
              f"{', '.join('#' + s for s in unique_seqs)}")
        print(DIV)
        print(orig)

    # longest common substrings
    print(f"\n{SEP}")
    print(f"跨脚本最长重复子串（前 {top} 对）")
    print(SEP)
    for (s1, s2), (length, fragment) in sorted(
        seen_pairs.items(), key=lambda x: -x[1][0]
    )[:top]:
        print(f"\n脚本#{s1} ↔ 脚本#{s2}  {length}字符")
        print(f"  {fragment[:150]}{'...' if len(fragment) > 150 else ''}")


# ── CLI ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Detect duplicate content across a batch of live-stream scripts."
    )
    parser.add_argument("file", help="Path to .xlsx or .zip file")
    parser.add_argument(
        "--min-len", type=int, default=50,
        help="Minimum substring length for LCS search (default: 50)"
    )
    parser.add_argument(
        "--top", type=int, default=10,
        help="Number of longest LCS pairs to display (default: 10)"
    )
    args = parser.parse_args()

    path = args.file
    if path.endswith(".xlsx"):
        scripts = load_xlsx(path)
    elif path.endswith(".zip"):
        scripts = load_zip(path)
    else:
        sys.exit("Unsupported format. Provide a .xlsx or .zip file.")

    if not scripts:
        sys.exit("No scripts found. Check the file format.")

    all_loops, loop_index, dup_groups, total, dup_rate = exact_loop_duplicates(scripts)
    seen_pairs, elapsed = lcs_pairs(scripts, min_len=args.min_len)
    print_report(scripts, all_loops, dup_groups, total, dup_rate,
                 seen_pairs, elapsed, top=args.top)


if __name__ == "__main__":
    main()
