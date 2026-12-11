# 贡献指南（CONTRIBUTING）

感谢参与本项目。本文档说明本地环境、编码要求、提交规范与评审流程；完整规则见 `docs/07-编码规范.md` 与 `docs/08-Git工作流与提交规范.md`。

## 1. 环境准备

| 步骤 | 命令 |
| --- | --- |
| 获取代码 | 使用 Trae 克隆/打开本仓库 |
| 创建虚拟环境 | `python -m venv .venv && source .venv/bin/activate` |
| 安装开发依赖 | `make install`（等价 `pip install -r requirements-dev.txt`） |
| 初始化数据库 | `mysql -uroot -p < sql/schema.sql && mysql -uroot -p < sql/init_data.sql` |
| 启动应用 | `streamlit run app.py` |

依赖版本以 `requirements.txt`（运行）/ `requirements-dev.txt`（开发测试）为准，不手工升级主版本。

## 2. 开发前

1. 先确认需求属于 `docs/02-需求规格说明书.md` 中的既有需求，或先提 Issue 说明新增需求的必要性。
2. 涉及 Service 接口签名、数据库结构、权限模型的改动，先在设计层面确认（必要时更新 `docs/03`/`docs/04`/`docs/05`/`docs/06`）。
3. 从 `main` 切出短生命周期分支：`feature/<简述>`、`fix/<简述>`、`chore/<简述>`、`docs/<简述>`。

## 3. 编码要求（摘要）

| 项 | 要求 |
| --- | --- |
| 格式化 | black，行宽 100，提交前必须执行 `make format` |
| 静态检查 | ruff（`E,F,W,I,B,C4,UP`，忽略 `E501`），`make lint` 必须零告警 |
| 分层 | 展示层只调 Service；SQL 只在 `mapper/` 与 `common/db.py`；禁止反向依赖 |
| SQL | 全部参数化（`%s`），禁止字符串拼接，禁止 `SELECT *` |
| 异常 | 业务异常继承 `BizError`，界面只展示 `message`；不得把驱动异常直接抛给上层 |
| 权限 | 写操作在方法首行调用 `require_admin(operator)`；本人数据查询必须由后端限制 `user_id` |
| 日志 | 不记录密码、盐、哈希、连接串 |
| 注释 | 公共类与方法必须有 docstring，说明职责与关键约束 |

## 4. 测试要求

| 改动类型 | 最低验证 |
| --- | --- |
| 任意代码改动 | `make lint` + `make test` |
| 涉及 SQL / Mapper / 事务 | 追加 `make test-integration`（需设置 `LIBRARY_DB_NAME=library_db_test`） |
| 涉及镜像 / 编排 | `make docker-build`，必要时 `make docker-test`、`make up` |
| 缺陷修复 | 先补能复现缺陷的用例，再改实现 |

测试分层标记：单元用例标 `@pytest.mark.unit`，集成用例标 `@pytest.mark.integration`。覆盖率门禁 80%，禁止通过 `# pragma: no cover` 规避有效逻辑。

集成测试只允许使用独立测试库，**严禁**指向演示库 `library_db`。

## 5. 提交规范

采用 Conventional Commits：`<type>(<scope>): <subject>`。

| type | 用途 |
| --- | --- |
| `feat` | 新功能 |
| `fix` | 缺陷修复 |
| `docs` | 文档 |
| `test` | 测试 |
| `refactor` | 重构（不改变外部行为） |
| `build` | 构建、镜像、依赖 |
| `ci` | CI 配置 |
| `chore` | 杂项（脚本、配置、格式化） |
| `perf` | 性能优化 |

要求：

- 一个提交只做一件事，避免"功能 + 格式化 + 修 bug"混合提交。
- 主题行不超过 72 字符，使用祈使语气，结尾不加句号。
- 破坏性变更用 `!` 标注（如 `feat(service)!: ...`）并在正文写明迁移方式。
- 每个提交应能独立通过 `make lint` 与 `make test`。

示例：

```text
fix(db): 捕获唯一键冲突并转为 DuplicateError
build(docker): test 阶段同时复制运行与开发依赖清单
docs: 补齐企业研发流程文档 01-13
```

## 6. 提交前自检

- [ ] `make lint` 通过。
- [ ] `make test` 通过，覆盖率不低于 80%。
- [ ] 涉及的集成测试通过。
- [ ] 新增/修改逻辑有用例覆盖，未放宽既有断言。
- [ ] 未提交 `.env`、口令、密钥、日志、临时文件。
- [ ] 文档与代码一致（接口变更同步 `docs/06`，结构变更同步 `docs/05`，行为变更同步 `CHANGELOG.md` 的 `Unreleased`）。

## 7. 评审与合并

1. 提 PR 时使用 `.github/PULL_REQUEST_TEMPLATE.md`，写清变更动机、影响面、验证方式与回滚方式。
2. 至少 1 人评审；涉及接口、数据库、权限的改动需 1 人评审 + 影响面说明。
3. 评审关注点见 `docs/07-编码规范.md` 与 `docs/08-Git工作流与提交规范.md` 的评审清单。
4. 合并策略：Squash merge 到 `main`，合并后删除分支，保持线性历史。
5. CI 未通过不合并；任何门禁不得通过修改阈值强行通过。

## 8. 文档贡献

- 文档编号与文件名保持 `docs/NN-名称.md` 形式，新增文档需在 `docs/01-项目概览与文档索引.md` 与 `README.md` 的文档索引中登记。
- 数据类表述必须来自实测，未验证的指标（QPS、并发、线上流量、响应时间）不得写入文档。
- 涉及安全能力时，已实现与待改进必须分开陈述，不得把建议描述为现状。

## 9. 安全与合规

- 发现安全问题请按 `SECURITY.md` 的渠道反馈，不要公开提 Issue 附细节。
- 禁止提交来源不明的依赖、镜像或代码片段。
- 破坏性操作（删除数据卷、重建数据库、清理镜像）必须获得授权后再执行。

## 10. 行为准则

保持技术讨论聚焦事实与证据：评审意见指出具体文件、行为与复现方式；不针对个人；对不确定的结论明确标注不确定性。
