#!/usr/bin/env python3
import serial
import time
import struct
import smbus2
import bme280
from influxdb import InfluxDBClient
from threading import Thread

# 引入 Sensirion 官方算法库
from sensirion_gas_index_algorithm.voc_algorithm import VocAlgorithm
from sensirion_gas_index_algorithm.nox_algorithm import NoxAlgorithm

# ================= 配置区域 =================

# --- 数据库设置 ---
DB_HOST = 'localhost'
DB_PORT = 8086
DB_NAME = 'sensor_data'
MEASUREMENT_NAME = 'air_quality' 

# --- I2C 传感器设置 ---
I2C_PORT = 1
BME280_ADDR = 0x76  
BH1750_ADDR = 0x23
SGP41_ADDR = 0x59      
BH1750_OP_MODE = 0x10 

# --- 串口传感器设置 ---
SC8_PORT = '/dev/serial0'
SC8_BAUD = 9600
PMS_PORT = '/dev/ttyAMA3' 
PMS_BAUD = 9600

# 🌟 新增：ESP32-C3 噪声/睡眠监测传感器设置 🌟
ESP32_PORT = '/dev/ttyACM0'  # 确保与你之前 dmesg 查到的一致
ESP32_BAUD = 115200

# ================= 辅助函数 =================

def calc_crc(data):
    """计算 SGP41 CRC-8 校验和"""
    crc = 0xFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x80:
                crc = (crc << 1) ^ 0x31
            else:
                crc = (crc << 1)
            crc &= 0xFF
    return crc

# ================= 类定义 =================

class DatabaseManager:
    def __init__(self):
        self.client = InfluxDBClient(host=DB_HOST, port=DB_PORT)
        if {'name': DB_NAME} not in self.client.get_list_database():
            self.client.create_database(DB_NAME)
        self.client.switch_database(DB_NAME)

    def write_data(self, sensor_name, fields):
        json_body = [
            {
                "measurement": MEASUREMENT_NAME,
                "tags": {
                    "location": "home",
                    "sensor": sensor_name
                },
                "fields": fields
            }
        ]
        try:
            self.client.write_points(json_body)
            # 为了减少终端刷屏，你可以注释掉下面这行 print
            print(f"[{sensor_name}] 数据已保存: {fields}")
        except Exception as e:
            print(f"[{sensor_name}] 写入数据库失败: {e}")

class I2CSensors:
    def __init__(self):
        self.bus = smbus2.SMBus(I2C_PORT)
        
        try:
            self.bme_calib = bme280.load_calibration_params(self.bus, BME280_ADDR)
            print("✅ BME280 初始化成功")
        except Exception as e:
            print(f"❌ BME280 初始化失败: {e}")
            self.bme_calib = None
            
        print("⏳ SGP41 正在进行 10 秒强制预热 (Conditioning)...")
        self._condition_sgp41()
        print("✅ SGP41 预热完成，准备就绪")

    def _condition_sgp41(self):
        cmd_conditioning = [0x26, 0x12, 0x80, 0x00, 0xA2, 0x66, 0x66, 0x93]
        for _ in range(10):
            try:
                write_msg = smbus2.i2c_msg.write(SGP41_ADDR, cmd_conditioning)
                self.bus.i2c_rdwr(write_msg)
            except Exception as e:
                pass
            time.sleep(1)

    def read_bme280(self):
        if not self.bme_calib: return None
        try:
            data = bme280.sample(self.bus, BME280_ADDR, self.bme_calib)
            return {
                "temperature": round(data.temperature, 2),
                "humidity": round(data.humidity, 2),
                "pressure": round(data.pressure, 2)
            }
        except Exception as e:
            return None

    def read_bh1750(self):
        try:
            self.bus.write_byte(BH1750_ADDR, BH1750_OP_MODE)
            time.sleep(0.18) 
            data = self.bus.read_i2c_block_data(BH1750_ADDR, BH1750_OP_MODE, 2)
            val = (data[0] << 8) | data[1]
            return {"lux": round(val / 1.2, 1)}
        except Exception as e:
            return None

    def read_sgp41(self, current_temp=25.0, current_hum=50.0):
        try:
            current_hum = max(0.0, min(100.0, current_hum))
            current_temp = max(-45.0, min(130.0, current_temp))

            hum_ticks = int((current_hum * 65535) / 100) & 0xFFFF
            temp_ticks = int(((current_temp + 45) * 65535) / 175) & 0xFFFF
            
            hum_bytes = [(hum_ticks >> 8) & 0xFF, hum_ticks & 0xFF]
            temp_bytes = [(temp_ticks >> 8) & 0xFF, temp_ticks & 0xFF]
            
            hum_crc = calc_crc(hum_bytes)
            temp_crc = calc_crc(temp_bytes)
            
            command = [0x26, 0x19] + hum_bytes + [hum_crc] + temp_bytes + [temp_crc]
            
            write_msg = smbus2.i2c_msg.write(SGP41_ADDR, command)
            self.bus.i2c_rdwr(write_msg)
            
            time.sleep(0.05) 
            
            read_msg = smbus2.i2c_msg.read(SGP41_ADDR, 6) 
            self.bus.i2c_rdwr(read_msg)
            data = list(read_msg)
            
            if calc_crc(data[0:2]) == data[2] and calc_crc(data[3:5]) == data[5]:
                return {
                    "sraw_voc": (data[0] << 8) | data[1],
                    "sraw_nox": (data[3] << 8) | data[4]
                }
            return None
        except Exception as e:
            return None

# ================= 串口线程区 =================

def run_sc8_loop(db_manager):
    """SC8 (CO2) 读取线程 (带断线重连)"""
    while True:
        try:
            ser = serial.Serial(SC8_PORT, SC8_BAUD, timeout=2)
            print(f"✅ SC8 串口 ({SC8_PORT}) 就绪")
            while True:
                try:
                    if ser.in_waiting >= 16:
                        if ser.read(1) == b'\x42' and ser.read(1) == b'\x4d':
                            packet = b'\x42\x4d' + ser.read(14)
                            if len(packet) == 16:
                                checksum_calc = sum(packet[0:15]) & 0xFF
                                if checksum_calc == packet[15]:
                                    co2 = packet[6] * 256 + packet[7]
                                    db_manager.write_data("SC8", {"co2": float(co2)})
                    time.sleep(0.5)
                except Exception as e:
                    print(f"❌ SC8 读取异常，准备重连...")
                    break # 跳出内层循环，重新打开串口
        except Exception as e:
            time.sleep(5)

def run_pms_loop(db_manager):
    """PMS5003 (颗粒物) 读取线程 (带断线重连)"""
    while True:
        try:
            ser = serial.Serial(PMS_PORT, PMS_BAUD, timeout=2)
            print(f"✅ PMS5003 串口 ({PMS_PORT}) 就绪")
            while True:
                try:
                    if ser.in_waiting >= 32:
                        if ser.read(1) == b'\x42' and ser.read(1) == b'\x4d':
                            packet = b'\x42\x4d' + ser.read(30)
                            if len(packet) == 32:
                                cal_sum = sum(packet[0:30])
                                recv_sum = struct.unpack('>H', packet[30:32])[0]
                                if cal_sum == recv_sum:
                                    data = struct.unpack('>HHHHHHHHHHHHHH', packet[4:32])
                                    fields = {
                                        "pm1_0": float(data[3]),
                                        "pm2_5": float(data[4]),
                                        "pm10": float(data[5])
                                    }
                                    db_manager.write_data("PMS5003", fields)
                    time.sleep(0.5)
                except Exception as e:
                    print(f"❌ PMS5003 读取异常，准备重连...")
                    break
        except Exception as e:
            time.sleep(5)

def run_esp32_noise_loop(db_manager):
    """ESP32-C3 噪声与睡眠特征读取线程 (带断线自动重连)"""
    while True:
        try:
            # 尝试打开串口
            ser = serial.Serial(ESP32_PORT, ESP32_BAUD, timeout=2)
            print(f"✅ ESP32 睡眠噪声分析仪 ({ESP32_PORT}) 就绪")
            
            while True:
                try:
                    # 读取缓冲区
                    if ser.in_waiting > 0:
                        # errors='ignore' 防止偶然的乱码导致程序崩溃
                        line = ser.readline().decode('utf-8', errors='ignore').strip()
                        
                        # 解析特征数据 NOISE:RMS,PEAK,ZCR
                        if line.startswith("NOISE:"):
                            parts = line.split(":")[1].split(",")
                            if len(parts) == 3:
                                fields = {
                                    "rms_spl": round(float(parts[0]), 1),
                                    "peak_spl": round(float(parts[1]), 1),
                                    "zcr": int(parts[2])
                                }
                                db_manager.write_data("INMP441", fields)
                    
                    # 轮询间隔 (ESP32 每 0.5 秒发一次，这里 0.05 足够快)
                    time.sleep(0.05)
                    
                except Exception as e:
                    print(f"❌ ESP32 数据流中断，可能已拔出: {e}")
                    break # 跳出内层循环，进入外层重新等待设备接入
                    
        except Exception as e:
            # 串口打开失败（比如设备还没插上，或者刚刚重启），等待 5 秒后再次尝试
            time.sleep(5)

# ================= 主程序 =================

def main():
    print("🚀 环境监测综合站 (含睡眠分析) 启动...")
    db = DatabaseManager()
    i2c = I2CSensors()

    voc_algo = VocAlgorithm()
    nox_algo = NoxAlgorithm()

    # 启动所有串口异步线程
    thread_sc8 = Thread(target=run_sc8_loop, args=(db,), daemon=True)
    thread_sc8.start()

    thread_pms = Thread(target=run_pms_loop, args=(db,), daemon=True)
    thread_pms.start()

    thread_noise = Thread(target=run_esp32_noise_loop, args=(db,), daemon=True)
    thread_noise.start()

    loop_count = 0
    current_temp = 25.0
    current_hum = 50.0

    try:
        while True:
            combined_fields = {}

            # 1. 低频读取 (BME280 & BH1750)
            if loop_count % 5 == 0:
                bme_data = i2c.read_bme280()
                if bme_data:
                    combined_fields.update(bme_data)
                    current_temp = bme_data.get('temperature', 25.0)
                    current_hum = bme_data.get('humidity', 50.0)

                bh_data = i2c.read_bh1750()
                if bh_data:
                    combined_fields.update(bh_data)

            # 2. 高频读取 (SGP41 及其算法处理)
            sgp_data = i2c.read_sgp41(current_temp, current_hum)
            if sgp_data:
                voc_index = voc_algo.process(sgp_data['sraw_voc'])
                nox_index = nox_algo.process(sgp_data['sraw_nox'])
                
                if voc_index > 0 or nox_index > 0:
                    combined_fields.update({
                        "voc_index": round(float(voc_index), 1),
                        "nox_index": round(float(nox_index), 1)
                    })

            # 3. I2C 数据统一入库
            if combined_fields:
                db.write_data("I2C_Sensors", combined_fields)
            
            loop_count += 1
            time.sleep(0.95)

    except KeyboardInterrupt:
        print("\n⏹️ 接收到退出指令，正在停止所有任务...")

if __name__ == '__main__':
    main()
