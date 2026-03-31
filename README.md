# 树莓派室内监测站 (Raspberry Pi Indoor Monitoring Station)

一个基于树莓派的多功能室内环境监测系统，可监测温度、湿度、气压、光照、CO2、PM2.5/PM10、VOC、NOx 和噪声水平。

## 功能特性

- **环境监测**：温度、湿度、大气压力
- **空气质量**：CO2 浓度、PM2.5、PM10 颗粒物
- **气体检测**：VOC（挥发性有机物）、NOx 指数
- **噪声分析**：RMS/PEAK 声压级、过零率
- **数据持久化**：InfluxDB 时序数据库
- **可视化**：Grafana 实时仪表板
- **智能家居集成**：MQTT + Home Assistant

## 系统架构

```
┌────────────────────────────────────────────────────────────────┐
│                        传感器层                                  │
│  BME280 │ BH1750 │ SGP41 │ PMS5003 │ SC8 │ ESP32-C3            │
└────────────────────────┬───────────────────────────────────────┘
                         │
                         ▼
┌────────────────────────────────────────────────────────────────┐
│                      数据处理层                                 │
│              Raspberry Pi + Python 脚本                         │
│              (uv 环境管理 + 多线程数据采集)                        │
└────────────────────────┬───────────────────────────────────────┘
                         │
            ┌────────────┼────────────┐
            ▼            ▼            ▼
    ┌──────────────┐ ┌──────────────┐ ┌──────────────┐
    │  InfluxDB    │ │    MQTT      │ │   日志文件   │
    │  时序数据库   │ │  Home Assist │ │              │
    └──────┬───────┘ └──────┬───────┘ └──────────────┘
           │                │
           ▼                ▼
    ┌──────────────┐ ┌──────────────┐
    │  Grafana     │ │ Home Assistant│
    │  可视化面板   │ │  智能家居集成  │
    └──────────────┘ └──────────────┘
```

## 硬件清单

| 组件 | 型号 | 数量 | 接口 |
|------|------|------|------|
| 树莓派 | 3B+/4B/5 | 1 | - |
| 温湿度气压传感器 | BME280 | 1 | I2C |
| 光照传感器 | BH1750 | 1 | I2C |
| 气体质量传感器 | SGP41 | 1 | I2C |
| 颗粒物传感器 | PMS5003 | 1 | UART |
| CO2 传感器 | SC8/CM1106 | 1 | UART |
| 噪声分析模块 | ESP32-C3 + INMP441 | 1 | USB |

详细接线图请查看 [硬件连接文档](docs/HARDWARE.md)

## 快速开始

### 1. 克隆项目

```bash
git clone <repository-url>
cd indoorstation
```

### 2. 安装依赖（使用 uv）

```bash
# 安装 uv（一个现代的 All-in-one Python 环境管理工具）
curl -LsSf https://astral.sh/uv/install.sh | sh

# 创建虚拟环境并安装依赖
uv sync

# 或者使用系统 Python
uv sync --python 3.10
```

### 3. 启动数据库和可视化服务（需要环境有 docker）

```bash
cd configs/docker
docker-compose up -d
```

### 4. 运行监测脚本

```bash
# 返回项目根目录
cd ../..

# 使用 uv 运行
uv run python src/monitor.py
```

### 5. 访问 Grafana

打开浏览器访问 http://localhost:3000
- 默认账号：`admin`
- 默认密码：`admin123`

## 项目结构

```
indoorstation/
├── src/                        # Python 源代码
│   ├── monitor.py              # 主程序（综合数据采集）
│   ├── pms5003.py              # PMS5003 驱动
│   └── sensors_i2c.py          # I2C 传感器驱动
├── configs/                    # 配置文件
│   ├── docker/                 # Docker 配置
│   │   └── docker-compose.yml
│   ├── smarthome/              # Home Assistant 配置
│   ├── indoor-station.service  # systemd 服务配置
│   └── mosquitto/              # MQTT 配置
├── docs/                       # 文档
│   ├── HARDWARE.md             # 硬件连接文档
│   └── DATABASE.md             # 数据库配置文档
├── scripts/                    # 工具脚本
├── pyproject.toml              # Python 项目配置
├── .python-version             # Python 版本
└── .gitignore                  # Git 忽略规则
```

## 配置说明

### 传感器配置

编辑 `src/monitor.py` 修改传感器设置：

```python
# I2C 设置
I2C_PORT = 1
BME280_ADDR = 0x76  # 如检测到 0x77 请修改
BH1750_ADDR = 0x23
SGP41_ADDR = 0x59

# 串口设置
SC8_PORT = '/dev/serial0'
PMS_PORT = '/dev/ttyAMA3'
ESP32_PORT = '/dev/ttyACM0'

# 数据库设置
DB_HOST = 'localhost'
DB_PORT = 8086
DB_NAME = 'sensor_data'
```

### 数据库配置

见 [DATABASE.md](docs/DATABASE.md)

### 系统服务（开机自启）

```bash
# 1. 首次运行前，先创建虚拟环境
uv sync

# 2. 复制服务文件
sudo cp configs/indoor-station.service /etc/systemd/system/

# 3. 修改用户配置（如果需要）
# 编辑 User/Group 和 WorkingDirectory 路径
sudo nano /etc/systemd/system/indoor-station.service

# 4. 启用服务（开机自启动）
sudo systemctl daemon-reload
sudo systemctl enable indoor-station
sudo systemctl start indoor-station

# 5. 查看状态
sudo systemctl status indoor-station

# 6. 查看日志
journalctl -u indoor-station -f
```

**注意**：service 文件使用 `uv run` 命令，确保：
- uv 已安装（`curl -LsSf https://astral.sh/uv/install.sh | sh`）
- uv 在 PATH 中（通常位于 `~/.local/bin/uv`）
- 已在项目目录下运行过 `uv sync` 创建虚拟环境

## 数据流

```
传感器读取 → 数据解析 → InfluxDB 写入 → Grafana 读取 → 可视化展示
                ↓
            MQTT 发布 → Home Assistant → 智能家居联动
```

### 测量的数据点

| 参数 | 传感器 | 单位 | 更新频率 |
|------|--------|------|----------|
| 温度 | BME280 | °C | 5 秒 |
| 湿度 | BME280 | % | 5 秒 |
| 气压 | BME280 | hPa | 5 秒 |
| 光照 | BH1750 | lx | 5 秒 |
| VOC | SGP41 | Index | 1 秒 |
| NOx | SGP41 | Index | 1 秒 |
| CO2 | SC8 | ppm | 1 秒 |
| PM1.0 | PMS5003 | μg/m³ | 1 秒 |
| PM2.5 | PMS5003 | μg/m³ | 1 秒 |
| PM10 | PMS5003 | μg/m³ | 1 秒 |
| 噪声 RMS | ESP32-C3 | dB | 0.5 秒 |
| 噪声峰值 | ESP32-C3 | dB | 0.5 秒 |

## 开发

### 运行测试

```bash
uv run pytest
```

### 代码格式化

```bash
uv run black src/
uv run ruff check src/
```

## 故障排查

### I2C 设备未检测到

```bash
# 安装 i2c-tools
sudo apt-get install i2c-tools

# 扫描 I2C 总线
sudo i2cdetect -y 1
```

### 串口权限问题

```bash
# 将用户添加到 dialout 组
sudo usermod -a -G dialout $USER

# 重新登录生效
```

### 查看服务日志

```bash
# systemd 服务日志
journalctl -u indoor-station -f

# Docker 容器日志
docker-compose logs -f influxdb
docker-compose logs -f grafana
```

## 文档

- [硬件连接文档](docs/HARDWARE.md) - 传感器接线和配置
- [数据库配置文档](docs/DATABASE.md) - InfluxDB 和 Grafana 设置

## 许可证

MIT License
