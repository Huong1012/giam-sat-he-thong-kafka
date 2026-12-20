"""Giả lập máy rớt gói tin để thử trọn luồng cảnh báo GOI_ROT qua Kafka, Prometheus, AI và Telegram.
Số liệu lấy thật từ máy này, chỉ ghi đè số gói rớt, gửi dưới tên máy riêng để không lẫn với máy thật.
Cách dùng: python gia_lap_goi_rot.py [số giây rớt, mặc định 100] [gói rớt mỗi giây, mặc định 12] [tên máy, mặc định vm-gia-lap]
Sau khi dừng, watchdog sẽ báo mất dữ liệu của máy giả lập này, đó là đúng hành vi."""
import json
import sys
import time

from confluent_kafka import Producer  # type: ignore

from common.config import CHU_KY, PRODUCER_KAFKA_CONF, TOPIC_SO_LIEU
from sysinfo import lay_so_lieu

TEN_GIA_LAP = sys.argv[3] if len(sys.argv) > 3 else "vm-gia-lap"
tong_giay = float(sys.argv[1]) if len(sys.argv) > 1 else 100
toc_do = float(sys.argv[2]) if len(sys.argv) > 2 else 12
producer = Producer(PRODUCER_KAFKA_CONF)

lay_so_lieu()
time.sleep(CHU_KY)
bat_dau = time.time()
print(f"Giả lập {TEN_GIA_LAP} rớt {toc_do} gói/giây trong {tong_giay:.0f} giây")
while time.time() - bat_dau < tong_giay:
    so_lieu = lay_so_lieu()
    so_lieu["host"] = TEN_GIA_LAP
    # đưa RAM, ổ đĩa, CPU về mức bình thường để chỉ có sự cố rớt gói
    so_lieu["ram"] = 40.0
    so_lieu["cpu"] = 10.0
    so_lieu["disk"] = {k: 45.0 for k in so_lieu["disk"]}
    so_lieu["pin"] = None
    so_lieu["net_loi"] = {**(so_lieu.get("net_loi") or {}), "rot_vao": toc_do, "rot_ra": 0.0}
    producer.produce(TOPIC_SO_LIEU, key=TEN_GIA_LAP, value=json.dumps(so_lieu, ensure_ascii=False))
    producer.poll(0)
    time.sleep(CHU_KY)
producer.flush()
print("Đã dừng giả lập")
