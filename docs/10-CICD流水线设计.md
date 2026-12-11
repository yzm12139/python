# 10 CI/CD 流水线设计

| 项目 | 内容 |
| --- | --- |
| 文档编号 | 10 |
| 版本 | v1.0（2026-12-11） |
| 配置文件 | `.github/workflows/ci.yml`（150 行） |
| 流水线名称 | `CI` |
| Python 版本 | 3.11（`env.PYTHON_VERSION`） |
| 作业数 | 4（`lint` → `unit-test` → `integration-test` → `docker-build`） |

## 1. 设计目标

1. **快速失败**：静态检查先于测试，格式或语法问题在 1 分钟内暴露，不浪费测试机时。
2. **分层验证**：单元测试不依赖外部服务；集成测试用真实 MySQL；镜像构建验证交付物可运行。
3. **门禁前置**：覆盖率低于 80% 直接失败，不进入后续作业。
4. **可复现**：CI 与本机使用同一套配置（`pyproject.toml`、`Makefile`、`requirements-dev.txt`），本地绿则 CI 绿。
5. **成本可控**：并发重复推送自动取消旧运行；镜像构建使用 GitHub Actions 缓存。

## 2. 触发条件

| 事件 | 分支 | 说明 |
| --- | --- | --- |
| `push` | `main`、`develop` | 主线与集成分支推送即验证 |
| `pull_request` | `main`、`develop` | 合并前强制验证 |

并发控制：

```yaml
concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true
```

同一分支有新推送时取消尚未完成的旧运行，避免为过期提交浪费机时。

## 3. 作业编排

```text
lint ──needs──► unit-test ──needs──► integration-test ──needs──► docker-build
```

串行依赖的原因：镜像构建最昂贵，只有前三关全绿才值得构建；集成测试依赖单元测试通过，避免在必然失败的分支上启动 MySQL 服务。

| 作业 | 名称 | 运行环境 | 主要动作 | 失败即阻断 |
| --- | --- | --- | --- | --- |
| `lint` | 静态检查（ruff + black） | `ubuntu-latest` + Python 3.11 | `ruff check .`、`black --check .` | 是 |
| `unit-test` | 单元测试 + 覆盖率 | 同上 | `pytest -m "not integration" --cov --cov-report=term-missing --cov-report=xml:coverage.xml` | 是 |
| `integration-test` | 集成测试（真实 MySQL 8） | 同上 + `mysql:8.0` service | `pytest -m integration -ra` | 是 |
| `docker-build` | 镜像构建 | 同上 + buildx | `docker/build-push-action@v6`，`target=runtime`，`tags=library-system:ci` | 是 |

依赖缓存：`actions/setup-python@v5` 配置 `cache: pip`，缓存键取自 `requirements.txt` 与 `requirements-dev.txt`，依赖不变时跳过重复下载。

## 4. 各阶段职责与门禁

### 4.1 `lint` 静态检查

| 项 | 内容 |
| --- | --- |
| 安装 | `pip install -r requirements-dev.txt` |
| 检查 | `ruff check .`（规则集 `E,F,W,I,B,C4,UP`，行宽 100） |
| 格式 | `black --check .`，任何差异即失败 |
| 本地等价 | `make lint` |

### 4.2 `unit-test` 单元测试与覆盖率

| 项 | 内容 |
| --- | --- |
| 选择器 | `-m "not integration"`，排除集成标记 |
| 覆盖率 | `--cov`（`branch = true`，`source = service/mapper/common`） |
| 门禁 | `pyproject.toml` 中 `fail_under = 80`，低于阈值 pytest 退出码非 0 |
| 产物 | `coverage.xml`，以 artifact `coverage-xml` 上传（`if-no-files-found: warn`） |
| 实测 | 166 passed、1 skipped；覆盖率 84.07% |
| 本地等价 | `make test` / `make coverage` |

### 4.3 `integration-test` 集成测试

| 项 | 内容 |
| --- | --- |
| 服务容器 | `mysql:8.0`，端口映射 `3306:3306` |
| 服务凭据 | `MYSQL_ROOT_PASSWORD=ci_root_password`、`MYSQL_DATABASE=library_test` |
| 健康检查 | `mysqladmin ping -h 127.0.0.1 -uroot -pci_root_password --silent`，间隔 10s、超时 5s、重试 10 次 |
| 环境变量 | `LIBRARY_DB_HOST=127.0.0.1`、`LIBRARY_DB_PORT=3306`、`LIBRARY_DB_USER=root`、`LIBRARY_DB_PASSWORD=ci_root_password`、`LIBRARY_DB_NAME=library_test`、`LIBRARY_TEST_DB_NAME=library_test` |
| 就绪等待 | 30 次循环 `mysqladmin ping`，每次间隔 2s，避免服务启动延迟导致误失败 |
| 执行 | `pytest -m integration -ra` |
| 实测 | 15 passed |
| 本地等价 | `make test-integration` |

说明：CI 中的库名为 `library_test`（云上由 service 创建），本地集成测试使用独立库 `library_db_test`；两者的隔离原则一致——只在测试库内建表与写数据，不触碰演示库 `library_db`。

### 4.4 `docker-build` 镜像构建

| 项 | 内容 |
| --- | --- |
| 构建器 | `docker/setup-buildx-action@v3` |
| 构建动作 | `docker/build-push-action@v6`：`context=.`、`target=runtime`、`push=false`、`load=true`、`tags=library-system:ci` |
| 缓存 | `cache-from: type=gha`、`cache-to: type=gha,mode=max` |
| 验证 | 输出镜像 `Config.User` 与 `Config.Healthcheck`，断言 `Config.User == appuser` |
| 实测 | 本机构建 `--target test` 与 `runtime` 均成功，运行容器状态 `Up (healthy)` |
| 本地等价 | `make docker-build` |

`target=runtime` 而非 `test` 是有意选择：CI 的单元测试已在 `unit-test` 作业完成，镜像作业只验证最终运行镜像可被正确构建且安全基线（非 root 用户、健康检查）存在。

## 5. 质量门禁汇总

| 门禁 | 阈值 | 所在阶段 | 失败表现 |
| --- | --- | --- | --- |
| ruff 零告警 | 100% | `lint` | 作业红，后续不执行 |
| black 零差异 | 100% | `lint` | 同上 |
| 单元测试通过 | 全部 | `unit-test` | 同上 |
| 覆盖率 | ≥ 80% | `unit-test` | pytest 非零退出 |
| 集成测试通过 | 全部 | `integration-test` | 作业红，不构建镜像 |
| 镜像可构建 | 成功 | `docker-build` | 作业红 |
| 镜像运行用户 | `appuser` | `docker-build` | 断言失败 |
| 镜像健康检查存在 | 存在 | `docker-build` | 输出为空即人工复核 |

## 6. 与本地开发的一致性

| 动作 | 本地命令 | CI 对应 | 一致性保障 |
| --- | --- | --- | --- |
| 静态检查 | `make lint` | `lint` 作业 | 同一 `pyproject.toml` 配置 |
| 单元测试 | `make test` | `unit-test` 作业 | 同一 pytest 选择器与覆盖率门禁 |
| 集成测试 | `make test-integration` | `integration-test` 作业 | 通过环境变量注入库连接 |
| 镜像构建 | `make docker-build` | `docker-build` 作业 | 同一 Dockerfile 与 target |

CI 不引入本地无法复现的隐藏步骤，任何 CI 失败都应能在本机用对应 `make` 目标重现。

## 7. 构建产物与环境变量

| 产物 | 去向 | 保留策略 |
| --- | --- | --- |
| `coverage.xml` | Actions artifact `coverage-xml` | 按仓库默认保留期 |
| 镜像 `library-system:ci` | 仅构建，不推送（`push: false`） | 随 runner 销毁 |

必需密钥：当前流水线**不需要任何仓库 Secret**，MySQL 测试口令为 CI 内固定值（非生产凭据）。生产凭据的管理要求见 `docs/13-安全规范.md`。

## 8. 服务器部署阶段（暂缓，仅预留配置位）

按全局规划，服务器部署**暂缓实施**，本文档只固化接口位，不提供可执行的生产部署流水线。

预留位置与说明：

| 预留项 | 位置 | 现状 | 未来接入方式 |
| --- | --- | --- | --- |
| 部署作业 | `.github/workflows/ci.yml` 之后新增独立工作流（建议 `deploy.yml`） | 未创建 | 依赖 `docker-build` 成功后触发，仅允许 `main` 分支 |
| 镜像推送 | `docker/build-push-action` 增加 `push: true` 与 `tags: <registry>/library-system:<version>` | `push: false` | 需配置镜像仓库地址与登录凭据 |
| 环境凭据 | 仓库 Secrets / Environment Secrets | 未配置 | 需 `REGISTRY_USERNAME`、`REGISTRY_TOKEN`、目标主机或集群凭据 |
| 目标环境 | 服务器或容器平台 | 未确定 | 需先确定部署形态（单机 compose / K8s）与网络方案 |
| 生产数据库 | 外部 MySQL 或 compose 内 MySQL | 仅有本地演示实例 | 需独立的库、账号与备份策略（见 `docs/11-容器化与运维手册.md`） |
| 发布校验 | 健康检查 `/_stcore/health` | 本机已验证返回 200 | 部署后自动探测，失败即回滚 |
| 回滚 | 镜像标签回退 | 未实现 | 保留上一版本镜像标签，按 `docs/12-版本发布与变更管理.md` 回滚流程执行 |

暂缓原因与风险：生产部署涉及服务器权限、域名、证书、生产数据与凭据管理，均未具备；在缺失这些前提时编写部署作业只会在 CI 中留下必然失败的红色流水线，因此明确不实现，仅保留上述接入点。

## 9. 后续演进建议

| 优先级 | 事项 | 触发条件 |
| --- | --- | --- |
| 高 | 引入 `deploy.yml`（镜像推送 + 远程部署 + 健康探测） | 服务器与镜像仓库就绪 |
| 中 | 集成测试改用 Testcontainers 或 compose 起库，替代 CI service 固定端口 | 需要并行多套测试时 |
| 中 | 覆盖率报告接入 PR 注释或 Codecov | 需要观察趋势与增量覆盖率 |
| 低 | 增加依赖漏洞扫描（`pip-audit`）到 `lint` 作业 | 进入生产交付前必须启用 |
| 低 | 增加 `docs/` 链接与拼写检查 | 文档数量进一步增长后 |
