# Claude Code Spinner

> [!WARNING]
> **작업 중 (Work in Progress)**
> 현재 렌더링 이슈를 수정 중입니다. 일부 환경에서 스피너가 올바르게 표시되지 않을 수 있습니다.

Claude Code 작업 중 터미널에 레트로 ASCII 스피너를 렌더링합니다.

`/dev/tty`(Unix) / `CON`(Windows)에 직접 ANSI escape sequence를 쓰는 방식이므로 Claude Code의 Ink 렌더링 파이프라인과 독립적으로 동작합니다. Ink가 자체 영역을 다시 그릴 때 해당 영역은 자연스럽게 덮어씌워지므로 간섭이 발생하지 않습니다.

Windows, Linux, macOS 지원. Python 3.8+.

## 동작 원리

1. **Hook** — `UserPromptSubmit` 이벤트에서 overlay 데몬을 fork하여 백그라운드 실행
2. **Overlay 데몬** — `/dev/tty`를 열고, 터미널 크기를 감지하여 NxM 스피너를 지정 위치에 프레임 단위로 렌더링
3. **Hook** — `Stop`/`SessionEnd` 이벤트에서 데몬에 SIGTERM을 보내 clean exit (영역 클리어 후 종료)

SIGWINCH 수신 시 터미널 크기를 재측정하고, `auto` 모드에서는 스피너를 동적으로 리사이징합니다.

## 스피너 카탈로그

```
python3 claude_code_spinner.py list
```

| 크기 | 바리에이션 |
|------|-----------|
| 1x1 | `line` `dot_braille` `quarter` `circle` `star` `moon` `arrow` `toggle` |
| 1xN | `crt_bar` `bounce` `pulse` `wave` `fill` `snake` `dot_trail` `meter` `equalizer_1l` |
| 3x3 | `clock` `orbit` `scan_v` `radar` `diamond` `rotate_box` |
| 5x3 | `monitor` `equalizer` `waveform` `cassette` `terminal` |
| 7x5 | `retro_tv` `globe` `crt_boot` `matrix` |
| 9x3 | `scope` `tape` |
| 11x5 | `oscilloscope` `big_radar` |
| 13x7 | `mainframe` |

## 테마 (자동 크기 선택)

`"spinner": "auto"` 설정 시 터미널 크기에 맞춰 테마 내에서 가장 큰 스피너를 자동 선택합니다.

| 테마 | 프로그레션 |
|------|-----------|
| `retro` | line → crt_bar → monitor → crt_boot → mainframe |
| `digital` | dot_braille → pulse → orbit → scope → oscilloscope |
| `minimal` | circle → bounce → clock → terminal |
| `wave` | star → wave → equalizer → scope → oscilloscope |
| `matrix` | dot_braille → dot_trail → scan_v → matrix |
| `radar` | arrow → meter → radar → big_radar |

## 설치

```bash
# Unix
python3 install.py

# Windows PowerShell
.\install.ps1
```

설치 후 Claude Code 재시작.

## 설정

`~/.claude/claude-code-spinner/config.json`:

```json
{
  "spinner": "auto",
  "theme": "retro",
  "position": "top-right",
  "margin_row": 1,
  "margin_col": 2,
  "max_width_ratio": 0.25,
  "max_height_ratio": 0.33,
  "color": "1;36"
}
```

### spinner

스피너 이름을 직접 지정하거나 `"auto"`로 테마 기반 자동 선택.

### position

`"top-right"`, `"top-left"`, `"bottom-right"`, `"bottom-left"` 또는 `{"row": N, "col": M}` (1-indexed 절대좌표).

### max_width_ratio / max_height_ratio

`auto` 모드에서 터미널 크기 대비 스피너가 차지할 수 있는 최대 비율. 터미널이 80x24라면 `0.25`는 가로 20자, `0.33`은 세로 8행까지.

### color

ANSI 색상 코드. `"1;36"` = bold cyan, `"1;32"` = bold green, `"38;5;214"` = orange 등.

### statusline

`"enabled": true`로 설정하면 overlay와 별도로 statusLine 렌더러도 활성화합니다. statusLine은 1행짜리 인라인 스피너를 Claude Code 하단 상태줄에 표시합니다.
