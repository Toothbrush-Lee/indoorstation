import smbus2
import bme280
import time

# I2C 端口编号，树莓派上通常是 1
port = 1
# 初始化 I2C 总线
bus = smbus2.SMBus(port)

# --- BME280 配置 ---
# BME280 地址，通常是 0x76，如果检测到是 0x77 请修改这里
BME280_ADDR = 0x76
# 加载出厂校准参数 (这是 BME280 读取数据准确的关键)
bme280_calibration_params = bme280.load_calibration_params(bus, BME280_ADDR)

# --- BH1750 配置 ---
BH1750_ADDR = 0x23
# 控制指令：连续高分辨率模式 (Continuously H-Resolution Mode)
# 参考手册 OP CODE: 00010000 -> 0x10
BH1750_OP_H_MODE = 0x10 

def read_bh1750():
    try:
        # 发送指令 0x10 告诉传感器开始测量
        bus.write_byte(BH1750_ADDR, BH1750_OP_H_MODE)
        
        # BH1750 H-Mode 典型测量时间 120ms，最大 180ms
        time.sleep(0.18) 
        
        # 读取 2 个字节的数据 (高8位，低8位)
        data = bus.read_i2c_block_data(BH1750_ADDR, BH1750_OP_H_MODE, 2)
        
        # 计算光照强度
        # 公式: Light Intensity = (High Byte * 256 + Low Byte) / 1.2
        count = (data[0] << 8) | data[1]
        lux = count / 1.2
        return lux
    except Exception as e:
        print(f"BH1750 读取错误: {e}")
        return None

def read_bme280():
    try:
        # 读取单个样本数据，库会自动进行复杂的补偿计算
        data = bme280.sample(bus, BME280_ADDR, bme280_calibration_params)
        return {
            "temp": data.temperature, # 摄氏度
            "pressure": data.pressure, # hPa
            "humidity": data.humidity  # %RH
        }
    except Exception as e:
        print(f"BME280 读取错误: {e}")
        return None

print("开始读取传感器数据 (按 Ctrl+C 停止)...")
print("-" * 50)

try:
    while True:
        # 1. 读取光照
        lux_val = read_bh1750()
        
        # 2. 读取温湿压
        bme_data = read_bme280()
        
        # 3. 打印结果
        if lux_val is not None:
            print(f"光照强度: {lux_val:.1f} lx")
            
        if bme_data is not None:
            print(f"温度:     {bme_data['temp']:.2f} °C")
            print(f"湿度:     {bme_data['humidity']:.2f} %")
            print(f"气压:     {bme_data['pressure']:.2f} hPa")
            
        print("-" * 50)
        time.sleep(2)

except KeyboardInterrupt:
    print("\n程序已停止")
    bus.close()
