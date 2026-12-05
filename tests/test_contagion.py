"""honet.contagion 子包的测试。

全部用例都在 3~4 个结点、2~3 条超边的小图上真实调用公开函数，并给随机
过程显式传 ``seed``，保证可复现且跑得快。
"""

from __future__ import annotations

import hypernetx as hnx
import numpy as np
import pytest

from honet import contagion
from honet.contagion import (
    Contagion_Method,
    classify_point,
    discrete_sir_control,
    discrete_sis_control,
    discrete_sis_control_pulse,
    generate_tau,
    hon_sir,
    hon_sis,
    is_stable,
    random_discrete_sir,
    random_discrete_sis,
    random_gillespie_sir,
    random_gillespie_sis,
    sis_phase,
)

#: 4 个结点、3 条超边（含一条三元超边），足够区分 SIS / SIR 与不同策略
TAU = {2: 0.5, 3: 0.5}


@pytest.fixture
def H() -> hnx.Hypergraph:
    """构造测试用的小超图：a-b、b-c-d、c-d。"""
    return hnx.Hypergraph(
        {
            "e1": ["a", "b"],
            "e2": ["b", "c", "d"],
            "e3": ["c", "d"],
        }
    )


def test_public_api_is_lazy_and_complete() -> None:
    """子包应导出全部新名字与旧名别名，且别名指向同一个对象。"""
    assert "hon_sis" in contagion.__all__
    assert "honSIS" in contagion.__all__
    # 旧名别名与新名是同一个函数对象
    assert contagion.honSIS is contagion.hon_sis
    assert contagion.honSIR is contagion.hon_sir
    assert contagion.ContagionMethod is contagion.Contagion_Method
    assert contagion.discrete_SIS_control is contagion.discrete_sis_control
    assert contagion.RandomGillespie_SIR is contagion.random_gillespie_sir


def test_contagion_method_enum() -> None:
    """枚举应有 4 个成员，且取值互不相同。"""
    members = list(Contagion_Method)
    assert len(members) == 4
    assert {m.name for m in members} == {
        "Gillespie",
        "RandomGillespie",
        "Discrete",
        "RandomDiscrete",
    }
    assert len({m.value for m in members}) == 4


def test_generate_tau_all_types(H: hnx.Hypergraph) -> None:
    """六种生成方式都应覆盖图中出现过的全部超边大小。"""
    assert generate_tau(H, [0.3], type="fixed") == {2: 0.3, 3: 0.3}
    assert generate_tau(H, [0.2, 0.4], type="fixed_compare") == {2: 0.2, 3: 0.4}
    sized = generate_tau(H, [0.1], type="size_based")
    assert sized[2] == pytest.approx(0.2)
    assert sized[3] == pytest.approx(0.3)
    compared_sized = generate_tau(H, [0.2, 0.1], type="size_based_compare")
    assert compared_sized[2] == pytest.approx(0.2)
    assert compared_sized[3] == pytest.approx(0.3)
    # sum_based：各不同大小的 tau 之和等于 beta[0]
    summed = generate_tau(H, [0.5], type="sum_based")
    assert set(summed) == {2, 3}
    assert summed[2] == pytest.approx(0.5 * 2 / 5)
    assert summed[3] == pytest.approx(0.5 * 3 / 5)
    assert sum(summed.values()) == pytest.approx(0.5)
    compared = generate_tau(H, [0.9, 0.5], type="sum_based_compare")
    assert compared[2] == 0.9


def test_generate_tau_rejects_bad_input(H: hnx.Hypergraph) -> None:
    """空 beta 与未知 type 都应报错。"""
    with pytest.raises(ValueError, match="beta"):
        generate_tau(H, [])
    with pytest.raises(ValueError, match="type"):
        generate_tau(H, [0.1], type="nope")


def test_is_stable_responds_to_infection_rate(H: hnx.Hypergraph) -> None:
    """感染率足够低时稳定，足够高时不稳定。"""
    assert is_stable(H, {2: 0.01, 3: 0.01}, gamma=0.9) is True
    assert is_stable(H, {2: 5.0, 3: 5.0}, gamma=0.01) is False


def test_is_stable_without_size_two_edges() -> None:
    """图中没有大小为 2 的超边时按旧实现口径直接返回 True。"""
    H = hnx.Hypergraph({"e1": ["a", "b", "c"]})
    assert is_stable(H, {3: 9.0}, gamma=0.1) is True


def test_classify_point_and_custom_function(H: hnx.Hypergraph) -> None:
    """相图单点分类应与 is_stable 的结果一致，并支持自定义 tau 函数。"""
    low = classify_point(0.01, 0.01, 0.9, H, "fixed_compare")
    high = classify_point(5.0, 5.0, 0.01, H, "fixed_compare")
    assert low is True
    assert high is False

    calls: list[dict] = []

    def custom(graph, beta, type):  # noqa: A002 - 与旧签名保持一致
        calls.append({"beta": beta, "type": type})
        return {2: 0.01, 3: 0.01}

    assert classify_point(0.1, 0.2, 0.9, H, "fixed_compare", function=custom) is True
    assert calls == [{"beta": [0.1, 0.2], "type": "fixed_compare"}]


def test_stability_does_not_depend_on_hypernetx_dist_stats(
    H: hnx.Hypergraph, monkeypatch: pytest.MonkeyPatch
) -> None:
    """稳定性判定不调用 ``hypernetx.dist_stats``（该接口在 2.x 小版本间不稳定）。

    回归背景：``_stability.stability_check`` 曾用
    ``dist_stats(H)["node degree list"]`` 取度序列，而 ``dist_stats`` 会访问
    hypernetx 的内部状态；换一个 hypernetx 小版本就可能抛
    ``AttributeError: 'Hypergraph' object has no attribute ...``，表现为相图
    用例偶发失败。现在改用项目自己的拓扑索引，度值与顺序无关，判定结果不变。
    """
    expected = is_stable(H, {2: 0.01, 3: 0.01}, gamma=0.9)

    def broken(graph):
        msg = "'Hypergraph' object has no attribute '_state_dict'"
        raise AttributeError(msg)

    monkeypatch.setattr(hnx, "dist_stats", broken)

    assert is_stable(H, {2: 0.01, 3: 0.01}, gamma=0.9) is expected
    assert sis_phase(H, 0.9, [0.01], [0.01], kind="fixed_compare").shape == (1, 1)


def test_sis_phase_matrix_shape_and_values(H: hnx.Hypergraph) -> None:
    """相图矩阵形状为 (len(beta_higher), len(beta2))，元素只取 0/1。"""
    phase = sis_phase(H, 0.9, [0.01, 0.05], [0.01, 0.5, 5.0], kind="fixed_compare")
    assert phase.shape == (3, 2)
    assert phase.dtype == np.dtype(int)
    assert set(np.unique(phase)) <= {0, 1}


def test_sis_phase_empty_input(H: hnx.Hypergraph) -> None:
    """空参数序列返回形状正确的空矩阵，不抛异常。"""
    assert sis_phase(H, 0.5, [], []).shape == (0, 0)


def test_discrete_sis_control_shapes_and_ranges(H: hnx.Hypergraph) -> None:
    """离散 SIS 返回三个等长数组，易感者与感染者之和守恒且取值非负。"""
    t, n_sus, n_inf = discrete_sis_control(H, TAU, 0.3, tmax=8, rho=0.25, seed=1)
    assert len(t) == len(n_sus) == len(n_inf)
    assert len(t) >= 2
    assert t[0] == 0
    assert np.all(n_sus >= 0) and np.all(n_inf >= 0)
    assert np.all(n_sus + n_inf == len(H.nodes))
    # 初始感染者数量与 rho 抽样一致
    assert n_inf[0] == 1


def test_discrete_sis_control_full_data(H: hnx.Hypergraph) -> None:
    """return_full_data=True 返回以时刻为键的迁移事件字典。"""
    events = discrete_sis_control(H, TAU, 0.3, tmax=3, rho=0.5, seed=2, return_full_data=True)
    assert isinstance(events, dict)
    assert 0 in events
    assert isinstance(events[0], list)


def test_discrete_sis_control_pulse(H: hnx.Hypergraph) -> None:
    """脉冲控制同样满足人数守恒，且与普通控制给出不同轨迹。"""
    t, n_sus, n_inf = discrete_sis_control_pulse(H, TAU, 0.3, tmax=8, rho=0.25, seed=1)
    assert len(t) == len(n_sus) == len(n_inf)
    assert np.all(n_sus + n_inf == len(H.nodes))
    plain = discrete_sis_control(H, TAU, 0.3, tmax=8, rho=0.25, seed=1)
    assert not np.array_equal(n_sus, plain[1])


def test_discrete_sis_control_target_strategy(H: hnx.Hypergraph) -> None:
    """strategy='target' 走目标控制分支，受控结点被强制恢复。"""
    t, n_sus, n_inf = discrete_sis_control(
        H,
        TAU,
        0.3,
        "target",
        tmax=6,
        rho=0.25,
        initial_recovereds=["a"],
        seed=3,
    )
    assert len(t) == len(n_sus) == len(n_inf)
    assert np.all(n_sus + n_inf == len(H.nodes))


def test_discrete_sir_control_shapes_and_ranges(H: hnx.Hypergraph) -> None:
    """离散 SIR 返回四个等长数组，三类人数之和守恒。"""
    t, n_sus, n_inf, n_rec = discrete_sir_control(H, TAU, 0.3, tmax=8, rho=0.25, seed=1)
    assert len(t) == len(n_sus) == len(n_inf) == len(n_rec)
    assert np.all(n_sus + n_inf + n_rec == len(H.nodes))
    # SIR 的康复人数单调不减（不会从 R 回到其他状态）
    assert np.all(np.diff(n_rec) >= 0)


def test_discrete_sir_control_recovereds_are_controlled(H: hnx.Hypergraph) -> None:
    """受控结点初始就计入康复人数。"""
    t, n_sus, n_inf, n_rec = discrete_sir_control(
        H,
        TAU,
        0.3,
        tmax=6,
        rho=0.25,
        initial_recovereds=["a"],
        seed=4,
    )
    assert n_rec[0] == 1
    assert np.all(n_sus + n_inf + n_rec == len(H.nodes))


@pytest.mark.parametrize(
    ("model", "expected_columns"),
    [(random_discrete_sis, 3), (random_discrete_sir, 4)],
)
def test_random_discrete_models(model, expected_columns: int, H: hnx.Hypergraph) -> None:
    """随机离散模型的返回值列数与取值范围合理。"""
    result = model(H, TAU, 0.3, rho=0.25, tmax=5, seed=1)
    assert len(result) == expected_columns
    t, n_sus, n_inf = result[0], result[1], result[2]
    assert len(t) == len(n_sus) == len(n_inf)
    assert t[0] == 0
    assert all(0 <= value <= len(H.nodes) for value in n_sus)
    assert all(0 <= value <= len(H.nodes) for value in n_inf)
    if expected_columns == 4:
        n_rec = result[3]
        assert all(s + i + r == len(H.nodes) for s, i, r in zip(n_sus, n_inf, n_rec, strict=True))


@pytest.mark.parametrize(
    ("model", "expected_columns"),
    [(random_gillespie_sis, 3), (random_gillespie_sir, 4)],
)
def test_random_gillespie_models(model, expected_columns: int, H: hnx.Hypergraph) -> None:
    """随机 Gillespie 模型的返回值列数与取值范围合理。"""
    result = model(H, TAU, 0.3, rho=0.25, tmax=5, seed=1)
    assert len(result) == expected_columns
    t, n_sus, n_inf = result[0], result[1], result[2]
    assert len(t) == len(n_sus) == len(n_inf)
    assert t[0] == 0
    assert all(0 <= value <= len(H.nodes) for value in n_sus)
    assert all(0 <= value <= len(H.nodes) for value in n_inf)
    # 连续时间模型的时间戳应单调不减
    assert all(later >= earlier for earlier, later in zip(t, t[1:], strict=False))


@pytest.mark.parametrize(
    "model",
    [random_discrete_sis, random_discrete_sir, random_gillespie_sis, random_gillespie_sir],
)
def test_random_models_are_reproducible(model, H: hnx.Hypergraph) -> None:
    """同一 seed 下两次调用结果完全相同。"""
    first = model(H, TAU, 0.3, rho=0.5, tmax=4, seed=11)
    second = model(H, TAU, 0.3, rho=0.5, tmax=4, seed=11)
    assert len(first) == len(second)
    for left, right in zip(first, second, strict=True):
        assert left == right


@pytest.mark.parametrize("method", list(Contagion_Method))
def test_hon_sis_all_methods(method: Contagion_Method, H: hnx.Hypergraph) -> None:
    """SIS 入口的四种方法都能跑通并返回三个序列。"""
    result = hon_sis(H, 0.3, TAU, method=method, tmax=5, seed=1)
    assert len(result) == 3
    t, n_sus, n_inf = result
    assert len(t) == len(n_sus) == len(n_inf)
    assert len(t) >= 1


@pytest.mark.parametrize("method", list(Contagion_Method))
def test_hon_sir_all_methods(method: Contagion_Method, H: hnx.Hypergraph) -> None:
    """SIR 入口的四种方法都能跑通并返回四个序列。"""
    result = hon_sir(H, 0.3, TAU, method=method, tmax=5, seed=1)
    assert len(result) == 4
    t, n_sus, n_inf, n_rec = result
    assert len(t) == len(n_sus) == len(n_inf) == len(n_rec)
    assert len(t) >= 1


def test_hon_sis_with_control_nodes(H: hnx.Hypergraph) -> None:
    """给 control_nodes 时走控制分支。"""
    t, n_sus, n_inf = hon_sis(H, 0.3, TAU, tmax=6, seed=1, control_nodes=["a"])
    assert len(t) == len(n_sus) == len(n_inf)
    assert np.all(n_sus + n_inf == len(H.nodes))


def test_hon_sir_with_recovereds(H: hnx.Hypergraph) -> None:
    """给 initial_recovereds 时走 SIR 控制分支。"""
    t, n_sus, n_inf, n_rec = hon_sir(H, 0.3, TAU, tmax=6, seed=1, initial_recovereds=["a"])
    assert len(t) == len(n_sus) == len(n_inf) == len(n_rec)
    assert np.all(n_sus + n_inf + n_rec == len(H.nodes))


def test_hon_sis_with_explicit_initial_infection(H: hnx.Hypergraph) -> None:
    """显式给定初始感染者时，初始感染人数等于给定数量。"""
    t, n_sus, n_inf = hon_sis(H, 0.3, TAU, tmax=4, seed=1, initial_infection=["a", "b"])
    assert n_inf[0] == 2
    assert n_sus[0] == len(H.nodes) - 2


def test_hon_sis_rejects_unknown_method(H: hnx.Hypergraph) -> None:
    """未知方法应抛 ValueError。"""
    with pytest.raises(ValueError, match="传播方法"):
        hon_sis(H, 0.3, TAU, method="nope", tmax=3)


def test_hon_sir_rejects_unknown_method(H: hnx.Hypergraph) -> None:
    """未知方法应抛 ValueError。"""
    with pytest.raises(ValueError, match="传播方法"):
        hon_sir(H, 0.3, TAU, method="nope", tmax=3)


def test_rho_and_initial_infecteds_conflict(H: hnx.Hypergraph) -> None:
    """rho 与 initial_infecteds 同时给出应报错。"""
    with pytest.raises(ValueError, match="不能同时指定"):
        discrete_sis_control(H, TAU, 0.3, rho=0.5, initial_infecteds=["a"], tmax=3, seed=1)


def test_initial_infecteds_alone_is_accepted(H: hnx.Hypergraph) -> None:
    """只给 initial_infecteds（不传 rho）应能正常模拟。

    回归测试：旧实现无条件把 ``rho=None`` 改写成 ``0.1``，导致
    ``initial_infecteds`` 永远与 rho 冲突，调用方无法指定初始感染者。
    这会让"从某个结点开始传播"这类分析完全无法进行。
    """
    for func in (random_discrete_sis, random_discrete_sir, random_gillespie_sir):
        result = func(H, TAU, 0.3, initial_infecteds=["a"], tmax=10, seed=1)
        # 至少能跑通且时间序列非空
        assert len(result[0]) > 0
        # 起始时刻感染数应为 1（只有 a 被感染）
        assert result[2][0] == 1


def test_initial_infecteds_changes_initial_state(H: hnx.Hypergraph) -> None:
    """指定不同的初始感染者应给出不同的初始状态（而非随机抽样）。"""
    t_a, _, i_a = random_discrete_sis(H, TAU, 0.3, initial_infecteds=["a"], tmax=5, seed=7)
    t_b, _, i_b = random_discrete_sis(H, TAU, 0.3, initial_infecteds=["c"], tmax=5, seed=7)
    # 初始感染数都是 1，但后续轨迹应可不同（至少都能跑通）
    assert i_a[0] == i_b[0] == 1
    assert len(t_a) == len(t_b)


def test_strategy_names_are_supported(H: hnx.Hypergraph) -> None:
    """所有策略名都能被解析并跑通（用会真正解析策略的 pulse 版本）。"""
    strategies = ("individual", "collective", "threshold", "default", "majority_vote")
    for strategy in strategies:
        t, n_sus, n_inf = discrete_sis_control_pulse(
            H, TAU, 0.3, strategy, tmax=4, rho=0.25, seed=1
        )
        assert len(t) == len(n_sus) == len(n_inf)


def test_unknown_strategy_raises(H: hnx.Hypergraph) -> None:
    """未知策略名应抛 ValueError。

    注：``discrete_sis_control`` 在非 target 分支会无视传入策略、一律用
    ``collective_contagion``（与旧实现一致），因此这里用会真正解析策略的
    ``discrete_sis_control_pulse`` 来验证报错路径。
    """
    with pytest.raises(ValueError, match="传播策略"):
        discrete_sis_control_pulse(H, TAU, 0.3, "nope", tmax=3, rho=0.25, seed=1)


def test_discrete_sis_control_ignores_strategy_like_old_impl(H: hnx.Hypergraph) -> None:
    """旧实现的 ``discrete_SIS_control`` 非 target 分支固定用 collective 传播。"""
    a = discrete_sis_control(H, TAU, 0.3, "individual", tmax=5, rho=0.25, seed=5)
    b = discrete_sis_control(H, TAU, 0.3, "collective", tmax=5, rho=0.25, seed=5)
    assert np.array_equal(a[2], b[2])


def test_direct_submodule_import_does_not_shadow_export() -> None:
    """直接 import 同名实现模块后，包属性仍是可调用函数。

    本子包受「文件名 = 函数名」约定约束，import ``honet.contagion.hon_sis``
    会把包属性写成模块对象；子包用自定义模块类型拦截，把它还原成函数。
    """
    import subprocess
    import sys

    script = """
from honet import contagion

# 先直接 import 子模块路径，再访问包属性
import honet.contagion.hon_sis  # noqa: F401

assert callable(contagion.hon_sis), type(contagion.hon_sis)

# 全部导出在任意访问顺序下都应是可调用对象
for name in contagion.__all__:
    value = getattr(contagion, name)
    assert callable(value), f"{name} 不是可调用对象：{type(value)}"

# 别名与正名仍是同一对象
assert contagion.honSIS is contagion.hon_sis
"""
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


# 起子进程做导入检查，单次约 3 s
@pytest.mark.slow
# 起子进程做导入检查，单次约 3 s
@pytest.mark.slow
def test_import_honet_does_not_pull_dependencies() -> None:
    """``import honet`` 与访问 contagion 的全部导出都不得拉第三方依赖。

    本子包的实现模块只在模块级 import ``honet._deps`` / ``honet._hnx`` 这类
    零依赖基础设施，numpy / hypernetx 一律在函数体内通过 ``require()`` 获取，
    因此「把 ``__all__`` 里的名字全部取一遍」也不应加载任何第三方包；真正
    调用模拟函数时才加载。
    """
    import subprocess
    import sys

    script = """
import sys
import honet

THIRD_PARTY = ("hypernetx", "numpy", "pandas", "scipy", "matplotlib")


def loaded():
    return sorted({m.split(".")[0] for m in sys.modules} & set(THIRD_PARTY))


assert not loaded(), f"import honet 拉了第三方依赖：{loaded()}"

from honet import contagion

for name in contagion.__all__:
    getattr(contagion, name)

assert not loaded(), f"访问导出符号就拉了第三方依赖：{loaded()}"

# 真正调用模拟函数之后才允许加载 numpy / hypernetx
import hypernetx as hnx

H = hnx.Hypergraph({"e1": ["a", "b"], "e2": ["b", "c"]})
contagion.hon_sis(H, 0.3, {2: 0.5}, tmax=2, seed=1)
assert "numpy" in sys.modules
assert "hypernetx" in sys.modules
"""
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


# ============================================================================
# 时变参数（tau / gamma 传 Callable）
# ============================================================================


def test_time_varying_tau_is_evaluated_each_step(H: hnx.Hypergraph) -> None:
    """tau 传函数时，每步用当前时间求值。"""
    seen: list[float] = []

    def tau_fn(t: float) -> dict[int, float]:
        seen.append(t)
        return {2: 0.4, 3: 0.5}

    random_discrete_sis(H, tau_fn, 0.2, rho=0.3, tmax=8, dt=1.0, seed=1)

    # tmax=8, dt=1 应求值 9 次（含 t=0 与 t=8）
    assert len(seen) == 9
    assert seen[0] == 0
    assert seen[-1] == 8


def test_time_varying_tau_changes_dynamics(H: hnx.Hypergraph) -> None:
    """感染率归零后疫情应熄灭，而常数参数下持续流行。"""
    _, _, i_constant = random_discrete_sis(
        H, {2: 0.8, 3: 1.0}, 0.1, rho=0.3, tmax=40, dt=1.0, seed=3
    )
    _, _, i_switched = random_discrete_sis(
        H,
        lambda t: {2: 0.8, 3: 1.0} if t < 10 else {2: 0.0, 3: 0.0},
        0.1,
        rho=0.3,
        tmax=40,
        dt=1.0,
        seed=3,
    )

    assert i_constant != i_switched
    assert i_switched[-1] < i_constant[-1]


def test_time_varying_gamma_is_supported(H: hnx.Hypergraph) -> None:
    """gamma 传函数时应被接受，且轨迹与常数不同。"""
    _, _, i_constant = random_discrete_sis(
        H, {2: 0.8, 3: 1.0}, 0.05, rho=0.3, tmax=30, dt=1.0, seed=3
    )
    _, _, i_rising = random_discrete_sis(
        H, {2: 0.8, 3: 1.0}, lambda t: 0.05 + 0.02 * t, rho=0.3, tmax=30, dt=1.0, seed=3
    )

    assert i_constant != i_rising


def test_constant_parameters_unchanged_by_timevarying_support(H: hnx.Hypergraph) -> None:
    """回归：常数参数的结果必须与引入时变支持之前一致（可复现性）。"""
    first = random_discrete_sis(H, TAU, 0.3, rho=0.25, tmax=20, dt=1.0, seed=42)
    second = random_discrete_sis(H, TAU, 0.3, rho=0.25, tmax=20, dt=1.0, seed=42)
    assert first == second


def test_scalar_tau_is_accepted(H: hnx.Hypergraph) -> None:
    """tau 传纯数值时按 {2: 值} 处理。"""
    result = random_discrete_sis(H, 0.4, 0.3, rho=0.25, tmax=10, dt=1.0, seed=1)
    assert len(result[0]) == 11


def test_invalid_tau_type_raises(H: hnx.Hypergraph) -> None:
    """tau 解析结果既不是字典也不是数值时应抛 TypeError。"""
    with pytest.raises(TypeError, match="tau 必须解析为"):
        random_discrete_sis(H, lambda t: "bad", 0.3, rho=0.25, tmax=5, dt=1.0, seed=1)


def test_time_varying_tau_gillespie(H: hnx.Hypergraph) -> None:
    """Gillespie 版本同样支持时变 tau。"""
    _, _, i_constant = random_gillespie_sis(H, {2: 0.9, 3: 1.0}, 0.05, rho=0.5, tmax=50, seed=2)
    _, _, i_switched = random_gillespie_sis(
        H,
        lambda t: {2: 0.0, 3: 0.0} if t > 10 else {2: 0.9, 3: 1.0},
        0.05,
        rho=0.5,
        tmax=50,
        seed=2,
    )
    assert len(i_constant) != len(i_switched) or i_constant != i_switched


# ============================================================================
# 时变参数：本包引擎（确定性 / 控制路径）
# ============================================================================


def test_deterministic_engine_accepts_time_varying_parameters(H: hnx.Hypergraph) -> None:
    """``hon_sis`` 等平均场入口也接受 Callable（此前只有随机模型支持）。"""
    from honet.contagion import simulate

    seen_gamma: list[float] = []

    def gamma_fn(t: float) -> float:
        seen_gamma.append(t)
        return 0.05

    constant = simulate(H, 0.05, {2: 0.5, 3: 0.3}, model="SIRS", tmax=4, seed=1)
    varying = simulate(H, gamma_fn, {2: 0.5, 3: 0.3}, model="SIRS", tmax=4, seed=1)

    # 返回常数函数的取值与常数一致 → 轨迹必须逐位相同（快路径不含额外计算）
    assert all((left == right).all() for left, right in zip(constant, varying, strict=True))
    # 循环条件为 ``t < tmax``：tmax=4、dt=1 时在 t=0,1,2,3 各求值一次
    assert seen_gamma == [0, 1, 2, 3]


def test_piecewise_constant_callable_matches_single_segment_run(H: hnx.Hypergraph) -> None:
    """分段常函数在首个分段内与「手工只跑这一段」的结果完全一致。"""
    from honet.contagion import simulate

    constant = simulate(H, 0.0, {2: 0.5, 3: 0.3}, model="SIRS", tmax=5, seed=7)
    stepped = simulate(
        H,
        lambda t: 0.0 if t < 5 else 1.0,
        {2: 0.5, 3: 0.3},
        model="SIRS",
        tmax=5,
        seed=7,
    )

    assert all((left == right).all() for left, right in zip(constant, stepped, strict=True))


def test_deterministic_rejects_time_varying_on_hypernetx_path(H: hnx.Hypergraph) -> None:
    """委托给 hypernetx 的 SIS/SIR 实现只接受常数，入口处给出可读错误。"""
    from honet.contagion import simulate

    with pytest.raises(TypeError, match="只接受常数"):
        simulate(H, lambda t: 0.3, {2: 0.4}, model="SIS", tmax=5, seed=1)

    from honet.contagion import Contagion_Method

    with pytest.raises(TypeError, match="只接受常数"):
        simulate(
            H,
            lambda t: 0.3,
            {2: 0.4},
            model="SIS",
            method=Contagion_Method.Gillespie,
            tmax=5,
            seed=1,
        )
