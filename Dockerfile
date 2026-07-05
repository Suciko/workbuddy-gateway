# 使用官方的、轻量级的 Python 镜像作为基础
FROM docker.m.daocloud.io/library/python:3.11-slim

# 替换为阿里云 Debian 软件源镜像
RUN sed -i 's/deb.debian.org/mirrors.aliyun.com/g' /etc/apt/sources.list.d/debian.sources 2>/dev/null || sed -i 's/deb.debian.org/mirrors.aliyun.com/g' /etc/apt/sources.list

# 安装 Node.js 18
RUN apt-get update && \
    apt-get install -y curl && \
    curl -fsSL https://deb.nodesource.com/setup_18.x | bash - && \
    apt-get install -y nodejs && \
    rm -rf /var/lib/apt/lists/*

# 设置容器内的工作目录
WORKDIR /app

# 复制依赖文件
COPY requirements.txt .

# 安装依赖（使用国内镜像源）
RUN pip install --no-cache-dir -i https://mirrors.aliyun.com/pypi/simple/ -r requirements.txt

# 将项目的所有文件复制到工作目录中
COPY . .

# 转换 entrypoint.sh 换行符（防止 CRLF 问题）
RUN sed -i 's/\r$//' entrypoint.sh

# 安装 gosu，一个轻量级的 su/sudo 替代品，用于在脚本中切换用户
RUN apt-get update && \
    apt-get install -y gosu && \
    rm -rf /var/lib/apt/lists/*

# 复制并设置入口脚本
COPY entrypoint.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/entrypoint.sh
ENTRYPOINT ["entrypoint.sh"]

# 创建一个非root用户来运行应用
RUN useradd -m -u 1001 appuser

# 声明容器将要监听的端口
EXPOSE 8000

# 定义容器启动时要执行的命令（运行 Node.js 代理服务）
CMD ["node", "local_proxy.js"]