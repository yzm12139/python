# 08 Git 工作流与提交规范

| 项目 | 内容 |
| --- | --- |
| 文档编号 | 08 |
| 版本 | v1.0（2026-12-11） |
| 分支主线 | `main` |
| 提交规范 | Conventional Commits 1.0.0 |
| 当前状态 | 工作区干净，已有 5 次语义化提交 |

## 1. 分支模型

采用精简的 Trunk-based + 短生命周期特性分支模型，适配单人/小团队协作与 CI 门禁。

| 分支 | 用途 | 生命周期 | 保护策略 |
| --- | --- | --- | --- |
| `main` | 唯一长期分支，始终可构建、可运行、测试全绿 | 永久 | 禁止直接 `push`，需 PR + CI 通过 + 至少 1 人评审 |
| `feature/<scope>-<summary>` | 新功能（如 `feature/borrow-renew`） | 合并后删除 | 从 `main` 切出，保持短小 |
| `fix/<scope>-<summary>` | 缺陷修复（如 `fix/duplicate-error-semantic`） | 合并后删除 | 同上 |
| `chore/<summary>` | 构建、依赖、配置、文档等非功能性改动 | 合并后删除 | 同上 |
| `release/<version>` | 发布准备（可选），只在需要冻结时启用 | 发布后删除 | 仅修复阻塞发布的缺陷 |

分支命名规则：全小写，`/` 分隔类型与范围，`-` 分词，不使用中文与空格。

## 2. 日常开发流程

```bash
# 1. 同步主线
git switch main && git pull --ff-only

# 2. 建特性分支
git switch -c feature/borrow-renew

# 3. 开发并自检
make format && make lint && make test

# 4. 分批提交（小步、单一目的）
git add service/borrow_service.py tests/test_borrow_service.py
git commit -m "feat(borrow): 支持借阅续期 30 天"

# 5. 推送并开 PR
git push -u origin feature/borrow-renew
```

提交前自检清单（必须全部满足）：

1. `make lint` 通过（ruff 无告警、black 无差异）。
2. `make test` 通过（单元测试 + 覆盖率 ≥ 80%）。
3. 若改动涉及数据库，`make test-integration` 通过。
4. 若改动涉及容器或依赖，`make docker-build` 通过。
5. 改动对应文档已同步（见 `docs/01-项目概览与文档索引.md` 的文档-代码映射）。

## 3. 提交信息规范（Conventional Commits）

### 3.1 格式

```text
<type>(<scope>): <subject>
<空行>
[body]
<空行>
[footer]
```

| 字段 | 规则 |
| --- | --- |
| `type` | 必填，见 §3.2 |
| `scope` | 建议填写，取模块名：`auth`、`book`、`borrow`、`excel`、`db`、`ui`、`test`、`build`、`ci`、`docs` |
| `subject` | 必填，中文或英文均可，动词开头，不超过 50 字，句末不加句号 |
| `body` | 说明"为什么改"与影响范围，每行不超过 72 字 |
| `footer` | 关联 Issue（`Refs #12`）、破坏性变更（`BREAKING CHANGE: ...`） |

### 3.2 type 取值

| type | 含义 | 触发场景 |
| --- | --- | --- |
| `feat` | 新增功能 | 新增业务能力、新增接口 |
| `fix` | 缺陷修复 | 修正逻辑错误、异常语义、字符集等问题 |
| `docs` | 文档 | 新增或修改 `docs/`、README、模板 |
| `test` | 测试 | 新增/调整测试用例与夹具 |
| `build` | 构建与依赖 | Dockerfile、compose、依赖清单 |
| `ci` | 持续集成 | `.github/workflows/`、质量门禁配置 |
| `chore` | 杂项 | 初始化、目录调整、非功能性脚本 |
| `refactor` | 重构 | 不改变外部行为的结构调整 |
| `perf` | 性能优化 | 索引、SQL、缓存优化 |
| `revert` | 回滚 | 撤销既有提交，body 写明被撤销的 commit |

### 3.3 真实提交记录（工程现状）

| 提交 | 信息 | 说明 |
| --- | --- | --- |
| `8769d7f` | `chore: 初始化图书借阅管理系统工程(demo 版)` | 基线工程 |
| `cd7e853` | `test: 补充 Service 层单元测试与真实 MySQL 集成测试` | 测试体系 |
| `6aeb932` | `build: 增加多阶段镜像构建与 compose 编排` | 容器化 |
| `451354f` | `chore: 新增 Makefile 命令入口与 GitHub Actions CI 流水线` | 工程入口与 CI |
| `ef8cee2` | `fix: 统一重复键异常语义、修正初始化脚本字符集并格式化全仓` | 缺陷修复 |

### 3.4 正反例

合格示例：

```text
fix(db): 捕获 IntegrityError 并转换为 DuplicateError

此前唯一键冲突被统一包装为 DbError，导致界面提示"数据库异常"，
用户无法得知是账号或 ISBN 重复。现在回滚后抛 DuplicateError，
文案可直接展示给用户。

Refs #7
```

不合格示例：

```text
update code          # 无 type、无范围、无信息量
fix bug              # 未说明哪个 bug
feat: 改了很多东西    # 单次提交混杂多个目的
```

## 4. 提交粒度要求

| 要求 | 说明 |
| --- | --- |
| 单一目的 | 一次提交只做一件事；功能与格式化、重构与修缺陷不得混在一起 |
| 可独立构建 | 每个提交后代码应可运行，禁止"中间态不可用"的提交 |
| 代码与测试同提 | 新增功能时测试与实现放在同一提交，避免后续提交补测试 |
| 文档独立提交 | 文档改动单独成提交（`docs:`），便于检索与回溯 |
| 禁止大杂烩 | 一次提交改动文件数原则上不超过 20 个 |

## 5. Code Review 清单

评审人按下表逐项确认，任一项不通过则要求修改。

### 5.1 功能与正确性

- [ ] 改动是否完整实现了 PR 描述的目标，无遗漏分支。
- [ ] 边界条件是否处理：空值、0、超长字符串、非法 ISBN、`stock = 0`、重复归还。
- [ ] 是否引入回归风险，相关测试是否覆盖新增分支。

### 5.2 架构与分层

- [ ] 是否遵守分层调用（UI → Service → Mapper → common），无反向依赖。
- [ ] 业务规则是否放在 Service，SQL 是否只出现在 Mapper。
- [ ] 是否通过构造函数注入依赖，便于测试。

### 5.3 数据与安全

- [ ] SQL 是否全部参数化，无字符串拼接。
- [ ] 写操作是否在 `get_cursor(commit=True)` 事务内，异常路径是否回滚。
- [ ] 权限校验是否在方法首行（`require_admin`），是否存在越权读取他人数据的入口。
- [ ] 是否泄露密码、盐、密钥等敏感信息（代码、日志、错误文案、示例配置）。

### 5.4 规范与可维护性

- [ ] `make lint` 与 `make test` 是否通过（CI 绿色）。
- [ ] 命名、注释、docstring 是否符合 `docs/07-编码规范.md`。
- [ ] 是否有冗余代码、调试输出、被注释掉的旧实现。
- [ ] 是否有硬编码：端口、密码、路径、镜像地址应走配置或环境变量。

### 5.5 文档与变更记录

- [ ] 是否更新了受影响文档（需求、设计、接口契约、数据库设计）。
- [ ] `CHANGELOG.md` 是否需要新增条目。
- [ ] 破坏性变更是否在提交 footer 与 PR 描述中显式标注。

## 6. 合并策略

| 场景 | 策略 | 说明 |
| --- | --- | --- |
| 特性分支合入 `main` | Squash merge（默认） | 压缩为单个语义化提交，保持 `main` 历史线性可读 |
| 需要保留提交粒度的长任务 | Merge commit | 仅当 PR 内每个提交都独立有价值时使用 |
| 个人分支同步 `main` | Rebase | 保持线性，禁止在共享分支上 rebase |
| 回滚 | `git revert <sha>` | 禁止对已推送的 `main` 使用 `reset --hard` |

合并前硬性条件：CI 四个作业（`lint`、`unit-test`、`integration-test`、`docker-build`）全部通过；评审意见已解决；无冲突；PR 描述完整（变更内容、验证方式、影响范围）。

## 7. PR 描述要求

必须包含四节：

1. **变更内容**：做了什么，对应哪条需求/Issue。
2. **验证方式**：执行的命令与真实结果（例如"`make test`：166 passed, 1 skipped；覆盖率 84.07%"）。
3. **影响范围**：受影响的模块、数据库结构、接口签名、部署配置。
4. **回滚方案**：如何撤销，是否需要数据修复。

模板见 `.github/PULL_REQUEST_TEMPLATE.md`。

## 8. 常用命令速查

```bash
git log --oneline -10                          # 查看近期提交
git switch -c fix/<scope>-<summary>            # 新建修复分支
git add -p                                     # 分块暂存，避免误提
git commit -m "fix(borrow): 修正重复归还提示"   # 语义化提交
git push -u origin HEAD                        # 推送并建立上游
git fetch --prune                              # 清理失效远端分支
git revert <sha>                               # 安全回滚
```

禁止操作：对 `main` 强制推送（`push --force`）、对共享分支 `reset --hard`、提交 `.env` 与真实密码、提交 `venv/`、`coverage.xml`、`__pycache__/` 等生成物（`.gitignore` 已覆盖）。
