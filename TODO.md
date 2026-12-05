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
| 版本 | `0.2.0.dev1`（开发版，待发 TestPyPI）；PyPI 最新稳定版仍是 `0.1.1` | `pyproject.toml`、`CHANGELOG.md` |

## 优先级定义

- **[P1] 短期计划**：影响正确性、可维护性或对外文档可信度，1–2 个迭代内完成。
- **[P2] 后续优化**：能力扩展与工程化增强，排入后续版本。
- **[待确认]**：方案或范围需要维护者拍板，先不锁定实现细节。

---

## 一、[P1] 短期计划

（无。P1-1 `hnxs_global` 多指标汇总、P1-2 `sis_phase` 偶发失败均已修复并回归。）

## 二、[P2] 后续优化

### P2-7 版本晋级与发布（rc1 已就绪，上传冒烟**阻塞**）

**已完成**：`0.2.0.dev1` 按通道规则晋级为 `0.2.0rc1`（`990367b`，已推送并打标签
`v0.2.0rc1`）；CHANGELOG 的 dev 区并入 rc 区并清空；产物 `twine check` 双 PASSED。

**剩余步骤（阻塞在上传凭据）**
1. 上传候选版到 TestPyPI：`uvx twine upload --repository testpypi dist/*`
   （本地产物：`dist/honet-0.2.0rc1-py3-none-any.whl`、`dist/honet-0.2.0rc1.tar.gz`）。
2. 安装冒烟：`pip install -i https://test.pypi.org/simple/ honet==0.2.0rc1`，
   验证 `import honet`、四种网络形态与分析子包入口可用。
3. 冒烟通过后定 `0.2.0`：`uv version 0.2.0`，CHANGELOG 内容搬进 stable 区，
   由定时工作流（或手动 dispatch）发正式 PyPI。

**阻塞原因**
上传 TestPyPI / PyPI 需要维护者的账号凭据或 trusted publisher 配置，仓库内无法自动化；
工作流与产物都已就绪，缺的是发布权限。

**待确认**
- `docs/development/publishing.md` 写 rc 对应分支 `release/0.2` + 标签 `v0.2.0rc1`；
  本次 rc 直接从 `main` 打出并在 `main` 上打标签，是否补建 `release/0.2` 分支需维护者确认。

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
