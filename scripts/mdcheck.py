#!/usr/bin/env python3
"""가벼운 마크다운 유효성 검사기.
검사 항목:
  1. 펜스 코드블록(```) 균형
  2. Mermaid 블록 존재 및 열림/닫힘 균형, 노드 라벨의 따옴표/괄호 균형
  3. frontmatter(--- ... ---) 유효성 (해당 파일)
  4. 표(table)의 컬럼 수 일관성
  5. 인라인 코드 백틱 균형(라인 단위)
"""
import sys, re

def check_file(path):
    errs, warns = [], []
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")

    # --- 1 & 2: 펜스 코드블록 ---
    fence_stack = []          # (lineno, lang)
    in_fence = False
    cur_lang = None
    mermaid_count = 0
    fence_open_line = 0
    for i, line in enumerate(lines, 1):
        m = re.match(r"^\s*```(\S*)\s*$", line)
        if m:
            if not in_fence:
                in_fence = True
                cur_lang = m.group(1)
                fence_open_line = i
                if cur_lang == "mermaid":
                    mermaid_count += 1
            else:
                in_fence = False
                cur_lang = None
    if in_fence:
        errs.append(f"펜스 코드블록이 닫히지 않음 (열림: {fence_open_line}행)")

    # --- 2b: mermaid 블록 내부 괄호/따옴표 균형 ---
    in_fence = False
    cur_lang = None
    mstart = 0
    mbuf = []
    for i, line in enumerate(lines, 1):
        m = re.match(r"^\s*```(\S*)\s*$", line)
        if m:
            if not in_fence:
                in_fence = True; cur_lang = m.group(1); mstart = i; mbuf = []
            else:
                if cur_lang == "mermaid":
                    text = "\n".join(mbuf)
                    if text.count('"') % 2 != 0:
                        errs.append(f"mermaid 블록({mstart}행)의 따옴표(\") 개수가 홀수")
                    if text.count("[") != text.count("]"):
                        errs.append(f"mermaid 블록({mstart}행)의 대괄호 [] 불균형")
                    if text.count("(") != text.count(")"):
                        errs.append(f"mermaid 블록({mstart}행)의 소괄호 () 불균형")
                    if text.count("{") != text.count("}"):
                        errs.append(f"mermaid 블록({mstart}행)의 중괄호 {{}} 불균형")
                    first = mbuf[0].strip() if mbuf else ""
                    if not re.match(r"^(flowchart|graph|sequenceDiagram|classDiagram|stateDiagram|erDiagram|gantt|pie|journey)", first):
                        warns.append(f"mermaid 블록({mstart}행)의 첫 줄이 다이어그램 타입으로 시작하지 않음: '{first}'")
                in_fence = False; cur_lang = None
        elif in_fence:
            mbuf.append(line)

    # --- 3: frontmatter ---
    if lines and lines[0].strip() == "---":
        end = None
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                end = i; break
        if end is None:
            errs.append("frontmatter 시작(---)만 있고 종료(---)가 없음")
        else:
            for j in range(1, end):
                l = lines[j]
                if l.strip() and not l.startswith(" ") and ":" not in l:
                    errs.append(f"frontmatter {j+1}행: 'key: value' 형식 아님 -> '{l}'")

    # --- 4: 표 컬럼 일관성 ---
    in_fence = False
    tbl = []       # (lineno, ncols)
    def flush_table():
        if len(tbl) >= 2:
            counts = {}
            for ln, nc in tbl:
                counts.setdefault(nc, []).append(ln)
            if len(counts) > 1:
                detail = "; ".join(f"{nc}칸@{v}" for nc, v in counts.items())
                warns.append(f"표({tbl[0][0]}행~)의 컬럼 수 불일치: {detail}")
    for i, line in enumerate(lines, 1):
        if re.match(r"^\s*```", line):
            in_fence = not in_fence
            flush_table(); tbl = []
            continue
        if in_fence:
            continue
        s = line.strip()
        if s.startswith("|") and s.endswith("|") and len(s) > 1:
            ncols = len([c for c in s.split("|")[1:-1]])
            tbl.append((i, ncols))
        else:
            flush_table(); tbl = []
    flush_table()

    # --- 5: 인라인 백틱 균형 (펜스 밖, 라인 단위) ---
    in_fence = False
    for i, line in enumerate(lines, 1):
        if re.match(r"^\s*```", line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        # 코드블록 밖에서 한 줄 안 백틱 홀수면 의심
        if line.count("`") % 2 != 0:
            warns.append(f"{i}행: 인라인 백틱(`) 개수가 홀수일 수 있음")

    return errs, warns, mermaid_count

def main():
    total_err = 0
    for path in sys.argv[1:]:
        errs, warns, mcount = check_file(path)
        status = "OK" if not errs else "FAIL"
        print(f"\n=== {path}  [{status}]  (mermaid 블록 {mcount}개) ===")
        for e in errs:
            print(f"  [ERROR] {e}")
        for w in warns:
            print(f"  [warn ] {w}")
        if not errs and not warns:
            print("  문제 없음")
        total_err += len(errs)
    print(f"\n총 ERROR: {total_err}")
    sys.exit(1 if total_err else 0)

if __name__ == "__main__":
    main()
