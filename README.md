---
AIGC:
    Label: "1"
    ContentProducer: 001191440300708461136T1XGW3
    ProduceID: f1bb54dc2669b893f43a81fef538973d_29c09777f52b11f1b65e52540072b1e8
    ReservedCode1: b7mMljf/RnAy2fWPFZQS1TAIKNPfwJ/HidLVSAcH1FR3Rc9Z/D7yWzdxWiTBo7pCkSOtanBSr236AM52eydQIZdbhjhScA1DsOT43ki5d3JyDRSeQ555DezRTBMCt4mGhtPxVNXpDjj+ZmxD5uJL4AlKi2+YqyCJoHjug5Qyls67NBNantA6yKRXVRw=
    ContentPropagator: 001191440300708461136T1XGW3
    PropagateID: f1bb54dc2669b893f43a81fef538973d_29c09777f52b11f1b65e52540072b1e8
    ReservedCode2: b7mMljf/RnAy2fWPFZQS1TAIKNPfwJ/HidLVSAcH1FR3Rc9Z/D7yWzdxWiTBo7pCkSOtanBSr236AM52eydQIZdbhjhScA1DsOT43ki5d3JyDRSeQ555DezRTBMCt4mGhtPxVNXpDjj+ZmxD5uJL4AlKi2+YqyCJoHjug5Qyls67NBNantA6yKRXVRw=
---

# 图书借阅管理系统（library_system）

基于 Python 3.11 + Streamlit + MySQL 8.0 的图书借阅管理系统，采用四层架构（展示层 / 业务逻辑层 / 数据访问层 / 基础设施层），配套完整的企业级研发流程：单元与集成测试、覆盖率门禁、静态检查、CI 流水线、多阶段容器镜像与 compose 编排、全套工程文档。

当前版本：`0.1.0`（见 [VERSION](VERSION)）

## 1. 功能概览

| 模块 | 能力 |
| --- | --- |
| 认证与用户 | 注册、登录、修改密码、管理员创建/编辑/重置/删除用户 |
| 图书管理 | 图书新增、修改、删除、详情、按关键词与分类检索、库存展示 |
| 分类管理 | 分类列表、按名称自动创建或复用、分类下图书统计 |
| 借阅管理 | 借出、归还、逾期标记、本人借阅记录、全量借阅记录、借阅统计 |
| 统计分析 | 借阅趋势（按月）、热门图书榜、读者借阅排行 |
| Excel 处理 | 批量导入图书（模板校验、整批全或无）、导出图书与借阅记录、下载导入模板 |

角色与权限：`admin`（管理员）负责图书维护、借出与归还、用户管理、导入导出；`reader`（读者）可检索图书、查看本人借阅记录与统计、修改本人密码。借出与归还均需管理员操作。

## 2. 架构

```text
┌─────────────────────────────────────────────────┐
│ 展示层  app.py + ui/                             │
│   登录页 / 图书检索 / 借还办理 / 统计报表 / 用户管理 │
└───────────────────┬─────────────────────────────┘
                    │ 仅调用 Service，捕获 BizError 展示 message
┌───────────────────▼─────────────────────────────┐
│ 业务逻辑层  service/                             │
│   AuthService / BookService / BorrowService      │
│   ExcelService                                   │
│   参数校验 · 权限守卫 · 事务编排 · 异常转换         │
└───────────────────┬─────────────────────────────┘
                    │ 构造函数注入 Mapper
┌───────────────────▼─────────────────────────────┐
│ 数据访问层  mapper/                              │
│   UserMapper / BookMapper / BorrowMapper         │
│   参数化 SQL · 结果字典映射                       │
└───────────────────┬─────────────────────────────┘
                    │
┌───────────────────▼─────────────────────────────┐
│ 基础设施层  common/ + config.py                  │
│   连接与事务(get_cursor) · 异常体系 · 常量配置      │
└───────────────────┬─────────────────────────────┘
                    │ pymysql
              ┌─────▼─────┐
              │ MySQL 8.0 │  user / category / book / borrow_record
              │           │  视图 v_active_borrow
              └───────────┘
```

分层规则：只允许自上而下调用，禁止反向依赖；SQL 只出现在 `mapper/` 与 `common/db.py`；事务边界统一由 `common/db.py` 的 `get_cursor(commit=True)` 管理。

## 3. 快速开始

### 3.1 本机运行（连接已有 MySQL）

```bash
# 1. 准备虚拟环境
python -m venv .venv && source .venv/bin/activate

# 2. 安装依赖
pip install -r requirements-dev.txt

# 3. 初始化数据库（需要本机 MySQL 8.0）
mysql -uroot -p < sql/schema.sql
mysql -uroot -p < sql/init_data.sql

# 4. 配置连接（按实际环境修改）
export LIBRARY_DB_HOST=127.0.0.1
export LIBRARY_DB_PORT=3306
export LIBRARY_DB_USER=root
export LIBRARY_DB_PASSWORD=<你的口令>
export LIBRARY_DB_NAME=library_db

# 5. 启动
streamlit run app.py
```

默认地址 `http://127.0.0.1:8501`。

### 3.2 容器一键启动（推荐）

```bash
cp .env.example .env        # 填入 MYSQL_ROOT_PASSWORD
docker compose up -d --build
docker compose ps           # app 应为 Up (healthy)
```

- 应用：`http://127.0.0.1:${APP_PORT:-8501}`
- 数据库：宿主 `${MYSQL_PORT:-3307}` → 容器 3306
- 健康检查：`curl http://127.0.0.1:8501/_stcore/health` 返回 200 即正常

若本机 8501 被占用：`APP_PORT=8599 docker compose up -d`，访问 `http://127.0.0.1:8599`（容器内仍为 8501）。

演示账号（由 `sql/init_data.sql` 预置）：`admin` / `reader01` / `reader02`，口令为演示值，仅供本地演示，交付环境必须重建或改密。

## 4. 目录结构

```text
library_system/
├── app.py                    # 入口：会话状态、页面分发
├── config.py                 # 常量与数据库配置
├── common/
│   ├── db.py                 # 连接、游标、事务、异常转换
│   └── exceptions.py         # BizError 及业务异常子类
├── mapper/                   # 数据访问层
│   ├── user_mapper.py
│   ├── book_mapper.py
│   └── borrow_mapper.py
├── service/                  # 业务逻辑层
│   ├── auth_service.py
│   ├── book_service.py
│   ├── borrow_service.py
│   └── excel_service.py
├── ui/                       # 页面渲染
├── sql/
│   ├── schema.sql            # 建库建表与视图
│   └── init_data.sql         # 种子数据
├── tests/                    # 单元测试与集成测试
│   ├── conftest.py, fakes.py
│   └── test_*.py
├── docs/                     # 工程文档（01-13）
├── .github/
│   ├── workflows/ci.yml
│   ├── ISSUE_TEMPLATE/
│   ├── PULL_REQUEST_TEMPLATE.md
│   └── CODEOWNERS
├── Dockerfile                # builder / test / runtime 三阶段
├── docker-compose.yml        # db + app 编排
├── Makefile                  # 工程命令入口
├── pyproject.toml            # pytest / coverage / ruff / black 配置
├── requirements.txt          # 运行依赖
├── requirements-dev.txt      # 开发与测试依赖
├── CHANGELOG.md  CONTRIBUTING.md  SECURITY.md  VERSION
└── README.md
```

## 5. 常用命令

| 目的 | 命令 |
| --- | --- |
| 查看全部命令 | `make help` |
| 安装依赖 | `make install` |
| 单元测试 + 覆盖率门禁 | `make test` |
| 集成测试（真实 MySQL） | `make test-integration` |
| 单元 + 集成 | `make test-all` |
| 静态检查 | `make lint` |
| 自动格式化 | `make format` |
| 覆盖率报告 | `make coverage` |
| 构建镜像 | `make docker-build` |
| 镜像内测试 | `make docker-test` |
| 启动编排 | `make up` |
| 停止编排 | `make down` |
| 查看日志 | `make logs` |

集成测试需要独立测试库，不触碰演示库：

```bash
LIBRARY_DB_NAME=library_db_test make test-integration
```

## 6. 质量现状（实测）

| 指标 | 结果 |
| --- | --- |
| 单元测试 | 166 passed，1 skipped（集成的模块级保护跳过） |
| 集成测试 | 15 passed（真实 MySQL，独立库 `library_db_test`，每例重建 schema 与种子数据） |
| 覆盖率 | 84.07%（619 statements / 101 missed / 172 branches），门禁 80% |
| 分模块覆盖率 | borrow_service 100%、auth_service 98.63%、book_service 98.31%、excel_service 97.79% |
| 静态检查 | `ruff check .`：All checks passed；`black --check .`：27 files unchanged |
| 镜像构建 | 三阶段构建成功，`--target test` 镜像内完成 166 个测试，覆盖率 84.07% |
| 运行镜像 | `User=appuser`，健康检查已内置，容器状态 `Up (healthy)`，`/_stcore/health` 返回 200 |
| 编排验证 | `docker compose config` 通过，db→app 健康依赖生效，外部探测返回 200 |

未实测项（不编造指标）：并发压力、QPS、响应时间分布、线上流量。服务器部署暂缓。

## 7. 文档索引

| 编号 | 文档 | 内容 |
| --- | --- | --- |
| 01 | [项目概览与文档索引](docs/01-项目概览与文档索引.md) | 项目定位、能力清单、文档地图、阅读路径 |
| 02 | [需求规格说明书](docs/02-需求规格说明书.md) | 功能与非功能需求、用例、验收标准、追踪矩阵 |
| 03 | [概要设计说明书](docs/03-概要设计说明书.md) | 架构分层、模块划分、部署视图 |
| 04 | [详细设计说明书](docs/04-详细设计说明书.md) | 关键类与方法、借还时序、异常与事务策略 |
| 05 | [数据库设计说明书](docs/05-数据库设计说明书.md) | ER 描述、四表字段与索引、视图、字符集 |
| 06 | [接口契约文档](docs/06-接口契约文档.md) | Service 层全部公开方法、入参出参、异常约定 |
| 07 | [编码规范](docs/07-编码规范.md) | 命名、分层职责、SQL 参数化、日志、异常、注释 |
| 08 | [Git 工作流与提交规范](docs/08-Git工作流与提交规范.md) | 分支模型、Conventional Commits、评审清单、合并策略 |
| 09 | [测试计划与测试报告](docs/09-测试计划与测试报告.md) | 分层测试策略、用例矩阵、真实执行数据 |
| 10 | [CI/CD 流水线设计](docs/10-CICD流水线设计.md) | 质量门禁、各阶段职责（部署段暂缓） |
| 11 | [容器化与运维手册](docs/11-容器化与运维手册.md) | 镜像构建、compose 编排、健康检查、备份恢复 |
| 12 | [版本发布与变更管理](docs/12-版本发布与变更管理.md) | SemVer、CHANGELOG 规则、回滚方案 |
| 13 | [安全规范](docs/13-安全规范.md) | 密钥管理、密码存储、越权防护、依赖漏洞 |

配套文件：[CHANGELOG.md](CHANGELOG.md)、[CONTRIBUTING.md](CONTRIBUTING.md)、[SECURITY.md](SECURITY.md)、[VERSION](VERSION)。

## 8. 技术栈

| 项 | 选型 | 版本/说明 |
| --- | --- | --- |
| 语言 | Python | 3.11 |
| 界面 | Streamlit | 多页函数式组织 |
| 数据库 | MySQL | 8.0，`utf8mb4` / `utf8mb4_general_ci` |
| 驱动 | PyMySQL | 参数化 SQL，无 ORM |
| 测试 | pytest + pytest-cov | 单元 `/` 集成分层标记 |
| 质量 | ruff + black | 行宽 100，规则 `E,F,W,I,B,C4,UP` |
| CI | GitHub Actions | lint → unit-test → integration-test → docker-build |
| 容器 | Docker + Docker Compose | 多阶段构建，非 root 运行 |

## 9. 范围与边界

1. 服务器部署**暂缓**：CI 仅预留部署接入位，不产出可执行的生产部署流水线（见 `docs/10` 第 8 节）。
2. 代码拉取使用 Trae：仓库克隆与本地打开不依赖本 README 的脚本。
3. 数据库结构变更须同步 `sql/` 脚本与 `docs/05`，破坏性操作必须授权后执行。
4. 安全能力现状为"内网演示可用"，未达公网生产要求，差距清单见 `docs/13` 第 8 节。

## 10. 许可与致谢

本工程为教学与演示用途的实践项目，未附带开源许可证文件；如需对外分发，请先补充 LICENSE 并确认依赖许可证兼容性。
*（内容由AI生成，仅供参考）*
