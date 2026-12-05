"""包级别契约测试：公开 API 白名单与版本号一致性。

覆盖点：
* ``honet.__all__`` 中的每个名字都能实际导入；
* ``honet.__version__`` 与 ``pyproject.toml`` 的 ``[project].version`` 一致，
  避免发布时出现“元数据版本与运行期版本不符”。

运行方式：``uv run pytest``。
"""

from __future__ import annotations

import importlib
import re
import subprocess
import sys
import tomllib
from importlib.metadata import version as metadata_version
from pathlib import Path
from types import ModuleType

import pytest

import honet

#: 十个分析子包（与 ``tools/_make_api.py`` / ``tools/_check_llms.py`` 保持一致）。
_SUBPACKAGES: tuple[str, ...] = (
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

#: 旧库遗留、但**从未随发行版发布**的名字：在首次公开发行前已移除。
#: 保留断言，防止以后误把它们加回 ``__all__`` 或实现模块。
_REMOVED_LEGACY_NAMES: tuple[tuple[str, str], ...] = (
    ("contagion", "_parse_strategy"),
    ("plot", "draw_sis_conmmunity"),
)


def _pyproject_path() -> Path:
    """定位仓库根目录下的 pyproject.toml（测试从仓库根运行时 cwd 即根目录）。"""
    return Path(__file__).resolve().parents[1] / "pyproject.toml"


class TestPublicApi:
    """__all__ 与实际导出对象的一致性。"""

    def test_all_names_importable(self) -> None:
        """__all__ 中的名字必须真实存在于模块命名空间。"""
        missing = [name for name in honet.__all__ if not hasattr(honet, name)]
        assert missing == []

    def test_expected_symbols(self) -> None:
        """核心公开符号齐全，防止误删导出。"""
        expected = {
            "Hyperedge",
            "Hypergraph",
            "Node",
            "clique_projection",
            "degree_sequence",
            "incidence_matrix",
        }
        assert expected <= set(honet.__all__)

    def test_star_import(self) -> None:
        """``from honet import *`` 只导入 __all__ 白名单内的名字。"""
        namespace: dict[str, object] = {}
        exec("from honet import *", namespace)  # noqa: S102 - 测试专用
        exported = set(namespace) - {"__builtins__"}
        assert exported == set(honet.__all__)


class TestSubpackageContracts:
    """分析子包 ``__all__`` 的契约：只收公开的、可调用的真实实现。

    子包用 PEP 562 惰性导出，``__all__`` 就是对外承诺。三条底线：

    * 不带下划线开头的名字，私有符号不混进 ``import *``；
    * 每个名字取值可调用，且不是同名实现模块（惰性遮蔽会让函数变成 module）；
    * 从未发布过的旧库遗留名已移除，不会悄悄回到公开面。
    """

    @pytest.mark.parametrize("subpackage", _SUBPACKAGES)
    def test_all_has_no_private_names(self, subpackage: str) -> None:
        """``__all__`` 不得包含下划线开头的名字。"""
        module = importlib.import_module(f"honet.{subpackage}")
        private = [name for name in module.__all__ if name.startswith("_")]
        assert private == []

    def test_all_names_are_callable_and_not_shadowed(self) -> None:
        """每个导出取值必须可调用，且不能是被同名模块遮蔽的 module 对象。

        子包的实现模块有时与公开函数同名（``honet/contagion/hon_sis.py``），
        import 子模块会把包属性写成模块对象；这里逐项验证访问层面已经还原。
        """
        broken = []
        for subpackage in _SUBPACKAGES:
            module = importlib.import_module(f"honet.{subpackage}")
            for name in module.__all__:
                value = getattr(module, name)
                if isinstance(value, ModuleType):
                    broken.append(f"{subpackage}.{name} 被同名模块遮蔽")
                elif not callable(value):
                    broken.append(f"{subpackage}.{name} 不可调用：{type(value).__name__}")
        assert broken == []

    @pytest.mark.parametrize("subpackage", _SUBPACKAGES)
    def test_star_import_matches_all(self, subpackage: str) -> None:
        """``import *`` 带出的名字恰好等于 ``__all__``，不多也不少。"""
        module = importlib.import_module(f"honet.{subpackage}")

        namespace: dict[str, object] = {}
        exec(f"from honet.{subpackage} import *", namespace)  # noqa: S102 - 测试专用

        assert set(namespace) - {"__builtins__"} == set(module.__all__)

    @pytest.mark.parametrize(("subpackage", "name"), _REMOVED_LEGACY_NAMES)
    def test_removed_legacy_name_is_gone(self, subpackage: str, name: str) -> None:
        """从未公开发布过的旧名不可访问，也不会被重新加进 ``__all__``。"""
        module = importlib.import_module(f"honet.{subpackage}")

        assert name not in module.__all__
        assert not hasattr(module, name)


class TestVersionConsistency:
    """版本号单一来源校验：pyproject.toml → 分发包元数据 → ``honet.__version__``。"""

    def test_version_matches_pyproject(self) -> None:
        """运行期版本号与 pyproject.toml 的 version 完全一致（证明只有一处真源）。"""
        with _pyproject_path().open("rb") as fh:
            data = tomllib.load(fh)
        assert honet.__version__ == data["project"]["version"]

    def test_version_matches_installed_metadata(self) -> None:
        """``__version__`` 来自 importlib.metadata，二者必须相等。"""
        assert honet.__version__ == metadata_version("honet")

    def test_version_is_pep440(self) -> None:
        """版本号必须是 PEP 440 的常规形式，覆盖 stable / rc / dev 三类。

        允许的形式：``X.Y.Z``、``X.Y.ZrcN``、``X.Y.ZaN``、``X.Y.Z.devN``、
        ``X.Y.ZrcN.devM`` 等组合。
        """
        pattern = re.compile(r"^\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?(?:\.post\d+)?(?:\.dev\d+)?$")
        assert pattern.match(honet.__version__), f"非 PEP 440 版本号：{honet.__version__}"


class TestAiDocs:
    """AI 使用说明（``llms.txt``）与真实导出的契约。

    文档落后于 ``__all__`` 时，LLM / 编码代理会照着过期清单生成调用不存在的
    API；这里直接复用 `tools/_check_llms.py`，让漂移在本地 `pytest` 就暴露。
    """

    def test_llms_txt_covers_all_exports(self) -> None:
        """每个分析子包的 ``__all__`` 都要在 llms.txt 中按名出现。"""
        script = _pyproject_path().parent / "tools" / "_check_llms.py"
        completed = subprocess.run(
            [sys.executable, str(script)],
            capture_output=True,
            text=True,
            cwd=str(_pyproject_path().parent),
            check=False,
        )
        assert completed.returncode == 0, completed.stdout + completed.stderr


class TestTestEnvironment:
    """测试环境自检：缺可选依赖时给出可直接执行的修复命令。

    ``dev`` 组只含 pytest / ruff / pandas，而测试文件顶层会 import hypernetx 与
    matplotlib；缺包时 pytest 只会抛一串收集错误，很难看出该装什么。这里把
    问题收敛成一条带命令的失败信息。
    """

    @pytest.mark.parametrize("module", ["hypernetx", "matplotlib"])
    def test_optional_test_dependency_installed(self, module: str) -> None:
        """测试所需的分析层 / 绘图依赖必须可用。"""
        try:
            importlib.import_module(module)
        except ImportError:
            pytest.fail(
                f"测试依赖 {module!r} 未安装。请在仓库根目录执行：uv sync --group dev --extra all"
            )
