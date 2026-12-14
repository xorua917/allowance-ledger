"""Render the committed benchmark report as SVG. Run with python -m benchmarks.charts."""

from __future__ import annotations

import json
from math import ceil, floor, log10
from pathlib import Path
from xml.sax.saxutils import escape


RESULTS = Path(__file__).with_name("results-100k.json")
CHARTS = RESULTS.parent.parent / "assets" / "charts"
WIDTH = 576
LEFT, RIGHT = 30, 546
MIB = 1024 ** 2
OPERATIONS = (
    ("list_latest_20", "최신 거래 20건", "read"),
    ("latest_month_summary", "최근 한 달 요약", "read"),
    ("full_tag_search", "전체 태그 검색", "read"),
    ("update_oldest", "가장 오래된 거래 수정", "write"),
    ("import_fresh_csv", "CSV 가져오기", "write"),
)


def text(x: int | float, y: int, value: str, style: str, *, anchor: str = "start") -> str:
    return f'<text x="{x:g}" y="{y}" class="{style}" text-anchor="{anchor}">{escape(value)}</text>'


def line(x1: int | float, y1: int, x2: int | float, y2: int, style: str) -> str:
    return f'<line x1="{x1:.3f}" y1="{y1}" x2="{x2:.3f}" y2="{y2}" class="{style}"/>'


def figure(title: str, description: str, height: int, body: list[str]) -> str:
    elements = "\n  ".join(body)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" role="img" aria-labelledby="title description">
  <title id="title">{escape(title)}</title>
  <desc id="description">{escape(description)}</desc>
  <style>
    text {{ fill: #153B36; font: 20px system-ui, 'Segoe UI', 'Noto Sans CJK KR', sans-serif; }}
    .title {{ font-size: 29px; font-weight: 700; }}
    .meta {{ fill: #4D6762; font-size: 17px; }}
    .number, .tick, .key {{ font-family: ui-monospace, 'Cascadia Mono', Consolas, monospace; }}
    .number {{ font-size: 19px; font-weight: 650; }}
    .tick {{ fill: #4D6762; font-size: 16px; }}
    .key {{ font-size: 36px; font-weight: 700; }}
    .rule {{ stroke: #DCE3DC; }}
    .tick-mark {{ stroke: #5F7672; }}
    .read {{ fill: #0D796E; }}
    .write {{ fill: #B9544B; }}
    .stream-mark {{ stroke: #0D796E; stroke-width: 2; }}
  </style>
  <rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="12" fill="#F8F6F0" stroke="#CDD9D1"/>
  {elements}
</svg>
"""


def operation_chart(report: dict) -> str:
    title = "거래 처리 시간"
    rows = report["fixture"]["rows"]
    timings = [
        (label, report["timings"][key]["median_ms"], color)
        for key, label, color in OPERATIONS
    ]
    lower = floor(log10(min(value for _, value, _ in timings)))
    upper = max(lower + 1, ceil(log10(max(value for _, value, _ in timings))))

    def position(value: float) -> float:
        return LEFT + (RIGHT - LEFT) * (log10(value) - lower) / (upper - lower)

    body = [
        text(LEFT, 47, title, "title"),
        text(LEFT, 77, f"가상 거래 {rows:,}건 · 중앙값 · 로그 눈금 (ms)", "meta"),
    ]
    for index, (label, value, color) in enumerate(timings):
        y = 112 + index * 44
        track = y + 16
        body.extend([
            text(LEFT, y, label, "label"),
            text(RIGHT, y, f"{value:,.2f} ms", "number", anchor="end"),
            line(LEFT, track, RIGHT, track, "rule"),
            f'<circle cx="{position(value):.3f}" cy="{track}" r="5.5" class="{color}"/>',
        ])
    for exponent in range(lower, upper + 1):
        value = 10 ** exponent
        x = position(value)
        body.append(line(x, 320, x, 326, "tick-mark"))
        anchor = "start" if exponent == lower else "end" if exponent == upper else "middle"
        body.append(text(x, 348, f"{value:,}", "tick", anchor=anchor))
    footer = f'{report["system"]} · Python {report["python"]} · {report["repeat"]}회 측정'
    body.append(text(LEFT, 377, footer, "meta"))
    description = "로그 눈금의 중앙값. " + ", ".join(
        f"{label} {value:,.2f} ms" for label, value, _ in timings
    )
    return figure(title, description, 399, body)


def memory_chart(report: dict) -> str:
    title = "Python 메모리 피크"
    memory = report["peak_python_bytes"]
    stream = memory["stream_all"] / MIB
    materialized = memory["materialize_all"] / MIB
    ceiling = max(10, 10 * ceil(max(stream, materialized) / 10))

    def length(value: float) -> float:
        return (RIGHT - LEFT) * value / ceiling

    rows = report["fixture"]["rows"]
    body = [
        text(LEFT, 47, title, "title"),
        text(LEFT, 77, f"거래 {rows:,}건 전체 순회 · tracemalloc · MiB", "meta"),
        text(LEFT, 114, "한 건씩 소비", "label"),
        text(RIGHT, 114, f"{stream:.3f} MiB", "number", anchor="end"),
        line(LEFT, 132, RIGHT, 132, "rule"),
        line(LEFT + length(stream), 125, LEFT + length(stream), 139, "stream-mark"),
        text(LEFT, 170, "리스트에 전체 적재", "label"),
        text(RIGHT, 170, f"{materialized:.2f} MiB", "number", anchor="end"),
        line(LEFT, 188, RIGHT, 188, "rule"),
        f'<rect x="{LEFT}" y="183" width="{length(materialized):.3f}" height="10" class="write"/>',
    ]
    for part in range(6):
        value = ceiling * part / 5
        x = LEFT + length(value)
        body.append(line(x, 211, x, 218, "tick-mark"))
        anchor = "start" if part == 0 else "end" if part == 5 else "middle"
        body.append(text(x, 241, f"{value:g}", "tick", anchor=anchor))
    return figure(title, f"한 건씩 소비 {stream:.3f} MiB, 리스트에 전체 적재 {materialized:.2f} MiB.", 261, body)


def prototype_chart(report: dict) -> str:
    title = "SQLite 태그 색인 시제품"
    timing = report["timings"]["index_tag_search"]
    index = report["index_prototype"]
    lookup = f'{timing["median_ms"]:.3f} ms'
    build = f'{index["build_ms"]:,.3f} ms'
    size = f'{index["bytes"] / MIB:.2f} MiB'
    hits = report["fixture"]["tag_hits"]
    body = [
        text(LEFT, 47, title, "title"),
        text(LEFT, 78, f"구축된 색인에서 ID {hits:,}개 조회", "meta"),
        text(LEFT, 131, lookup, "key"),
        text(RIGHT, 128, "회당 중앙값", "meta", anchor="end"),
        line(LEFT, 151, RIGHT, 151, "rule"),
        text(LEFT, 182, "초기 구축", "label"),
        text(LEFT, 214, build, "number"),
        text(314, 182, "색인 파일", "label"),
        text(314, 214, size, "number"),
        text(LEFT, 248, f'샘플당 {timing["calls_per_sample"]:,}회 실행 · {report["repeat"]}개 샘플', "meta"),
    ]
    return figure(title, f"구축 후 조회 {lookup}, 초기 구축 {build}, 색인 파일 {size}.", 270, body)


def main() -> None:
    report = json.loads(RESULTS.read_text(encoding="utf-8"))
    charts = (
        ("operation-times.svg", operation_chart(report)),
        ("python-memory.svg", memory_chart(report)),
        ("sqlite-prototype.svg", prototype_chart(report)),
    )
    CHARTS.mkdir(parents=True, exist_ok=True)
    for name, svg in charts:
        (CHARTS / name).write_text(svg, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
