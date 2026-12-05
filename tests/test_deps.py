"""可选依赖入口 ``honet._deps`` 的单元测试。

覆盖点：
* ``require(module)`` 返回模块本身；``require(module, attr=...)`` 返回属性；
* 缺包分支抛出 ``ImportError``，消息里必须带模块名、``honet[<extra>]`` 与
  可直接执行的安装命令（这条提示是用户唯一能看到的修复线索）；
* ``analysis`` 走 `_HINT` 常量，其它 extra 走各自的 ``honet[viz]`` 等提示；
* ``has()`` 的 True / False 两条路径，且不抛异常。

缺包通过 ``monkeypatch`` 替换 ``importlib.import_module`` 模拟，**不卸载真实依赖**，
因此本文件在任何环境下都能运行（不会因为“这台机器恰好装了 matplotlib”而跳过）。
"""

from __future__ import annotations

import importlib
import math

import pytest

from honet import _deps


def _fail_import(module: str, *args: object, **kwargs: object) -> object:
    """替身：任何 import 都以 ``ImportError`` 失败。"""
    raise ImportError(f"No module named {module!r}")


class TestRequire:
    """``require`` 的成功路径与缺包提示。"""

    def test_returns_module_itself(self) -> None:
        """不传 ``attr`` 时返回模块对象。"""
        assert _deps.require("math") is math

    def test_returns_attribute_when_requested(self) -> None:
        """传 ``attr`` 时返回模块里的同名属性（而不是模块）。"""
        assert _deps.require("math", attr="sqrt") is math.sqrt

    def test_missing_attribute_raises_attribute_error(self) -> None:
        """模块存在但属性不存在时报 ``AttributeError``，不要伪装成缺包。"""
        with pytest.raises(AttributeError):
            _deps.require("math", attr="no_such_attribute")

    def test_missing_module_hints_analysis_extra(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """缺包时消息包含模块名、``honet[analysis]`` 与 pip 安装命令。"""
        monkeypatch.setattr(importlib, "import_module", _fail_import)

        with pytest.raises(ImportError) as excinfo:
            _deps.require("hypernetx")

        message = str(excinfo.value)
        assert "hypernetx" in message
        assert "honet[analysis]" in message
        assert 'pip install "honet[analysis]"' in message
        assert "uv add" in message
        # 原始 ImportError 被链式保留，便于排查底层原因
        assert isinstance(excinfo.value.__cause__, ImportError)

    def test_missing_module_hints_given_extra(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """``extra="viz"`` 时提示指向 ``honet[viz]``，不能仍写 ``analysis``。"""
        monkeypatch.setattr(importlib, "import_module", _fail_import)

        with pytest.raises(ImportError) as excinfo:
            _deps.require("matplotlib", extra="viz")

        message = str(excinfo.value)
        assert "matplotlib" in message
        assert "honet[viz]" in message
        assert 'pip install "honet[viz]"' in message
        assert "honet[analysis]" not in message

    def test_missing_module_with_attr_still_hints_extra(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """带 ``attr`` 的调用在缺包时同样给出安装提示（不吞掉 extra 信息）。"""
        monkeypatch.setattr(importlib, "import_module", _fail_import)

        with pytest.raises(ImportError) as excinfo:
            _deps.require("HAT", extra="hat", attr="Hypergraph")

        assert "honet[hat]" in str(excinfo.value)


class TestHas:
    """``has`` 的探测行为：只判断可用性，不抛异常。"""

    def test_returns_true_for_installed_module(self) -> None:
        """标准库模块一定可用。"""
        assert _deps.has("math") is True

    def test_returns_false_for_missing_module(self) -> None:
        """不存在的模块返回 False，且不抛 ``ModuleNotFoundError``。"""
        assert _deps.has("honet_nonexistent_optional_dependency") is False

    @pytest.mark.parametrize("name", ["hypernetx", "matplotlib"])
    def test_matches_installed_state(self, name: str) -> None:
        """结果必须与 ``importlib.util.find_spec`` 一致，不能写死常量。"""
        assert _deps.has(name) is (importlib.util.find_spec(name) is not None)
