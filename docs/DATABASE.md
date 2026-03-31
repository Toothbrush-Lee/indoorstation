# InfluxDB 和 Grafana 配置文档

本文档描述如何配置和运行 InfluxDB 数据库以及 Grafana 可视化面板。

## 概述

```
┌──────────────┐      ┌──────────────┐      ┌──────────────┐
│   传感器      │      │  InfluxDB    │      │   Grafana    │
│   Python     │─────>│  数据库      │─────>│   面板       │
│   脚本       │      │  (时序数据)   │      │   (可视化)   │
└──────────────┘      └──────────────┘      └──────────────┘
```

## 快速开始

### 1. 启动服务

```bash
cd configs/docker
docker-compose up -d
```

### 2. 验证服务

```bash
# 检查容器状态
docker-compose ps

# 查看日志
docker-compose logs influxdb
docker-compose logs grafana
```

### 3. 访问界面

- **InfluxDB**: http://localhost:8086
- **Grafana**: http://localhost:3000
  - 默认账号：`admin`
  - 默认密码：`admin123`

---

## InfluxDB 配置

### 数据库结构

本项目的 InfluxDB 使用以下结构：

```
Database: sensor_data
│
└── Measurement: air_quality
    ├── Tags:
    │   ├── location: "home"
    │   └── sensor: "I2C_Sensors" | "SC8" | "PMS5003" | "INMP441"
    │
    └── Fields (根据传感器不同):
        ├── temperature: 温度 (°C)
        ├── humidity: 湿度 (%)
        ├── pressure: 气压 (hPa)
        ├── lux: 光照强度 (lx)
        ├── co2: 二氧化碳 (ppm)
        ├── pm1_0: PM1.0 (μg/m³)
        ├── pm2_5: PM2.5 (μg/m³)
        ├── pm10: PM10 (μg/m³)
        ├── voc_index: VOC 指数
        ├── nox_index: NOx 指数
        ├── rms_spl: 噪声 RMS (dB)
        ├── peak_spl: 噪声峰值 (dB)
        └── zcr: 过零率
```

### InfluxDB HTTP API

```bash
# 查询数据库列表
curl "http://localhost:8086/query?q=SHOW+DATABASES"

# 查询最新数据
curl -G "http://localhost:8086/query?db=sensor_data" \
  --data-urlencode "q=SELECT * FROM air_quality ORDER BY time DESC LIMIT 10"

# 写入数据示例
curl -i -XPOST "http://localhost:8086/write?db=sensor_data" \
  --data-binary 'air_quality,location=home,sensor=test temperature=25.5,humidity=60.0'
```

### 常用查询

```sql
-- 查询所有 measurement
SHOW MEASUREMENTS

-- 查询最近 1 小时的数据
SELECT * FROM air_quality WHERE time > now() - 1h

-- 按传感器分组查询
SELECT * FROM air_quality WHERE sensor = 'SC8'

-- 计算平均值
SELECT mean(temperature), mean(humidity) FROM air_quality WHERE time > now() - 24h GROUP BY time(1h)

-- 删除测量（可选）
DROP MEASUREMENT air_quality
```

---

## Grafana 配置

### 1. 添加 InfluxDB 数据源

1. 登录 Grafana (http://localhost:3000)
2. 点击左侧菜单 **Connections** → **Data sources**
3. 点击 **Add data source**
4. 选择 **InfluxDB**
5. 填写配置：
   ```
   Name: IndoorStation
   Query language: InfluxQL
   URL: http://influxdb:8086
   Database: sensor_data
   User: admin
   Password: admin123
   ```
6. 点击 **Save & test**

### 2. 创建仪表板

#### 温湿度面板

1. 点击 **Create dashboard** → **Add visualization**
2. 选择数据源 `IndoorStation`
3. 输入查询：
   ```sql
   SELECT mean("temperature") FROM "air_quality" 
   WHERE "sensor" = 'I2C_Sensors' AND $timeFilter 
   GROUP BY time(5m) fill(null)
   ```
4. 添加另一个查询：
   ```sql
   SELECT mean("humidity") FROM "air_quality" 
   WHERE "sensor" = 'I2C_Sensors' AND $timeFilter 
   GROUP BY time(5m) fill(null)
   ```
5. 点击右上角 **Save dashboard**

#### CO2 面板

```sql
SELECT mean("co2") FROM "air_quality" 
WHERE "sensor" = 'SC8' AND $timeFilter 
GROUP BY time(5m) fill(null)
```

#### PM2.5 面板

```sql
SELECT mean("pm2_5"), mean("pm1_0"), mean("pm10") FROM "air_quality" 
WHERE "sensor" = 'PMS5003' AND $timeFilter 
GROUP BY time(5m) fill(null)
```

#### 噪声面板

```sql
SELECT mean("rms_spl"), mean("peak_spl") FROM "air_quality" 
WHERE "sensor" = 'INMP441' AND $timeFilter 
GROUP BY time(5m) fill(null)
```

### 3. 推荐的仪表板布局

```
┌─────────────────────────────────────────────────────────┐
│               室内环境监测站 Dashboard                    │
├─────────────┬─────────────┬─────────────┬───────────────┤
│  温度 (°C)   │  湿度 (%)    │  气压 (hPa)  │  光照 (lx)    │
│   Stat +    │  Stat +     │   Stat +    │   Stat +      │
│   Graph     │  Graph      │   Graph     │   Graph       │
├─────────────┴─────────────┴─────────────┴───────────────┤
│                      CO2 (ppm)                           │
│                     Time series                          │
├─────────────────────────────────────────────────────────┤
│           PM2.5 / PM1.0 / PM10 (μg/m³)                   │
│                     Time series                          │
├─────────────────────────────────────────────────────────┤
│                    噪声 (dB SPL)                          │
│                     Time series                          │
└─────────────────────────────────────────────────────────┘
```

---

## 备份与恢复

### InfluxDB 备份

```bash
# 停止 influxdb 容器
docker-compose stop influxdb

# 备份数据目录
tar -czvf influxdb_backup_$(date +%Y%m%d).tar.gz ./influxdb_data

# 重启容器
docker-compose start influxdb
```

### InfluxDB 恢复

```bash
# 停止 influxdb 容器
docker-compose stop influxdb

# 删除旧数据
rm -rf ./influxdb_data

# 解压备份
tar -xzvf influxdb_backup_20260331.tar.gz

# 重启容器
docker-compose start influxdb
```

### Grafana 备份

```bash
# Grafana 数据包含仪表板和配置
tar -czvf grafana_backup_$(date +%Y%m%d).tar.gz ./grafana_data
```

---

## 环境变量配置

### 生产环境建议

编辑 `docker-compose.yml`：

```yaml
environment:
  # InfluxDB
  - INFLUXDB_DB=sensor_data
  - INFLUXDB_ADMIN_USER=${INFLUXDB_ADMIN_USER:-admin}
  - INFLUXDB_ADMIN_PASSWORD=${INFLUXDB_ADMIN_PASSWORD:-changeme}
  
  # Grafana
  - GF_SECURITY_ADMIN_USER=${GF_ADMIN_USER:-admin}
  - GF_SECURITY_ADMIN_PASSWORD=${GF_ADMIN_PASSWORD:-changeme}
  - GF_SERVER_ROOT_URL=https://indoor.yourdomain.com
  - GF_AUTH_ANONYMOUS_ENABLED=false
```

使用 `.env` 文件：

```bash
# .env
INFLUXDB_ADMIN_USER=admin
INFLUXDB_ADMIN_PASSWORD=secure_password_here
GF_ADMIN_USER=admin
GF_ADMIN_PASSWORD=secure_password_here
```

---

## 故障排查

### InfluxDB 无法启动

```bash
# 查看日志
docker logs influxdb

# 检查端口占用
lsof -i :8086

# 检查数据目录权限
ls -la ./influxdb_data
```

### Grafana 无法连接 InfluxDB

1. 确保 influxdb 容器已启动
2. 检查数据源 URL 是否使用容器名 `http://influxdb:8086`
3. 验证数据库名称和密码

### 数据未写入

```bash
# 检查 Python 脚本日志
journalctl -u indoor-station -f

# 测试 InfluxDB 连接
curl "http://localhost:8086/query?q=SHOW+DATABASES"

# 检查 measurement
curl -G "http://localhost:8086/query?db=sensor_data" \
  --data-urlencode "q=SHOW+MEASUREMENTS"
```

###  Grafana 面板无数据

1. 检查时间范围是否正确（尝试最近 1 小时）
2. 验证查询条件中的 sensor 标签
3. 在 InfluxDB 中直接查询验证数据存在

---

## 性能优化

### InfluxDB 保留策略

```bash
# 进入 influxdb 容器
docker exec -it influxdb influx

# 创建保留策略（保留 1 年数据）
USE sensor_data;
CREATE RETENTION POLICY "1year" ON "sensor_data" DURATION 52w REPLICATION 1 DEFAULT;

# 查看保留策略
SHOW RETENTION POLICIES ON sensor_data
```

### Grafana 优化

1. 使用 **Downsampling** 减少大数据集查询
2. 配置 **Dashboard Refresh** 间隔（建议 30s-1m）
3. 启用 **Query Caching**

---

## 安全建议

1. **修改默认密码**：首次登录后立即修改 admin 密码
2. **启用 HTTPS**：使用反向代理（Nginx/Traefik）配置 SSL
3. **限制访问**：配置防火墙规则，仅允许信任 IP
4. **定期备份**：设置自动化备份任务
