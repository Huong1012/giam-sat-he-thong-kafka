"""Giả lập một máy gặp sự cố để thử trọn luồng cảnh báo qua Kafka, ksqlDB, Prometheus, AI và Telegram.
Số liệu lấy thật từ máy này, chỉ ghi đè chỉ số của sự cố cần thử, gửi dưới tên máy riêng để không lẫn với máy thật.
Cách dùng: python gia_lap_su_co.py LOẠI [số giây, mặc định 100] [tên máy, mặc định vm-gia-lap]
LOẠI là một trong: swap, pin, dia_io, mang, loi_mang, khoi_dong_lai, dinh_cpu
- swap: vùng nhớ tráo đổi 85%, mức nghiêm trọng
- pin: pin 15% và không cắm sạc, mức nghiêm trọng
- dia_io: đọc cộng ghi ổ đĩa 80 MB/giây, mức cảnh báo
- mang: gửi cộng nhận 30 MB/giây, mức cảnh báo
- loi_mang: 3 lỗi card mạng mỗi giây, mức cảnh báo
- dinh_cpu: CPU 85% (mức cảnh báo) trong 20 giây đầu rồi về bình thường, để thử đỉnh tải ngắn không được báo
- khoi_dong_lai: nửa thời gian đầu báo thời gian chạy bình thường, sau đó đặt lại về 5 giây như máy vừa khởi động
Sau khi dừng, watchdog sẽ báo mất dữ liệu của máy giả lập này, đó là đúng hành vi."""
import json
import sys
import time

from confluent_kafka import Producer  # type: ignore

from common.config import CHU_KY, PRODUCER_KAFKA_CONF, TOPIC_SO_LIEU
from sysinfo import lay_so_lieu


def THOI_GIAN_CHAY_GOC():
    """Thời gian chạy tăng liên tục giữa các lần chạy, để lần chạy sau không bị tính là máy khởi động lại."""
    return int(time.time() - 1_790_000_000)


def ghi_de(loai, so_lieu, da_troi):
    """Ghi đè chỉ số của sự cố lên số liệu bình thường. da_troi là số giây đã giả lập."""
    if loai == "swap":
        so_lieu["swap"] = 85.0
    elif loai == "pin":
        so_lieu["pin"] = {"phan_tram": 15.0, "cam_sac": 0}
    elif loai == "dia_io":
        so_lieu["disk_io"] = {"doc_kbps": 40960.0, "ghi_kbps": 40960.0}
    elif loai == "mang":
        so_lieu["net_gui"] = 15360.0
        so_lieu["net_nhan"] = 15360.0
    elif loai == "loi_mang":
        so_lieu["net_loi"] = {**(so_lieu.get("net_loi") or {}), "loi_vao": 3.0, "loi_ra": 0.0}
    elif loai == "dinh_cpu":
        so_lieu["cpu"] = 85.0 if da_troi < 20 else 10.0
    elif loai == "khoi_dong_lai":
        # Thời gian chạy tăng đều, đến nửa chặng thì rơi về gần 0 như máy vừa khởi động lại
        so_lieu["thoi_gian_chay"] = THOI_GIAN_CHAY_GOC() if da_troi < tong_giay / 2 else int(5 + da_troi - tong_giay / 2)


if len(sys.argv) < 2 or sys.argv[1] not in ("swap", "pin", "dia_io", "mang", "loi_mang", "khoi_dong_lai", "dinh_cpu"):
    sys.exit(__doc__)
LOAI = sys.argv[1]
tong_giay = float(sys.argv[2]) if len(sys.argv) > 2 else 100
TEN_GIA_LAP = sys.argv[3] if len(sys.argv) > 3 else "vm-gia-lap"
producer = Producer(PRODUCER_KAFKA_CONF)

lay_so_lieu()
time.sleep(CHU_KY)
bat_dau = time.time()
print(f"Giả lập {TEN_GIA_LAP}, sự cố {LOAI}, trong {tong_giay:.0f} giây")
while time.time() - bat_dau < tong_giay:
    so_lieu = lay_so_lieu()
    so_lieu["host"] = TEN_GIA_LAP
    # đưa các chỉ số khác về mức bình thường để chỉ có sự cố cần thử
    so_lieu["ram"] = 40.0
    so_lieu["cpu"] = 10.0
    so_lieu["swap"] = 1.0
    so_lieu["disk"] = {k: 45.0 for k in so_lieu["disk"]}
    for gb in (so_lieu.get("disk_gb") or {}).values():
        gb["da_dung"] = round(gb["tong"] * 0.45, 2)
        gb["con_trong"] = round(gb["tong"] * 0.55, 2)
    so_lieu["pin"] = None
    so_lieu["net_loi"] = {**(so_lieu.get("net_loi") or {}), "rot_vao": 0.0, "rot_ra": 0.0, "loi_vao": 0.0, "loi_ra": 0.0}
    so_lieu["disk_io"] = {"doc_kbps": 100.0, "ghi_kbps": 100.0}
    so_lieu["net_gui"] = 50.0
    so_lieu["net_nhan"] = 50.0
    so_lieu["thoi_gian_chay"] = THOI_GIAN_CHAY_GOC()
    ghi_de(LOAI, so_lieu, time.time() - bat_dau)
    producer.produce(TOPIC_SO_LIEU, key=TEN_GIA_LAP, value=json.dumps(so_lieu, ensure_ascii=False))
    producer.poll(0)
    time.sleep(CHU_KY)
producer.flush()
print("Đã dừng giả lập")
