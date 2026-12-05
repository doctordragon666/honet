# TODO — 下一步开发计划

> 整理时间 2026-12-05。
> 本文件只记录**待办**；已完成事项见 [`CHANGELOG.md`](CHANGELOG.md)。

## 0. 现状快照

| 维度 | 现状 | 证据 |
| --- | --- | --- |
| 代码规模 | 171 个 Python 源文件，10 个分析子包，156 个公开导出 | `src/honet/`、`docs/development/architecture.md` |
| 测试 | 873 通过 / 0 失败 / 3 跳过，本机约 32 s；`-m "not slow"` 约 16 s | `uv run pytest -q` |
| 覆盖率 | 94%（P2 前基线；新增用例只升不降） | `coverage run --source=src/honet -m pytest` |
| 静态检查 | `ruff check`、`ruff format --check` 全部通过 | `uv run ruff check .` |
| 类型检查 | `mypy` 0 错误（171 个源文件），已接入 CI | `uv run mypy` |
| 文档 | Sphinx API 页与 `__all__` 已同步（156 个符号）；`-W` 构建通过 | `sphinx-build -b html docs docs/_build/html -W` |
| AI 说明 | `llms.txt` 覆盖 10 个子包 / 156 个导出 | `uv run python tools/_check_llms.py` |
| CI | ruff + mypy + 测试（3.12/3.13）+ 依赖矩阵（最低/最新）+ llms 校验 + 文档构建 | `.github/workflows/ci.yml` |
| 自动升级 | Dependabot 每周更新 GitHub Actions 与 uv 依赖 | `.github/dependabot.yml` |
| 版本 | `0.2.0`（正式版，已推送并打标签 `v0.2.0`，待工作流发布）；PyPI 上仍为 `0.1.1` | `pyproject.toml`、`CHANGELOG.md` |

## 优先级定义

- **[P1] 短期计划**：影响正确性、可维护性或对外文档可信度，1–2 个迭代内完成。
- **[P2] 后续优化**：能力扩展与工程化增强，排入后续版本。
- **[待确认]**：方案或范围需要维护者拍板，先不锁定实现细节。

---

## 一、[P1] 短期计划

（无。P1-1 `hnxs_global` 多指标汇总、P1-2 `sis_phase` 偶发失败均已修复并回归。）

## 二、[P2] 后续优化

### P2-7 版本晋级与发布（0.2.0 已定版推送，等待工作流发布）

**已完成**：`0.2.0.dev1` → `0.2.0rc1` → `0.2.0` 全链路晋级（`399669c`，标签 `v0.2.0`）；
CHANGELOG 的 dev / rc 区内容依次并入 stable 区并清空；产物 `twine check` 双 PASSED。

**剩余步骤（不需要本地凭据）**
1. 在 Actions 页手动触发 `Scheduled PyPI Release`（`workflow_dispatch`），或等每周一
   03:00 UTC 的定时运行；工作流会在版本为稳定版且 PyPI 上不存在时，跑测试 → 构建 →
   `twine check` → 经 Trusted Publishing（OIDC）上传。
2. 上传后核对 PyPI 页面：元数据、README 渲染、`py.typed`、extras 声明。

**前置条件**
- PyPI 侧必须已配置 trusted publisher（pending publisher），否则工作流在换取 token
  这一步报 `invalid-publisher`，步骤见 `docs/development/publishing.md`。
- 工作流本身只跑 `ruff` + 测试 + 构建，未跑 `mypy`（mypy 在 `ci.yml` 门禁）——是否补一步
  保持两处一致，待维护者决定。

**待确认**
- `docs/development/publishing.md` 写 rc 对应分支 `release/0.2`；本次 rc 与正式版都直接在
  `main` 上打标签，是否补建该分支或改文档，待维护者决定。

**验收标准**
- TestPyPI 安装后 `import honet` 与各入口均可用。
- 正式版发布后 PyPI 页面元数据、README 渲染、`py.typed` 均正确。
- `CHANGELOG` 分区与版本号形态一致。

---

## 三、待确认清单

| 编号 | 待确认问题 | 影响 | 建议 |
| --- | --- | --- | --- |
| Q1 | CI 是否长期把 HAT 纳入默认测试依赖 | 决定 CI 时长与控制层拓扑用例是否默认跳过 | 当前随 `--extra all` 安装；若过慢，拆成独立 job 只跑控制层 |
| Q2 | Python 3.13 下 geopandas / HAT 的 wheel 可用性 | 决定 CI 矩阵是否阻塞 | 现有 3.13 job 为 `continue-on-error`，确认可用后删除该设置 |
| Q4 | `hnxs_global` 默认列是否改为全指标 | 属于输出形状的破坏性变更 | 下个大版本再改，当前用 `metrics=` 参数显式开启 |
| Q5 | hypernetx 1.x 是否仍支持 | 决定 `_hnx.py` 维护成本与测试矩阵 | 当前只承诺 2.x（`>=2.4.3`），CI 跑最低/最新两条 |
| Q6 | 下一版本号与发布时点 | 影响 CHANGELOG 分区与发布流程 | 已定 `0.2.0`，当前 `0.2.0.dev1`，待 TestPyPI 冒烟 |
| Q7 | 控制层是否纳入非线性结点动力学 | 超出当前线性可控性框架，工作量与数学工具都不同 | 暂不纳入，作为独立研究项评估 |
