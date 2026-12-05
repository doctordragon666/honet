"""校验 AI 使用说明与文档中的导出清单是否跟得上 ``__all__``。

为什么需要这个脚本：``llms.txt`` 与架构文档里都有一份“分析层能力表”，它们一旦
落后于 ``__all__``，LLM / 编码代理就会照着一份过时清单“臆造”或漏掉 API。本脚本
把“文档是否覆盖真实导出”变成一条可执行的检查：

1. 读取 `honet.<子包>.__all__`（运行期事实，不是手写清单）；
2. ``llms.txt``：抽取全部标识符 token（按非标识符字符切分），任一导出名未出现即缺失；
   同时检查 4 组 extras（`analysis` / `viz` / `excel` / `hat`）都被提及；
3. 文档表：`docs/api/analysis.md` 与 `docs/development/architecture.md` 的
   “导出数”列必须与 `len(__all__)` 一致。

只读 ``__all__``、不 `getattr` 任何符号，因此不需要安装分析层可选依赖。

用法::

    uv run python tools/_check_llms.py
"""

from __future__ import annotations

import importlib
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
TARGET = ROOT / "llms.txt"

#: 与 ``tools/_make_api.py`` 保持一致的子包清单。
SUBPACKAGES: tuple[str, ...] = (
    "io",
    "convert",
    "build",
    "metrics",
    "community",
    "contagion",
    "attack",
    "control",
    "plot",
    "export",
)

#: 必须被提及的 extras 组。
EXTRAS: tuple[str, ...] = ("analysis", "viz", "excel", "hat")

#: 手写“导出数”表格的文档：表里的数字必须等于 ``__all__`` 长度。
COUNT_DOCS: tuple[str, ...] = (
    "docs/api/analysis.md",
    "docs/development/architecture.md",
)

#: 标识符切分：足够覆盖 Python 名字，且不会把 ``honet[analysis]`` 里的 extra 切碎。
_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

#: 形如 ``| `metrics` | 结点 / 超边 / 全局指标 | 16 | `analysis` |`` 的一行。
_COUNT_ROW = re.compile(r"^\|\s*`(?P<pkg>[a-z]+)`\s*\|[^|]*\|\s*(?P<count>\d+)\s*\|", re.M)


def _tokens(text: str) -> set[str]:
    return set(_TOKEN.findall(text))


def _count_mismatches(relative: str, counts: dict[str, int]) -> list[str]:
    """比较某份文档表格里的导出数与真实长度。"""
    path = ROOT / relative
    if not path.exists():
        return [f"{relative}: 文件不存在"]

    table = path.read_text(encoding="utf-8")
    found = {m.group("pkg"): int(m.group("count")) for m in _COUNT_ROW.finditer(table)}
    return [
        f"{relative}: `{subpackage}` 写 {found[subpackage]}，实际 {counts[subpackage]}"
        for subpackage in SUBPACKAGES
        if found.get(subpackage) != counts[subpackage]
    ]


def main() -> int:
    if not TARGET.exists():
        print(f"缺少 {TARGET.relative_to(ROOT)}", file=sys.stderr)
        return 1

    names: dict[str, list[str]] = {}
    for subpackage in SUBPACKAGES:
        names[subpackage] = list(importlib.import_module(f"honet.{subpackage}").__all__)
    counts = {subpackage: len(value) for subpackage, value in names.items()}

    text = TARGET.read_text(encoding="utf-8")
    tokens = _tokens(text)

    missing = {
        subpackage: [name for name in exported if name not in tokens]
        for subpackage, exported in names.items()
    }
    missing = {subpackage: absent for subpackage, absent in missing.items() if absent}
    absent_extras = [extra for extra in EXTRAS if f"honet[{extra}]" not in text]

    problems = [
        f"honet.{subpackage}: llms.txt 缺少 {', '.join(absent)}"
        for subpackage, absent in missing.items()
    ]
    problems += [f"llms.txt 未提及 extras：honet[{extra}]" for extra in absent_extras]
    for relative in COUNT_DOCS:
        problems += _count_mismatches(relative, counts)

    if problems:
        for line in problems:
            print(line, file=sys.stderr)
        print(
            "请补齐 llms.txt 的分析层导出清单，并重跑 `uv run python tools/_make_api.py` "
            "同步导出数（architecture.md 的表格需手工同步）。",
            file=sys.stderr,
        )
        return 1

    total = sum(counts.values())
    print(f"llms.txt 覆盖 {len(SUBPACKAGES)} 个子包 / {total} 个导出，extras 与导出数表格一致。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
