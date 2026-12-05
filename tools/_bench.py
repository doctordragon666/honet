"""性能基准脚本：把 ``docs/development/performance.md`` 的数字变成可复现的输出。

用法::

    uv run python tools/_bench.py                     # 默认 200 结点 / 500 超边 / 3 次
    uv run python tools/_bench.py --nodes 300 --edges 800 --repeat 5
    uv run python tools/_bench.py > bench.md          # 直接粘进文档

设计要点：

1. **固定随机源**：图结构由 ``seed`` 决定，同一 seed 每次生成同一个超图，
   因此不同机器、不同时间的数字可比。
2. **两组对照**：``cold`` 每次调用 ``honet._cache.clear()`` 后计时，代表
   「每次重建索引」；``warm`` 在清缓存后先跑一遍再计时，代表「共享 Topology
   + 命中缓存」。
3. **输出 Markdown 表格**：列数固定，可直接粘进性能文档。
4. 脚本只依赖 ``honet[analysis]``，不引入 pytest-benchmark 之类的框架：
   这里的目的是「防回归时能重跑」，不是严谨的微基准。
"""

from __future__ import annotations

import argparse
import statistics
import sys
import time
from collections.abc import Callable
from typing import Any

import hypernetx as hnx

from honet import _cache
from honet.metrics import (
    betweenness_centrality,
    calc_clustering_coefficient_g,
    calc_entropy,
    calc_natural_connectivity,
    clustering_coefficient,
    excess_average_degree,
    weighted_degree,
)

#: 参与基准的指标：名字 → 调用方式（统一接受一个超图）
BENCHMARKS: dict[str, Callable[[Any], Any]] = {
    "weighted_degree": weighted_degree,
    "clustering_coefficient": clustering_coefficient,
    "excess_average_degree": excess_average_degree,
    "calc_clustering_coefficient_g": calc_clustering_coefficient_g,
    "calc_entropy": calc_entropy,
    "calc_natural_connectivity": calc_natural_connectivity,
    "betweenness_centrality": betweenness_centrality,
}

#: 默认构造规模：与文档中「200 结点 / 500 超边 / 每条 4 成员」一致
DEFAULT_NODES = 200
DEFAULT_EDGES = 500
DEFAULT_MEMBERS = 4
DEFAULT_REPEAT = 3


def build_hypergraph(
    nodes: int = DEFAULT_NODES,
    edges: int = DEFAULT_EDGES,
    members: int = DEFAULT_MEMBERS,
    *,
    seed: int = 0,
) -> Any:
    """生成固定形状的随机超图（同一 seed 必得同一结构）。

    参数:
        nodes: 结点数。
        edges: 超边数。
        members: 每条超边的成员数（全部相同，便于对比不同实现的常数因子）。
        seed: 随机种子。

    返回:
        ``hypernetx.Hypergraph``。
    """
    import numpy as np

    rng = np.random.default_rng(seed)
    labels = [f"n{index}" for index in range(nodes)]
    edge_map: dict[str, list[str]] = {}
    for index in range(edges):
        chosen = rng.choice(nodes, size=members, replace=False)
        edge_map[f"e{index}"] = [labels[int(i)] for i in sorted(chosen)]
    return hnx.Hypergraph(edge_map)


def time_call(operation: Callable[[], Any], repeat: int) -> float:
    """返复 ``repeat`` 次调用的最小耗时（秒）。

    取最小值而不是平均值：GC、调度抖动只会让耗时变长，最小值最接近
    「这条路径本身有多贵」。
    """
    samples = []
    for _ in range(repeat):
        start = time.perf_counter()
        operation()
        samples.append(time.perf_counter() - start)
    return min(samples)


def measure(graph: Any, repeat: int) -> list[dict[str, Any]]:
    """对全部指标跑「每次重建」与「命中缓存」两组计时。"""
    rows: list[dict[str, Any]] = []
    for name, function in BENCHMARKS.items():
        cold = time_call(
            lambda fn=function: (_cache.clear(), fn(graph))[1],
            repeat,
        )
        # warm：先清一次缓存跑一遍，让 Topology 与结果进入缓存，再计时
        _cache.clear()
        function(graph)
        warm = time_call(lambda fn=function: fn(graph), repeat)
        rows.append({"name": name, "cold": cold, "warm": warm, "speedup": cold / warm})
    return rows


def measure_series(graph: Any, repeat: int) -> dict[str, float]:
    """连续计算全部指标：「每次都重建」与「全部复用缓存」两条路径。

    ``rebuild`` 在每次指标调用前清空缓存（模拟每个指标都重建 Topology）；
    ``shared`` 先跑一遍预热，再整体计时（结果与索引全部命中）。两者给出的
    是「复用全部命中」这一端的上界，中间档（只共享索引、仍重算指标）取决于
    具体指标组合，不做承诺。
    """
    names = list(BENCHMARKS)

    def rebuild() -> None:
        for name in names:
            _cache.clear()
            BENCHMARKS[name](graph)

    def shared() -> None:
        for name in names:
            BENCHMARKS[name](graph)

    rebuild_time = time_call(rebuild, repeat)
    _cache.clear()
    for name in names:
        BENCHMARKS[name](graph)
    shared_time = time_call(shared, repeat)
    return {
        "rebuild": rebuild_time,
        "shared": shared_time,
        "speedup": rebuild_time / shared_time,
        "metrics": float(len(names)),
    }


def render_markdown(rows: list[dict[str, Any]], meta: dict[str, Any]) -> str:
    """把结果渲染成可直接粘进文档的 Markdown 表格。"""
    lines = [
        f"规模：{meta['nodes']} 结点 / {meta['edges']} 超边 / 每条 {meta['members']} 成员，"
        f"seed={meta['seed']}，每项取 {meta['repeat']} 次最小值。",
        "",
        "| 函数 | 冷启动 | 命中缓存 | 加速 |",
        "| --- | ---: | ---: | ---: |",
    ]
    for row in rows:
        lines.append(
            f"| `{row['name']}` | {row['cold'] * 1000:.2f} ms | "
            f"{row['warm'] * 1000:.2f} ms | {row['speedup']:.0f}× |"
        )
    fastest = min(row["cold"] for row in rows)
    slowest = max(row["cold"] for row in rows)
    lines += [
        "",
        f"冷启动跨度 {fastest * 1000:.2f}–{slowest * 1000:.2f} ms；"
        f"加速中位数 {statistics.median(row['speedup'] for row in rows):.0f}×。",
    ]
    series = meta.get("series")
    if series:
        lines += [
            "",
            f"连续计算 {int(series['metrics'])} 个指标：每次都重建 vs 全部复用缓存",
            "",
            f"- 每次重建索引：{series['rebuild'] * 1000:.2f} ms",
            f"- 全部命中缓存：{series['shared'] * 1000:.2f} ms",
            f"- 加速：{series['speedup']:.1f}×",
        ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """命令行入口。"""
    parser = argparse.ArgumentParser(description="honet 性能基准（输出 Markdown 表格）")
    parser.add_argument("--nodes", type=int, default=DEFAULT_NODES, help="结点数")
    parser.add_argument("--edges", type=int, default=DEFAULT_EDGES, help="超边数")
    parser.add_argument("--members", type=int, default=DEFAULT_MEMBERS, help="每条超边成员数")
    parser.add_argument("--repeat", type=int, default=DEFAULT_REPEAT, help="每项重复次数")
    parser.add_argument("--seed", type=int, default=0, help="随机种子")
    args = parser.parse_args(argv)

    if args.members > args.nodes:
        parser.error("--members 不能大于 --nodes")
    if args.repeat < 1:
        parser.error("--repeat 必须 >= 1")

    graph = build_hypergraph(args.nodes, args.edges, args.members, seed=args.seed)
    rows = measure(graph, args.repeat)
    series = measure_series(graph, args.repeat)
    meta = {
        "nodes": args.nodes,
        "edges": args.edges,
        "members": args.members,
        "seed": args.seed,
        "repeat": args.repeat,
        "series": series,
    }
    print(render_markdown(rows, meta))
    print()
    print(
        "环境：Python "
        f"{sys.version.split()[0]}；数字仅供趋势参考，跨机器不可直接比较绝对值。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
