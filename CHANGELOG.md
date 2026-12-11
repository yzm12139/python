---
AIGC:
    Label: "1"
    ContentProducer: 001191440300708461136T1XGW3
    ProduceID: f1bb54dc2669b893f43a81fef538973d_2ac6894af52b11f195f5525400f8a581
    ReservedCode1: 3k+50fIQJemyCjkX7v/3dF/g3xVkfpgOLOVX0U369vht2NIbjfpxxJZtP2IJJvG31Xa6uhPPYgXOAzkHSgbKEXOWAEKBjAWwDU8/LlLRbFVvPzIoE+hd4hp3s4brhBRjmsaRBBt7JbsaAN3uh9aRbD0uW4UjrgTmI04yy88toBBBQAcRmhf4NJNdrek=
    ContentPropagator: 001191440300708461136T1XGW3
    PropagateID: f1bb54dc2669b893f43a81fef538973d_2ac6894af52b11f195f5525400f8a581
    ReservedCode2: 3k+50fIQJemyCjkX7v/3dF/g3xVkfpgOLOVX0U369vht2NIbjfpxxJZtP2IJJvG31Xa6uhPPYgXOAzkHSgbKEXOWAEKBjAWwDU8/LlLRbFVvPzIoE+hd4hp3s4brhBRjmsaRBBt7JbsaAN3uh9aRbD0uW4UjrgTmI04yy88toBBBQAcRmhf4NJNdrek=
---

# Changelog

本文件记录本项目的所有重要变更。

格式遵循 [Keep a Changelog 1.1.0](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [Semantic Versioning 2.0.0](https://semver.org/lang/zh-CN/)。

## [Unreleased]

### Added

- 预留：密码哈希算法升级（PBKDF2 / bcrypt / argon2id）与平滑迁移方案，详见 `docs/13-安全规范.md` S-01。
- 预留：依赖漏洞扫描（`pip-audit`）接入 CI `lint` 作业，详见 S-05。

### Changed

- 预留：交付环境使用仅授权 `library_db` 的专用数据库账号替代 `root`，详见 S-02。

## [0.1.0] - 2026-12-11

首个可运行版本：在已跑通的 demo 之上补齐企业级研发流程（文档体系、Git 规范、自动化测试、CI、容器化）。

### Added

- **业务功能**：图书借阅全链路，含认证与用户管理、图书与分类管理、借出与归还、逾期标记、借阅统计（按月趋势、热门图书、读者排行）、Excel 批量导入导出与模板下载。
- **架构分层**：展示层（`app.py` + `ui/`）、业务逻辑层（`service/`）、数据访问层（`mapper/`）、基础设施层（`common/` + `config.py`），禁止反向调用。
- **数据库设计**：四表 `user`、`category`、`book`、`borrow_record` 与视图 `v_active_borrow`，字符集 `utf8mb4` / `utf8mb4_general_ci`，含唯一键、外键删除策略、检查约束与查询索引。
- **测试体系**：`tests/` 下 166 个单元用例（fake mapper 驱动，不依赖数据库）与 15 个集成用例（真实 MySQL，独立库 `library_db_test`，每例重建 schema 与种子数据）。
- **质量配置**：`pyproject.toml` 统一 pytest、coverage（分支覆盖、`fail_under = 80`）、ruff（`E,F,W,I,B,C4,UP`）、black（行宽 100）配置；`requirements-dev.txt` 声明开发依赖。
- **工程入口**：`Makefile` 提供 `help`、`install`、`venv`、`test`、`test-integration`、`test-all`、`lint`、`format`、`coverage`、`docker-build`、`docker-test`、`up`、`down`、`logs`、`clean`。
- **CI 流水线**：`.github/workflows/ci.yml` 四作业串行（`lint` → `unit-test` → `integration-test` → `docker-build`），含并发取消、pip 缓存、覆盖率产物上传、`mysql:8.0` 服务与健康等待、buildx 构建缓存、镜像用户与健康检查断言。
- **容器化**：三阶段 `Dockerfile`（`builder` / `test` / `runtime`），运行镜像以非 root 用户 `appuser`（UID/GID 10001）启动，内置 `/_stcore/health` 健康检查；`docker-compose.yml` 编排 `db` + `app`，含数据库字符集与时区参数、初始化脚本挂载、命名卷 `library_mysql_data`、`library-net` 网络、`service_healthy` 依赖；`.env.example` 提供环境变量模板，`.dockerignore` 精简构建上下文。
- **文档体系**：`docs/01` 至 `docs/13` 共 13 篇工程文档（概览与索引、需求规格、概要设计、详细设计、数据库设计、接口契约、编码规范、Git 工作流、测试计划与报告、CI/CD 设计、容器化与运维、版本发布与变更管理、安全规范）。
- **协作配套**：`README.md`、`CHANGELOG.md`、`CONTRIBUTING.md`、`SECURITY.md`、`VERSION`、`.github/PULL_REQUEST_TEMPLATE.md`、`.github/ISSUE_TEMPLATE/bug_report.md`、`.github/ISSUE_TEMPLATE/feature_request.md`、`.github/CODEOWNERS`。

### Changed

- `common/db.py` 统一异常语义：连接失败与 SQL 执行失败转 `DbError`，唯一键冲突转 `DuplicateError`（此前一律包装为 `DbError`，界面只能提示"数据库异常"）。
- `sql/schema.sql`、`sql/init_data.sql` 补充 `SET NAMES utf8mb4;`，修复容器初始化时中文双重编码与语句解析失败（曾报 1064 语法错误）。
- `Dockerfile` 的 `test` 阶段同时复制 `requirements.txt` 与 `requirements-dev.txt`，修复因 `-r` 引用缺失导致的构建失败。
- `Dockerfile` 移除需要联网拉取构建前端的 `# syntax=docker/dockerfile:1.7` 指令，并将基础镜像、pip 源参数化为 `PYTHON_IMAGE`、`PIP_INDEX_URL`。
- `pyproject.toml` 修正错误键 `endexcludes` 为 `extend-exclude`，恢复排除目录与覆盖率的正确统计口径。
- 全仓按 black 格式化，`ruff` 与 `black` 全量通过。

### Fixed

- 重复用户名、重复 ISBN 等唯一约束冲突的提示语义错误（用户侧不可理解）。
- 初始化脚本在 `latin1` 解析下造成的中文乱码与初始化中断。
- 镜像内测试阶段缺少运行依赖导致的构建失败。

### Security

- 登录失败统一提示"账号或密码错误"，不区分账号不存在与密码错误，降低账号枚举风险。
- 密码采用"每用户独立随机盐 + SHA-256"存储，界面不回显、日志不记录明文。
- 所有 SQL 参数化，禁止字符串拼接；容器以非 root 用户运行。
- 已知安全差距（单轮 SHA-256、root 连接、无 HTTPS 等）已如实登记于 `docs/13-安全规范.md` 第 8 节，未在此版本闭环。

### 提交记录

本版本对应 5 次语义化提交：

| 提交 | 说明 |
| --- | --- |
| `8769d7f` | `chore: 初始化图书借阅管理系统工程(demo 版)` |
| `cd7e853` | `test: 补充 Service 层单元测试与真实 MySQL 集成测试` |
| `6aeb932` | `build: 增加多阶段镜像构建与 compose 编排` |
| `451354f` | `chore: 新增 Makefile 命令入口与 GitHub Actions CI 流水线` |
| `ef8cee2` | `fix: 统一重复键异常语义、修正初始化脚本字符集并格式化全仓` |

文档体系与根目录配套文件随后以 3 次提交交付：`docs: 补齐企业研发流程文档 01-13`、`docs: 重写 README 并补充变更、贡献与安全说明`、`chore(github): 增加 PR 与 Issue 模板及 CODEOWNERS`。

### 已知问题

- `library_mysql_data` 数据卷若在字符集修复前初始化，卷内中文可能仍为乱码；重建数据卷会删除全部数据，需授权后执行（见 `docs/11-容器化与运维手册.md` §6.3）。
- 服务器部署暂缓，无生产环境发布记录；CI 中仅预留部署接入位。
- 未执行压力测试，不提供 QPS、并发数、响应时间等指标。

[Unreleased]: https://example.com/compare/v0.1.0...HEAD
[0.1.0]: https://example.com/releases/tag/v0.1.0
*（内容由AI生成，仅供参考）*
