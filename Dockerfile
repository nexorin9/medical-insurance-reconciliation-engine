# 医保三账不合归因引擎 - Docker 镜像
# 基于 Python 3.11 slim 版本，减小镜像体积

FROM python:3.11-slim

# 设置工作目录
WORKDIR /app

# 安装构建依赖（用于编译某些 Python 包）
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# 复制依赖文件
COPY requirements.txt .

# 安装依赖
RUN pip install --no-cache-dir -r requirements.txt

# 复制项目文件
COPY . .

# 创建必要的目录
RUN mkdir -p data logs output

# 设置环境变量（可选）
ENV PYTHONUNBUFFERED=1

# 入口命令：python -m src
ENTRYPOINT ["python", "-m", "src"]

# 默认参数：显示帮助
CMD ["--help"]
