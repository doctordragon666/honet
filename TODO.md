# TODO — 下一步开发计划

> 基线：`main@4f45d51`（2026-11-28）+ 分支 `fix/p0-unblock-pipeline`（已完成 P0 链路修复），
> 整理时间 2026-12-05。
> 本文件只记录**待办**；已完成事项见 [`CHANGELOG.md`](CHANGELOG.md)。

## 0. 现状快照

| 维度 | 现状 | 证据 |
| --- | --- | --- |
| 代码规模 | 171 个 Python 源文件，10 个分析子包，158 个公开导出 | `src/honet/`、`docs/development/architecture.md` |
| 测试 | 817 通过 / 0 失败 / 3 跳过，本机约 36 s，洁净环境 44 s | `uv run pytest -q` |
| 覆盖率 | 93%（4734 行语句，311 行未覆盖，不含迁移测试） | `coverage run --source=src/honet -m pytest` |
| 静态检查 | `ruff check`、`ruff format --check` 全部通过 | `uv run ruff check .` |
| 文档 | Sphinx API 页与 `__all__` 已同步（10 个子包计数一致）；`-W` 构建通过 | `docs/api/analysis.md`、`sphinx-build -W` |
| 类型 | 无类型检查门禁；mypy 临时跑出 30 个错误，涉及 15 个文件 | `mypy src/honet --ignore-missing-imports` |
| CI | 新增 `ci.yml`（测试 + 静态检查 + 文档构建）；另有 `docs.yml`、`publish-pypi.yml` | `.github/workflows/` |
| 开发环境 | 洁净环境 `uv sync --group dev --extra all` 可收集 820 个用例并全绿 | 独立虚拟环境实测 |
| 版本 | `0.1.1`（稳定版），`Unreleased` 已积累大量变更 | `pyproject.toml`、`CHANGELOG.md` |

## 优先级定义

- **[P1] 短期计划**：影响正确性、可维护性或对外文档可信度，1–2 个迭代内完成。
- **[P2] 后续优化**：能力扩展与工程化增强，排入后续版本。
- **[待确认]**：方案或范围需要维护者拍板，先不锁定实现细节。

---

## 一、[P1] 短期计划

### P1-1 让 `llms.txt` 与 `AGENTS.md` 覆盖分析层

**目标**
修正 AI 使用说明与实际能力脱节的问题。当前 `llms.txt` 只描述四种核心形态，并明确写“honet 只覆盖结构与基础度量”，但仓库实际有 10 个分析子包、158 个导出；`AGENTS.md` 的选型表也只有 5 个核心类。README 却声称两份文件“与真实 API 同步维护”。

**涉及模块**
- `llms.txt`
- `AGENTS.md`
- `README.md`（“给 AI 助手”一节）

**实施顺序**
1. 在 `llms.txt` 增补：分析子包清单、各自能力一句话、对应 extras（`analysis` / `viz` / `excel` / `hat`）、典型入口示例（指标、社区、传播、控制各一条）。
2. 修正“不适用”表述：honet 自带社区发现与传播/控制，但**仍不提供**最短路、PageRank 等成对图算法；把边界写清楚而不是笼统否定。
3. `AGENTS.md` 补“分析层优先用现成函数，不要自己写”的约定，并把安装/测试命令改为 `--extra all`。
4. 在 `tools/` 加一个轻量校验脚本：读取 `honet.<子包>.__all__` 与 `llms.txt` 文本，缺名字则失败；可挂进 `.github/workflows/ci.yml`。

**验收标准**
- `llms.txt` 提及全部 10 个子包与 4 组 extras，示例代码可直接运行。
- 校验脚本在缺失符号时退出码非 0，在现状下通过。
- README 的“同步维护”声明与实际一致。

---

### P1-2 把超边指标的测试迁回常规套件

**目标**
消除“核心指标只由历史迁移测试覆盖”的单点依赖。`honet.metrics.edgemetrics` 在常规套件（不含 `test_hypertrade_migration.py`）中覆盖率为 0%，唯一覆盖来自迁移文件第 255 行。

**涉及模块**
- `src/honet/metrics/edgemetrics.py`
- `tests/test_metrics_global.py`
- `tests/test_hypertrade_migration.py`

**实施顺序**
1. 在 `tests/test_metrics_global.py` 新增 `TestAvgDegreeByEdgeSize`，按 `honet` 新接口（而非旧库返回结构）重写断言。
2. 补边界：空超图返回 `{}`、只有单一规模、组内度为 0 的结点计入分母、重复调用命中缓存。
3. 迁移文件中保留或删除该用例均可，但不得成为唯一覆盖来源。

**验收标准**
- 仅运行 `tests/test_metrics_global.py` 即可覆盖 `edgemetrics.py` 100%。
- 删除迁移测试后，该模块覆盖率不下降。
- 缓存命中用例通过（同结构重复调用结果一致且不重算）。

---

### P1-3 公开 API 卫生：私有名与错拼别名

**目标**
收紧 `__all__` 契约，避免 `from honet.contagion import *` / `from honet.plot import *` 带出私有名或历史错拼名。

**现状与证据**
- `honet.contagion.__all__` 含 `_parse_strategy`（实现已改名为 `resolve_strategy`，旧名仅作兼容）。
- `honet.plot.__all__` 同时含 `draw_sis_community` 与错拼别名 `draw_sis_conmmunity`。
- 已有正确先例：`honet.export._format_latex_value` 可访问但不进 `__all__`。

**涉及模块**
- `src/honet/contagion/__init__.py`
- `src/honet/plot/__init__.py`
- `tests/test_package.py`（新增子包级契约）
- `docs/api/analysis.md`（重新生成）

**实施顺序**
1. 新增契约测试：任何子包 `__all__` 不得包含以下划线开头的名字；每个名字必须可调用且不遮蔽同名模块。
2. 把 `_parse_strategy` 与 `draw_sis_conmmunity` 从 `__all__` 移出，但保留为可访问属性（走 `__getattr__`），并加一条 docstring 说明“历史别名，将在某个版本移除”。
3. 重跑 `uv run --group docs python tools/_make_api.py`，同步 API 页与架构表计数。
4. 在 CHANGELOG 的 Unreleased 记录“公开清单收缩”，标注兼容性影响。

**验收标准**
- 新契约测试通过；`from honet.contagion import *` 不再得到 `_parse_strategy`。
- 旧名仍可直接调用（`honet.contagion._parse_strategy(...)` 不报错）。
- 文档构建 `-W` 通过，导出计数更新。

**待确认**
- 历史别名保留多久、在哪个版本移除；`draw_sis_conmmunity` 是否还有下游使用。

---

### P1-4 扩展 `hnxs_global` 的多指标汇总

**目标**
让“多超图整体性质表”真正可用。当前 `hnxs_global` 只输出一列“高阶网络可约性”（docstring 也承认“其余指标都已被注释掉”），而 `draw_hnxs_global` 已支持任意多列。

**涉及模块**
- `src/honet/metrics/globalmetrics.py`
- `src/honet/plot/draw_hnxs_global.py`（基本无需改，仅验证）
- `tests/test_metrics_global.py`、`tests/test_plot.py`
- `docs/api/analysis.md`

**实施顺序**
1. 增加 `metrics` 参数，接受指标名序列；默认保持现状一列，保证向后兼容。
2. 复用现有全局指标（熵、全局聚类、自然连通性、信息增益等），统一成列名到函数的映射，避免在新函数里重写算法。
3. 列名沿用现有中文口径；若新增英文键，需在 docstring 给出映射表。
4. 补测试：默认输出与旧行为逐值一致；多指标输出列顺序稳定；`draw_hnxs_global` 能画多列图例。

**验收标准**
- 既有测试不改断言即通过（默认行为不变）。
- `hnxs_global(hnxs, metrics=[...])` 返回多列，列顺序与传入一致。
- 绘图用例断言图例条目数等于列数。

**待确认**
- 默认列是否在下一个大版本改为“全部指标”（会改变输出形状，属于破坏性变更）。

---

### P1-5 补齐可选依赖缺失路径的测试

**目标**
`honet._deps` 覆盖率仅 60%，缺包分支（最需要给用户正确提示的路径）没有测试保护。

**涉及模块**
- `src/honet/_deps.py`
- 新增 `tests/test_deps.py`

**实施顺序**
1. 用 `monkeypatch` 替换 `importlib.import_module` 抛 `ImportError`，断言异常消息包含 `honet[analysis]` / `honet[viz]` 与实际模块名。
2. 覆盖 `require(..., attr=...)` 的属性取出分支与 `has()` 的 True/False 两条路径。
3. 不通过卸载真实依赖来制造缺包，保证测试可在任何环境运行。

**验收标准**
- `_deps.py` 行覆盖率 100%，且测试不依赖“某个包没装”。
- 错误提示文案有断言，防止未来改动丢失安装提示。

---

### P1-6 排查 `sis_phase` 的偶发失败

**目标**
确认一次全量覆盖率运行中 `tests/test_contagion.py::test_sis_phase_matrix_shape_and_values` 抛 `AttributeError` 的原因（同一用例单跑与后续两次全量运行均通过）。

**涉及模块**
- `src/honet/contagion/sis_phase.py`（线程池 + 全局模型注册表）
- `tests/test_contagion_models.py`（多处 `register_model(..., overwrite=True)` 且未清理）
- `tests/test_contagion.py`

**实施顺序**
1. 用 `pytest-repeat`（或 shell 循环）连续跑该用例 20 次，记录是否复现。
2. 按文件顺序跑 `test_contagion_models.py` → `test_contagion.py`，验证全局注册表污染假设。
3. 若确认污染，加 autouse 夹具在用例后恢复注册表快照；若是线程池异常聚合问题，改为显式收集并重抛首个异常。

**验收标准**
- 连续 20 次运行 0 失败；全量套件连续 3 次 0 失败。
- 若为注册表污染，新增回归测试固定“自定义模型注册不影响内置模型解析”。

**待确认**
- 该失败是否只是覆盖率工具首次安装依赖时的环境瞬时异常；暂按“待复现”处理，不先改实现。

---

## 二、[P2] 后续优化

### P2-1 控制层：时变系统的最优控制

**目标**
补齐文档中明确写“尚未实现”的 LTV 最优控制，使 `minimum_energy_control` / `optimal_control` 之外有时变 Riccati 路径。

**涉及模块**
`src/honet/control/_optimal_control.py`、`_ltv.py`、`docs/development/control.md`、`tests/test_control_optimal.py`

**实施顺序**
1. 先写常数 `A/B` 的退化测试：新实现必须与现有 `optimal_control` 在容差内一致。
2. 用反向时间积分求解时变 Riccati 方程，复用现有 `simulate_system` 的冻结系数口径。
3. 明确失败模式：`E12` 奇异、网格过粗、`B(t)` 形状变化时给出可读异常。
4. 更新控制文档“已知边界”第 4 条与 API 参考。

**验收标准**
- 常数情形与旧接口结果一致（数值容差内）。
- 时变算例的终端状态误差随步长缩小而收敛（给出收敛阶测试）。
- 文档不再出现“LTV 最优控制尚未实现”。

**待确认**
- 是否要同时提供闭环 LQR / 状态反馈；这会把控制层从开环规划扩展到反馈控制，范围明显变大。

---

### P2-2 确定性传播模型支持时变参数

**目标**
让 `hon_sis` / `hon_sir` 等平均场实现也接受 `Callable[[float], ...]`，与随机模型口径一致。

**涉及模块**
`src/honet/contagion/_discrete.py` 或平均场实现模块、`docs/development/contagion.md`、`tests/test_contagion.py`

**实施顺序**
1. 抽出“按时刻求值参数”的共用辅助函数，避免四个随机模型各写一份。
2. 确定性模型加入时间函数支持；常数走快路径，保持逐位一致。
3. 补“分段常函数”与“按时间段分段调用”结果一致的测试。

**验收标准**
- 常数参数下现有测试全部不变。
- 分段常数函数与手工分段调用结果一致。
- 文档“已知边界”第 2 条相应更新。

---

### P2-3 建立类型检查基线

**目标**
项目已声明 `Typing :: Typed` 并随包分发 `py.typed`，但没有类型检查门禁；临时运行 mypy 有 30 个错误、涉及 15 个文件。

**涉及模块**
`pyproject.toml`（新增 `[tool.mypy]`）、出错集中的 `contagion/_random_models.py`、`convert/*`、`community/_methods.py`、`plot/_axes.py` 等、`.github/workflows/ci.yml`

**实施顺序**
1. 先修“真错误”：`convert_xgi_to_hypernetx.py:59` 的 `None not callable`、`contagion` 随机模型的返回值联合类型。
2. 再统一 `dict[int, int]` / `dict[int, float]` 这类可变容器标注。
3. 配置 `ignore_missing_imports = true`（第三方包无 stub），先以“0 错误”为基线，不启用 `strict`。
4. 在 CI 增加 `mypy src/honet`，失败即红。

**验收标准**
- `mypy src/honet --ignore-missing-imports` 0 错误。
- CI 类型检查 job 稳定通过，且不因可选依赖缺失而报 import 错误。

**待确认**
- 是否逐步升级到 `disallow_untyped_defs`；当前大量公开函数已带注解，但私有辅助函数仍有 `Any`。

---

### P2-4 性能基准脚本化

**目标**
`docs/development/performance.md` 里的数字（如 163.82 ms → 84.56 ms、1.9×）是手工实测，无法复现也无法防回归。

**涉及模块**
新增 `tools/_bench.py`、`docs/development/performance.md`

**实施顺序**
1. 固定数据生成（seed、结点/超边规模），对比“每次重建”与“共享 `Topology`”两条路径。
2. 输出 Markdown 表格，可直接粘进性能文档；参数支持 `--nodes/--edges/--repeat`。
3. 在文档注明基准环境（Python 版本、CPU 口径）与“数字仅供趋势参考”。

**验收标准**
- 脚本一条命令产出完整表格，重复运行相对误差在 ±20% 内。
- 文档数字与脚本输出一致，并标注生成命令。

---

### P2-5 测试提速与分层

**目标**
全量测试约 112 s（传播相关单文件约 44 s），日常开发反馈偏慢；慢用例没有标记，无法只跑快速子集。

**涉及模块**
`pyproject.toml`（markers、`pytest-xdist`）、`tests/test_contagion*.py`、`tests/test_control*.py`

**实施顺序**
1. 用 `--durations=20` 找出最慢的 20 个用例，按“随机模拟 / 谱分解 / 文件 IO”分类。
2. 给慢用例加 `@pytest.mark.slow`，在 `pyproject.toml` 注册 marker（当前 `--strict-markers` 会拒绝未注册标记）。
3. 引入 `pytest-xdist` 可选依赖，验证固定 seed 下并行结果一致；默认命令仍串行，CI 开 `-n auto`。
4. 评估缩减模拟步数/规模是否仍能保住断言强度。

**验收标准**
- `pytest -m "not slow"` 在 60 s 内完成且全绿。
- CI 并行运行结果与串行一致（同 seed 数值完全相同）。
- 慢用例减少不是因为删断言。

---

### P2-6 依赖兼容矩阵与自动升级

**目标**
hypernetx 2.x 曾删除大量 1.x 接口（现由 `_hnx.py` 适配，该文件覆盖率仅 37%）；当前依赖只有下限没有上限，上游升级可能悄悄破坏分析层。

**涉及模块**
`pyproject.toml`、`.github/workflows/ci.yml`、新增 `.github/dependabot.yml`、`src/honet/_hnx.py`

**实施步骤**
1. CI 增加“最低依赖”与“最新依赖”两条安装路径（`uv sync --resolution lowest-direct` / 默认）。
2. 开启 Dependabot 每周更新 GitHub Actions 与 Python 依赖，PR 自动跑 CI。
3. 明确 hypernetx 支持区间；若继续兼容 1.x，补 1.x 安装矩阵，否则删除死分支并更新文档。

**验收标准**
- 最低/最新依赖两条 CI 均通过，或明确记录已知不兼容组合。
- Dependabot PR 能自动触发测试。
- `_hnx.py` 未被使用的兼容分支有明确结论（保留并测试，或删除）。

**待确认**
- 是否仍承诺支持 hypernetx 1.x；这决定 `_hnx.py` 的维护成本与测试矩阵规模。

---

### P2-7 版本晋级与发布

**目标**
`CHANGELOG.md` 的 `Unreleased` 已积累 Sphinx 文档站、`convert_hypernetx_to_honet`、时变参数、LTV、信息增益等一批功能，但仍停留在 `0.1.1`，下游无法从 PyPI 获取。

**涉及模块**
`pyproject.toml`、`CHANGELOG.md`、`docs/development/publishing.md`

**实施顺序**
1. 按现有通道规则把 `Unreleased` 搬入 `0.2.0.dev1`，发 TestPyPI 做安装冒烟（`pip install -i https://test.pypi.org/simple/ honet==0.2.0.dev1` + 导入 + 跑最小示例）。
2. 功能冻结后转 `0.2.0rc1`，只修 bug。
3. 验证无问题后定 `0.2.0`，由定时工作流发正式 PyPI。
4. 发布前确认发布工作流的依赖安装命令（`uv sync --group dev --extra all`）与 CI 一致。

**验收标准**
- TestPyPI 安装后 `import honet`、四种网络形态与分析子包入口均可用。
- 正式版发布后 PyPI 页面元数据、README 渲染、`py.typed` 均正确。
- `CHANGELOG` 分区与版本号形态一致。

**待确认**
- 目标版本号取 `0.2.0` 还是 `0.1.2`（本次含新增公开函数，按语义化版本更接近 minor）。
- 是否等待 P1-3 的 `__all__` 收缩一起发布（会影响兼容性说明）。

---

## 三、建议执行顺序

1. **第一步（恢复可信度）**：P1-1、P1-2、P1-5、P1-3。
   这四项都是低风险、可独立合并的改动，能显著提升文档可信度与 API 契约强度。
2. **第二步（能力补齐）**：P1-4、P1-6、P2-3。
   在测试与 CI 稳定后扩展指标、排查偶发失败、引入类型基线。
3. **第三步（版本与深度功能）**：P2-7 与 P2-1 / P2-2 / P2-4 / P2-5 / P2-6 交错进行。
   发布应避开大规模重构；LTV 最优控制与确定性时变参数属于研究性功能，单独分支开发。

## 四、待确认清单

| 编号 | 待确认问题 | 影响 | 建议 |
| --- | --- | --- | --- |
| Q1 | CI 是否长期把 HAT 纳入默认测试依赖 | 决定 CI 时长与控制层拓扑用例是否默认跳过 | 当前随 `--extra all` 安装；若过慢，拆成独立 job 只跑控制层 |
| Q2 | Python 3.13 下 geopandas / HAT 的 wheel 可用性 | 决定 CI 矩阵是否阻塞 | 现有 3.13 job 为 `continue-on-error`，确认可用后删除该设置 |
| Q3 | `_parse_strategy` / `draw_sis_conmmunity` 的移除版本 | 影响兼容性承诺 | 保留一个 minor 周期，CHANGELOG 标注弃用 |
| Q4 | `hnxs_global` 默认列是否改为全指标 | 属于输出形状的破坏性变更 | 下个大版本再改，当前用参数显式开启 |
| Q5 | hypernetx 1.x 是否仍支持 | 决定 `_hnx.py` 维护成本与测试矩阵 | 若无下游使用，明确只支持 2.x |
| Q6 | 下一版本号与发布时点 | 影响 CHANGELOG 分区与发布流程 | 建议 `0.2.0`，先 dev 后 rc |
| Q7 | 控制层是否纳入非线性结点动力学 | 超出当前线性可控性框架，工作量与数学工具都不同 | 暂不纳入，作为独立研究项评估 |
| Q8 | `sis_phase` 偶发 AttributeError 是否为环境瞬时问题 | 是否需要改实现或加夹具 | 先复现 20 次，再决定 |
