# script-dedup

Detect duplicate content across a batch of TikTok digital-human live-stream scripts.

Given an XLSX export or a ZIP archive of scripts, it reports:

- **Loop repetition rate** — exact loops that appear verbatim in more than one script
- **Duplicate loop list** — each repeated loop with the script IDs it appears in
- **Longest common substrings** — top N cross-script LCS pairs with character counts

## Install

```bash
pip install openpyxl
```

Python 3.10+ required (uses `list[str]` type hints).

## Usage

```bash
python dedup.py <file.xlsx>
python dedup.py <file.zip>

# options
python dedup.py <file.xlsx> --min-len 100   # raise LCS threshold (default 50)
python dedup.py <file.xlsx> --top 20        # show more LCS pairs (default 10)
```

## Input formats

**XLSX** — exported from the script management system. Two column layouts are auto-detected:

| Format | col 0 | col 1 | col 2 |
|--------|-------|-------|-------|
| A | task_id | seq | content |
| B | seq | content | — |

**ZIP** — one plain-text file per script. Files are sorted alphabetically and numbered from 1.

## Output

```
脚本数: 60
语言样本: สาวๆ คะ มีใครเป็นเหมือนกันบ้างไหมคะ? ...
长度范围: 5199 ~ 11319 字符
平均长度: 7972 字符

Loop 分析:
  总 loop 数: 1021  唯一: 1021  重复组: 0  重复率: 0.0%  ✅ 无重复问题
  >=50字符重复脚本对: 821  (耗时 9.7s)
  全局最长重复: 120 字符，脚本#15 ↔ #29

========================================================================
完全相同的跨脚本 Loop（共 0 个）
========================================================================

========================================================================
跨脚本最长重复子串（前 10 对）
========================================================================

脚本#15 ↔ 脚本#29  120字符
  "ห้ามใช้ในช่วงที่มีประจำเดือนมาปกติ"...
```

## Repetition rate thresholds

| Rate | Rating |
|------|--------|
| 0% | ✅ No issues |
| 1–10% | 🟡 Minor, acceptable |
| 10–30% | 🟠 Moderate, consider regenerating |
| >30% | 🔴 Severe, likely to hurt platform distribution |

## How it works

**Loop exact match** — each script is split on blank lines into "loops". Loops are whitespace-normalized and counted across all scripts. Any loop appearing in more than one script is flagged.

**LCS search** — uses a sliding-window ngram hash. For each candidate length from 500 down to `--min-len` (step 10), it builds a hash map of all substrings and records the longest match per script pair. Time complexity is O(L × N²) where L is the length range and N is total script characters.

## License

MIT
