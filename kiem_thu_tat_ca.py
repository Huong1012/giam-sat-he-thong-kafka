"""Chạy một lần toàn bộ kịch bản kiểm thử sự cố giả lập: nạp lại luật ksqlDB rồi chạy lần lượt 6 kịch bản.
Cách dùng: python kiem_thu_tat_ca.py
Trước khi chạy, tắt rồi chạy lại canhbao.py và watchdog.py để chúng đọc cấu hình mới."""
import subprocess
import sys
import time

KICH_BAN = ["swap", "pin", "dia_io", "mang", "loi_mang", "khoi_dong_lai"]
SO_GIAY = 100
NGHI_GIUA_CAC_LAN = 45  # chờ cảnh báo trước gửi xong rồi mới sang kịch bản sau


def chay(lenh):
    print("> " + " ".join(lenh), flush=True)
    return subprocess.run(lenh).returncode


print("Nạp lại luật ksqlDB")
chay(["docker", "compose", "cp", "ksql_luat.sql", "ksqldb-cli:/tmp/ksql_luat.sql"])
chay(["docker", "compose", "exec", "-T", "ksqldb-cli", "ksql", "http://ksqldb-server:8088", "--file", "/tmp/ksql_luat.sql"])
time.sleep(5)

for i, ten in enumerate(KICH_BAN, 1):
    print(f"\n=== Kịch bản {i}/{len(KICH_BAN)}: {ten} ===", flush=True)
    chay([sys.executable, "gia_lap_su_co.py", ten, str(SO_GIAY)])
    if i < len(KICH_BAN):
        print(f"Nghỉ {NGHI_GIUA_CAC_LAN} giây", flush=True)
        time.sleep(NGHI_GIUA_CAC_LAN)
print("\nXong. Đợi thêm khoảng 1 phút để cảnh báo cuối cùng được gửi.")
