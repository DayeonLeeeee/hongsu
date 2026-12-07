# Fonts

## Sources and licenses
- Pretendard 1.3.9 (Regular, Medium, Bold, ExtraBold; `web/static/woff2-subset/*.subset.woff2` copied as is). SIL OFL 1.1; license text in `Pretendard-LICENSE.txt`.
- Tuktakpotato (뚝딱감자체), (c) 2026 guidang. Usage permission confirmed by the project owner (준원).

## Tuktakpotato subset
Glyphs: KS X 1001 2,350 Hangul syllables (python `euc-kr` codec, lead bytes 0xB0-0xC8, trail 0xA1-0xFE), ASCII printable 0x20-0x7E, and the strings
"역함수, 판서 시작", "깔끔하게 통과!", "다시 시도해볼까요?", "다시 써 줘!", "수고하셨습니다", "문항", "번".

Regenerate (system python3 with fontTools + brotli): write the glyph text to a file, then

    python3 -m fontTools.subset ~/Downloads/뚝딱감자체.ttf --text-file=<glyphs.txt> --flavor=woff2 --layout-features='*' --output-file=hongsu/static/fonts/Tuktakpotato.subset.woff2

## Serving
Flask serves `hongsu/static/` at `/static/` by default, so these files are available at `/static/fonts/<file>` with no server code change.
