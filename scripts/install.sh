#!/bin/bash
# 树莓派室内监测站安装脚本

set -e

echo "=========================================="
echo "  树莓派室内监测站 - 安装脚本"
echo "=========================================="

# 检查是否运行在树莓派上
if ! command -v vcgencmd &> /dev/null; then
    echo "⚠️  警告：这可能不是树莓派系统"
fi

# 1. 安装系统依赖
echo ""
echo "📦 安装系统依赖..."
sudo apt-get update
sudo apt-get install -y \
    python3-pip \
    python3-venv \
    i2c-tools \
    python3-smbus \
    python3-serial \
    git

# 2. 启用 I2C 和 UART
echo ""
echo "🔧 配置系统接口..."
sudo raspi-config nonint do_i2c 0
sudo raspi-config nonint do_serial 0

# 3. 安装 uv (如果未安装)
if ! command -v uv &> /dev/null; then
    echo "📦 安装 uv (Python 包管理器)..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
fi

# 4. 安装 Python 依赖
echo ""
echo "📦 安装 Python 依赖..."
uv sync

# 5. 启动 Docker 服务
echo ""
echo "🐳 启动 InfluxDB 和 Grafana..."
cd configs/docker
docker-compose up -d
cd ../..

# 6. 创建 systemd 服务
echo ""
echo "🔧 配置系统服务..."

# 修改 service 文件中的用户名为当前用户
CURRENT_USER=$(whoami)
CURRENT_HOME=$HOME
CURRENT_PATH=$(pwd)

# 复制并修改 service 文件
sed -e "s|User=pi|User=${CURRENT_USER}|g" \
    -e "s|Group=pi|Group=${CURRENT_USER}|g" \
    -e "s|WorkingDirectory=/home/pi/indoorstation|WorkingDirectory=${CURRENT_PATH}|g" \
    -e "s|/home/pi/.local/bin/uv|${CURRENT_HOME}/.local/bin/uv|g" \
    -e "s|UV_PROJECT_ENVIRONMENT=/home/pi/indoorstation/.venv|UV_PROJECT_ENVIRONMENT=${CURRENT_PATH}/.venv|g" \
    configs/indoor-station.service | sudo tee /etc/systemd/system/indoor-station.service > /dev/null

sudo systemctl daemon-reload
sudo systemctl enable indoor-station

echo ""
echo "=========================================="
echo "  ✅ 安装完成!"
echo "=========================================="
echo ""
echo "下一步操作："
echo "1. 编辑 src/monitor.py 配置传感器参数"
echo "2. 访问 http://localhost:3000 配置 Grafana"
echo "3. 启动服务：sudo systemctl start indoor-station"
echo "4. 查看状态：sudo systemctl status indoor-station"
echo "5. 查看日志：journalctl -u indoor-station -f"
echo ""
