"""Tạo gói rớt và lỗi card mạng THẬT trên máy Linux, để thử cảnh báo GOI_ROT và LOI_MANG bằng sự cố thật.
Chương trình không sửa số liệu. Nó làm cho nhân Linux tự đếm lỗi và gói rớt, rồi producer.py đọc các bộ đếm đó
qua psutil như mọi lần.
Cách dùng, cần quyền root: sudo python3 gay_loi_mang_that.py LOẠI [số giây, mặc định 100] [số gói mỗi giây, mặc định theo loại]
LOẠI là một trong:
- goi_rot: mở một card mạng ảo kiểu tun rồi ghi vào đó các gói có giao thức không được hỗ trợ.
  Nhân vứt gói và tăng bộ đếm rx_dropped của card ảo. Mặc định 3 gói mỗi giây, mức cảnh báo.
- loi_mang: tạo một đường hầm ipip có địa chỉ đầu kia không có đường tới, rồi gửi gói vào đường hầm.
  Nhân không gửi được và tăng bộ đếm tx_errors của đường hầm. Mặc định 2 lỗi mỗi giây, mức cảnh báo.
Chạy xong chương trình tự dọn card ảo và đường định tuyến đã tạo."""
import fcntl
import os
import socket
import struct
import subprocess
import sys
import time

TUNSETIFF = 0x400454CA
IFF_TUN = 0x0001
IFF_NO_PI = 0x1000
MACDINH = {"goi_rot": 3, "loi_mang": 2}
SAU = {}  # bộ đếm đọc ngay trước khi dọn, vì bộ đếm của card ảo mất theo card


def doc_bo_dem():
    """Tổng lỗi và gói rớt của mọi card mạng, lấy từ /proc/net/dev như psutil."""
    loi_vao = loi_ra = rot_vao = rot_ra = 0
    with open("/proc/net/dev", encoding="utf-8") as f:
        for dong in f.readlines()[2:]:
            so = dong.split(":", 1)[1].split()
            loi_vao += int(so[2])
            rot_vao += int(so[3])
            loi_ra += int(so[10])
            rot_ra += int(so[11])
    return {"loi_vao": loi_vao, "loi_ra": loi_ra, "rot_vao": rot_vao, "rot_ra": rot_ra}


def chay(lenh, bo_qua_loi=False):
    kq = subprocess.run(lenh, capture_output=True, text=True)
    if kq.returncode != 0 and not bo_qua_loi:
        sys.exit(f"Lệnh lỗi: {' '.join(lenh)}\n{kq.stderr.strip()}")


def goi_rot(tong_giay, toc_do):
    fd = os.open("/dev/net/tun", os.O_RDWR)
    # fcntl và geteuid chỉ có trên Linux, gọi qua getattr để trình kiểm tra trên Windows không báo lỗi
    getattr(fcntl, "ioctl")(fd, TUNSETIFF, struct.pack("16sH", b"rot0", IFF_TUN | IFF_NO_PI))
    chay(["ip", "link", "set", "rot0", "up"])
    # Byte đầu bằng 0 nên phiên bản IP là 0, không phải 4 hay 6, nhân đếm là gói rớt
    goi = bytes(40)
    bat_dau = time.time()
    da_gui = 0
    while time.time() - bat_dau < tong_giay:
        can = int((time.time() - bat_dau) * toc_do) + 1
        while da_gui < can:
            try:
                os.write(fd, goi)
            except OSError:
                pass  # nhân trả lỗi nhưng vẫn đã đếm gói rớt
            da_gui += 1
        time.sleep(0.05)
    SAU.update(doc_bo_dem())
    os.close(fd)


def loi_mang(tong_giay, toc_do):
    chay(["ip", "tunnel", "del", "loi0"], bo_qua_loi=True)
    chay(["ip", "route", "del", "unreachable", "192.0.2.77/32"], bo_qua_loi=True)
    chay(["ip", "route", "add", "unreachable", "192.0.2.77/32"])
    chay(["ip", "tunnel", "add", "loi0", "mode", "ipip", "remote", "192.0.2.77"])
    chay(["ip", "addr", "add", "10.99.0.1/30", "dev", "loi0"])
    chay(["ip", "link", "set", "loi0", "up"])
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setblocking(False)
    bat_dau = time.time()
    da_gui = 0
    while time.time() - bat_dau < tong_giay:
        can = int((time.time() - bat_dau) * toc_do) + 1
        while da_gui < can:
            try:
                s.sendto(b"x" * 64, ("10.99.0.2", 9))
            except OSError:
                pass
            da_gui += 1
        time.sleep(0.05)
    SAU.update(doc_bo_dem())
    s.close()


def don_dep():
    chay(["ip", "link", "del", "rot0"], bo_qua_loi=True)
    chay(["ip", "tunnel", "del", "loi0"], bo_qua_loi=True)
    chay(["ip", "route", "del", "unreachable", "192.0.2.77/32"], bo_qua_loi=True)


if len(sys.argv) < 2 or sys.argv[1] not in MACDINH:
    sys.exit(__doc__)
if getattr(os, "geteuid")() != 0:
    sys.exit("Cần chạy bằng sudo")
loai = sys.argv[1]
tong_giay = float(sys.argv[2]) if len(sys.argv) > 2 else 100
toc_do = float(sys.argv[3]) if len(sys.argv) > 3 else MACDINH[loai]
truoc = doc_bo_dem()
print(f"Tạo {loai} thật trong {tong_giay:.0f} giây, khoảng {toc_do:g} mỗi giây")
try:
    (goi_rot if loai == "goi_rot" else loi_mang)(tong_giay, toc_do)
finally:
    don_dep()
sau = SAU or doc_bo_dem()
for k in truoc:
    print(f"{k}: tăng {sau[k] - truoc[k]}")
print("Bộ đếm của nhân tăng nghĩa là sự cố là thật. Chờ khoảng 1 phút để cảnh báo được gửi.")
