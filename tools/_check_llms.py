"""校验 ``llms.txt`` 是否覆盖全部分析子包的公开导出。

为什么需要这个脚本：``llms.txt`` 是给 LLM / 编码代理的使用说明，它一旦落后于
``__all__``，模型就会照着一份过时清单“臆造”或漏掉 API。本脚本把“文档是否覆盖
真实导出”变成一条可执行的检查：

1. 读取 `honet.<子包>.__all__`（运行期事实，不是手写清单）；
2. 从 `llms.txt` 抽取全部标识符 token（按非标识符字符切分）；
3. 任一导出名未出现在文本中即视为缺失，退出码为 1；
4. 同时检查 4 组 extras（`analysis` / `viz` / `excel` / `hat`）都被提及。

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

#: 标识符切分：足够覆盖 Python 名字，且不会把 ``honet[analysis]`` 里的 extra 切碎。
_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _tokens(text: str) -> set[str]:
    return set(_TOKEN.findall(text))


def main() -> int:
    if not TARGET.exists():
        print(f"缺少 {TARGET.relative_to(ROOT)}", file=sys.stderr)
        return 1

    text = TARGET.read_text(encoding="utf-8")
    tokens = _tokens(text)

    missing: dict[str, list[str]] = {}
    checked = 0
    for subpackage in SUBPACKAGES:
        module = importlib.import_module(f"honet.{subpackage}")
        names = list(module.__all__)
        checked += len(names)
        absent = [name for name in names if name not in tokens]
        if absent:
            missing[subpackage] = absent

    absent_extras = [extra for extra in EXTRAS if f"honet[{extra}]" not in text]

    if missing or absent_extras:
        for subpackage, names in missing.items():
            print(f"honet.{subpackage}: llms.txt 缺少 {', '.join(names)}", file=sys.stderr)
        for extra in absent_extras:
            print(f"llms.txt 未提及 extras：honet[{extra}]", file=sys.stderr)
        print("请在 llms.txt 的「分析层导出清单」中补齐后再提交。", file=sys.stderr)
        return 1

    print(f"llms.txt 覆盖 {len(SUBPACKAGES)} 个子包 / {checked} 个导出，extras 齐全。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
