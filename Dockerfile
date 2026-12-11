# ============================================================
# 图书借阅管理系统 多阶段构建
#   builder : 编译期安装运行依赖到独立虚拟环境 /opt/venv
#   test    : 装入测试依赖并执行单元测试（镜像内自检）
#   runtime : 最小运行镜像，非 root 用户 + 健康检查
# 构建运行镜像：docker build -t library-system:local .
# 构建测试镜像：docker build --target test -t library-system:test .
# ============================================================
# 基础镜像可整体覆盖，便于使用内网/镜像加速源：
#   docker build --build-arg PYTHON_IMAGE=docker.m.daocloud.io/library/python:3.11-slim .
ARG PYTHON_VERSION=3.11
ARG PYTHON_IMAGE=python:${PYTHON_VERSION}-slim
ARG PIP_INDEX_URL=

# ---------- 阶段 1：依赖构建 ----------
FROM ${PYTHON_IMAGE} AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /build

COPY requirements.txt ./
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip setuptools wheel \
    && /opt/venv/bin/pip install ${PIP_INDEX_URL:+--index-url ${PIP_INDEX_URL}} -r requirements.txt

# ---------- 阶段 2：测试 ----------
FROM ${PYTHON_IMAGE} AS test

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

COPY --from=builder /opt/venv /opt/venv

WORKDIR /app

# requirements-dev.txt 通过 -r requirements.txt 引用运行依赖，两者需同时拷入
COPY requirements.txt requirements-dev.txt ./
RUN pip install ${PIP_INDEX_URL:+--index-url ${PIP_INDEX_URL}} -r requirements-dev.txt

COPY . .

# 单元测试不依赖数据库，构建期即完成质量门禁（含覆盖率门禁）
RUN pytest -m "not integration" \
    --cov --cov-report=term-missing --cov-report=xml:coverage.xml

# ---------- 阶段 3：运行 ----------
FROM ${PYTHON_IMAGE} AS runtime

ARG APP_UID=10001
ARG APP_GID=10001

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_SERVER_PORT=8501 \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

RUN groupadd --gid ${APP_GID} appuser \
    && useradd --uid ${APP_UID} --gid ${APP_GID} --create-home \
       --shell /usr/sbin/nologin appuser

COPY --from=builder /opt/venv /opt/venv

WORKDIR /app

COPY --chown=appuser:appuser app.py config.py ./
COPY --chown=appuser:appuser common ./common
COPY --chown=appuser:appuser mapper ./mapper
COPY --chown=appuser:appuser service ./service
COPY --chown=appuser:appuser ui ./ui
COPY --chown=appuser:appuser sql ./sql
COPY --chown=appuser:appuser .streamlit ./.streamlit

USER appuser

EXPOSE 8501

HEALTHCHECK --interval=15s --timeout=5s --start-period=40s --retries=5 \
    CMD ["python", "-c", "import sys,urllib.request;sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health',timeout=3).status==200 else 1)"]

CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
