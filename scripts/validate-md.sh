#!/usr/bin/env bash
# 마크다운 유효성 검사: (1) 정적 검사 + (2) mermaid 실제 렌더링 검증
# 사용법: scripts/validate-md.sh [파일.md ...]
#   인자 없으면 저장소 내 모든 *.md 검사
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SCRIPT_DIR="$ROOT/scripts"

# mise가 있으면 활성화(mmdc 경로 확보)
if command -v mise >/dev/null 2>&1; then
  eval "$(mise activate bash --shims)" 2>/dev/null || true
fi

# 대상 파일 목록
if [ "$#" -gt 0 ]; then
  FILES=("$@")
else
  # shellcheck disable=SC2207
  FILES=($(find "$ROOT" -name '*.md' -not -path '*/node_modules/*'))
fi

echo "### 1) 정적 검사 (펜스/frontmatter/표/mermaid 문법) ###"
python3 "$SCRIPT_DIR/mdcheck.py" "${FILES[@]}"
STATIC_RC=$?

echo
echo "### 2) mermaid 실제 렌더링 검증 (mmdc) ###"
RENDER_RC=0
if ! command -v mmdc >/dev/null 2>&1; then
  echo "  [skip] mmdc 없음 — 'pnpm add -g @mermaid-js/mermaid-cli' 설치 필요"
else
  TMP="$(mktemp -d)"
  PP="$TMP/puppeteer.json"
  printf '{ "args": ["--no-sandbox"] }' > "$PP"
  for f in "${FILES[@]}"; do
    if grep -q '```mermaid' "$f" 2>/dev/null; then
      if mmdc -i "$f" -o "$TMP/out.md" -p "$PP" >/dev/null 2>"$TMP/err.log"; then
        n=$(grep -c '```mermaid' "$f")
        echo "  [OK]   $f (mermaid 블록 ${n}개 렌더링 성공)"
      else
        echo "  [FAIL] $f"
        sed 's/^/         /' "$TMP/err.log"
        RENDER_RC=1
      fi
    fi
  done
  rm -rf "$TMP"
fi

echo
if [ "$STATIC_RC" -eq 0 ] && [ "$RENDER_RC" -eq 0 ]; then
  echo "=> 전체 통과 ✅"
  exit 0
else
  echo "=> 실패 있음 ❌ (정적: $STATIC_RC, 렌더링: $RENDER_RC)"
  exit 1
fi
