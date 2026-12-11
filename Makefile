# ============================================================
# 图书借阅管理系统 开发命令入口
# 常用：make install / make test / make lint / make coverage
# 变量均可在命令行覆盖，例如：
#   make coverage PYTHON=/path/to/venv/bin/python
#   make docker-build DOCKER=/Applications/Docker.app/Contents/Resources/bin/docker
# ============================================================

PYTHON      ?= python3
PIP         ?= $(PYTHON) -m pip
DOCKER      ?= docker
COMPOSE     ?= $(DOCKER) compose
IMAGE       ?= library-system
TAG         ?= local
VENV_DIR    ?= .venv

.DEFAULT_GOAL := help
.PHONY: help install test test-integration test-all lint format coverage docker-build docker-test up down logs clean

help:  ## 显示可用命令
	@awk 'BEGIN {FS = ":.*##"} /^[a-zA-Z_-]+:.*##/ {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install:  ## 安装运行与开发依赖（含 pytest / ruff / black）
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements-dev.txt

venv:  ## 创建本地虚拟环境并安装依赖
	$(PYTHON) -m venv $(VENV_DIR)
	$(VENV_DIR)/bin/python -m pip install --upgrade pip
	$(VENV_DIR)/bin/python -m pip install -r requirements-dev.txt

test:  ## 运行单元测试（不依赖数据库）
	$(PYTHON) -m pytest -m "not integration"

test-integration:  ## 运行集成测试（需真实 MySQL，读取 .env / 环境变量）
	$(PYTHON) -m pytest -m integration

test-all:  ## 运行全部测试（单元 + 集成）
	$(PYTHON) -m pytest

lint:  ## 静态检查与格式校验
	$(PYTHON) -m ruff check .
	$(PYTHON) -m black --check .

format:  ## 自动修复静态检查问题并格式化代码
	$(PYTHON) -m ruff check --fix .
	$(PYTHON) -m black .

coverage:  ## 单元测试 + 覆盖率报告（含 fail_under 门禁）
	$(PYTHON) -m pytest -m "not integration" \
		--cov --cov-report=term-missing --cov-report=xml:coverage.xml

docker-build:  ## 构建运行镜像
	$(DOCKER) build --target runtime -t $(IMAGE):$(TAG) .

docker-test:  ## 构建并执行镜像内测试阶段
	$(DOCKER) build --target test -t $(IMAGE):test .

up:  ## 启动 MySQL 与应用容器
	$(COMPOSE) up -d --build

down:  ## 停止并移除容器（保留数据卷）
	$(COMPOSE) down

logs:  ## 查看应用日志
	$(COMPOSE) logs -f app

clean:  ## 清理本地测试与缓存产物
	rm -rf .pytest_cache .ruff_cache htmlcov coverage.xml .coverage
	find . -name "__pycache__" -type d -prune -exec rm -rf {} +
