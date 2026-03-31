import serial
import struct
import time

# 打开串口 /dev/serial0 (Raspberry Pi 3/4/5 默认硬件串口映射)
# 波特率 9600 [cite: 237]
ser = serial.Serial('/dev/ttyAMA3', 9600, timeout=1)

def check_pms5003_data(data):
    # 检查帧头 0x42 0x4d 
    if len(data) != 32:
        return False
    if data[0] != 0x42 or data[1] != 0x4d:
        return False
    
    # 校验和计算：前30个字节之和 = 最后2个字节组成的数值 [cite: 241]
    checksum = 0
    for i in range(30):
        checksum += data[i]
    
    # 解析最后两个字节为校验码 (大端序)
    received_checksum = struct.unpack('>H', data[30:32])[0]
    
    if checksum == received_checksum:
        return True
    else:
        return False

def parse_data(data):
    # 使用 struct 解包数据，'>HHHHHHHHHHHHHH' 代表大端序的14个无符号短整型(unsigned short)
    # 对应说明书附表A中的数据1到数据13及校验码，跳过前4个字节(头和帧长)
    unpacked_data = struct.unpack('>HHHHHHHHHHHHHH', data[4:32])
    
    # 提取关键指标 
    # 数组索引与说明书对应关系:
    # 0: PM1.0 (CF=1, 标准)
    # 1: PM2.5 (CF=1, 标准)
    # 2: PM10  (CF=1, 标准)
    # 3: PM1.0 (大气环境)  <-- 通常家用关注这个
    # 4: PM2.5 (大气环境)  <-- 通常家用关注这个
    # 5: PM10  (大气环境)  <-- 通常家用关注这个
    
    return {
        'pm1_0_cf1': unpacked_data[0],
        'pm2_5_cf1': unpacked_data[1],
        'pm10_cf1':  unpacked_data[2],
        'pm1_0_atm': unpacked_data[3],
        'pm2_5_atm': unpacked_data[4],
        'pm10_atm':  unpacked_data[5],
        # 还可以读取0.3um, 0.5um等颗粒物个数，位于索引6-11
    }

print("开始读取 PMS5003 数据...")
try:
    while True:
        # 读取32个字节
        if ser.in_waiting >= 32:
            data = ser.read(32)
            
            if check_pms5003_data(data):
                readings = parse_data(data)
                print("-" * 30)
                print(f"PM 1.0 (大气): {readings['pm1_0_atm']} ug/m3")
                print(f"PM 2.5 (大气): {readings['pm2_5_atm']} ug/m3")
                print(f"PM 10  (大气): {readings['pm10_atm']} ug/m3")
                print("-" * 30)
            else:
                print("数据校验失败或帧头错误，重试中...")
                ser.flushInput() # 清空缓冲区
                
        time.sleep(1) # 传感器数据更新周期约为200~800ms ，无需读太快

except KeyboardInterrupt:
    ser.close()
    print("程序已停止")
