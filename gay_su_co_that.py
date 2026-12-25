"""Tạo sự cố THẬT về RAM, swap, ổ đĩa đầy, đọc ghi ổ đĩa và mạng tải cao trên máy Linux, để thử cảnh báo trên từng máy.
Chương trình không sửa số liệu. Nó chiếm tài nguyên thật, producer.py đọc bằng psutil như mọi lần, và mọi thứ tạo ra được dọn khi xong.
Chỉ dùng thư viện chuẩn của Python, không cần quyền root, trừ việc bật swap nếu máy chưa có.
Cách dùng: python3 gay_su_co_that.py LOẠI [số giây, mặc định 100] [mức, mặc định theo loại]
LOẠI là một trong:
- cpu: chạy vòng lặp trên mọi nhân để CPU cả máy đạt mức phần trăm. Mặc định 85, giữa ngưỡng cảnh báo 80 và nghiêm trọng 90.
- ram: giữ bộ nhớ đến khi RAM dùng đạt mức phần trăm. Mặc định 85, giữa ngưỡng cảnh báo 80 và nghiêm trọng 90.
- swap: cấp phát bộ nhớ đến khi swap dùng đạt mức phần trăm. Mặc định 75, giữa ngưỡng 70 và 80. Máy phải đã bật swap.
- dia: tạo một tệp lớn trong thư mục nhà đến khi ổ đĩa đầy đạt mức phần trăm. Mặc định 85, giữa ngưỡng 80 và 90.
- dia_io: ghi liên tục lên ổ đĩa với tốc độ megabyte mỗi giây. Mặc định 70, giữa ngưỡng 50 và 100.
- mang: gửi dữ liệu qua card mạng lặp lại 127.0.0.1 với tốc độ megabyte mỗi giây. Card này được tính cả chiều gửi và nhận,
  nên tổng gấp đôi tốc độ đặt. Mặc định 15, tổng khoảng 30, giữa ngưỡng 20 và 50.
- tat_ca: chạy lần lượt cpu, ram, dia, dia_io, mang, swap, rồi gói rớt và lỗi card mạng, mỗi loại 100 giây, nghỉ 60 giây giữa hai loại,
  tổng khoảng 20 phút. Chạy bằng sudo để có swap tạm và hai loại lỗi mạng: sudo python3 gay_su_co_that.py tat_ca
  Khi chạy bằng sudo mà máy chưa có swap, chương trình tạo tệp swap 512 MB tạm và xóa khi xong.
Mức cảnh báo cần giữ trên ngưỡng đủ 30 giây nên đặt số giây từ 100 trở lên."""
import multiprocessing
import os
import shutil
import socket
import subprocess
import sys
import threading
import time

BLOCK = 4096
MACDINH = {"cpu": 85.0, "ram": 85.0, "swap": 75.0, "dia": 85.0, "dia_io": 70.0, "mang": 15.0}


def meminfo():
    m = {}
    with open("/proc/meminfo", encoding="utf-8") as f:
        for dong in f:
            ten, gt = dong.split(":", 1)
            m[ten] = int(gt.split()[0]) * 1024
    return m


def phan_tram_ram():
    m = meminfo()
    return 100 * (m["MemTotal"] - m["MemAvailable"]) / m["MemTotal"]


def phan_tram_swap():
    m = meminfo()
    return 100 * (m["SwapTotal"] - m["SwapFree"]) / m["SwapTotal"] if m["SwapTotal"] else 0.0


def cham_bo_nho(khoi):
    for i in range(0, len(khoi), BLOCK):
        khoi[i] = 1


def chiem_bo_nho(do_do, muc, giay):
    """Cấp phát từng khối 32 MB đến khi chỉ số đạt mức, rồi giữ đến hết giây."""
    giu = []
    han = time.time() + 300
    while do_do() < muc and time.time() < han:
        khoi = bytearray(32 * 1024 * 1024)
        cham_bo_nho(khoi)
        giu.append(khoi)
        time.sleep(0.1)
    print(f"Đã giữ {len(giu) * 32} MB, chỉ số đạt {do_do():.1f}%, giữ {giay:.0f} giây", flush=True)
    bat_dau = time.time()
    while time.time() - bat_dau < giay:
        time.sleep(1)
        # Nếu hệ điều hành đẩy bớt sang swap thì bổ sung cho chỉ số không tụt xuống
        if do_do() < muc - 3 and time.time() < han + giay:
            khoi = bytearray(32 * 1024 * 1024)
            cham_bo_nho(khoi)
            giu.append(khoi)
    return len(giu)


def _vong_cpu(ty_le, han):
    """Mỗi chu kỳ 0,1 giây, chạy kín phần ty_le rồi nghỉ phần còn lại."""
    while time.time() < han:
        dau = time.time()
        while time.time() - dau < 0.1 * ty_le:
            pass
        time.sleep(max(0.0, 0.1 * (1 - ty_le)))


def cpu(giay, muc):
    han = time.time() + giay
    ds = [multiprocessing.Process(target=_vong_cpu, args=(muc / 100, han)) for _ in range(os.cpu_count() or 1)]
    for p in ds:
        p.start()
    for p in ds:
        p.join()
    print(f"Đã chạy {len(ds)} tiến trình, mỗi tiến trình chiếm khoảng {muc:g}% một nhân", flush=True)


def ram(giay, muc):
    chiem_bo_nho(phan_tram_ram, muc, giay)


def swap(giay, muc):
    if meminfo()["SwapTotal"] == 0:
        sys.exit("Máy chưa bật swap. Bật swap 512 MB bằng bốn lệnh:\n"
                 "  sudo fallocate -l 512M /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile\n"
                 "rồi chạy lại. Sau khi thử xong tắt bằng: sudo swapoff /swapfile && sudo rm /swapfile")
    chiem_bo_nho(phan_tram_swap, muc, giay)


def dia(giay, muc):
    duong_dan = os.path.expanduser("~/gay_dia_day.bin")
    tong, dung, _ = shutil.disk_usage(os.path.expanduser("~"))
    can = int(tong * muc / 100) - dung
    if can <= 0:
        sys.exit(f"Ổ đĩa đã dùng {100 * dung / tong:.1f}%, không thấp hơn mức {muc:g}%")
    if can > 0.5 * tong:
        sys.exit("Cần tạo tệp quá lớn so với ổ đĩa, dừng để an toàn")
    try:
        with open(duong_dan, "wb") as f:
            os.posix_fallocate(f.fileno(), 0, can)
        tong, dung, _ = shutil.disk_usage(os.path.expanduser("~"))
        print(f"Đã tạo tệp {can // 2**20} MB, ổ đĩa dùng {100 * dung / tong:.1f}%, giữ {giay:.0f} giây", flush=True)
        time.sleep(giay)
    finally:
        if os.path.exists(duong_dan):
            os.remove(duong_dan)
            print("Đã xóa tệp", flush=True)


def dia_io(giay, toc_do):
    duong_dan = os.path.expanduser("~/gay_dia_io.bin")
    khoi = os.urandom(1024 * 1024)
    so_mb = max(int(toc_do), 1)
    bat_dau = time.time()
    try:
        with open(duong_dan, "wb") as f:
            while time.time() - bat_dau < giay:
                dau_giay = time.time()
                for _ in range(so_mb):
                    f.write(khoi)
                f.flush()
                os.fsync(f.fileno())
                if f.tell() > 400 * 1024 * 1024:
                    f.seek(0)
                    f.truncate()
                con_lai = 1 - (time.time() - dau_giay)
                if con_lai > 0:
                    time.sleep(con_lai)
        print(f"Đã ghi khoảng {so_mb} MB mỗi giây trong {giay:.0f} giây", flush=True)
    finally:
        if os.path.exists(duong_dan):
            os.remove(duong_dan)


def mang(giay, toc_do):
    may_chu = socket.socket()
    may_chu.bind(("127.0.0.1", 0))
    may_chu.listen(1)
    cong = may_chu.getsockname()[1]

    def nhan():
        ket_noi, _ = may_chu.accept()
        while ket_noi.recv(1 << 20):
            pass

    threading.Thread(target=nhan, daemon=True).start()
    khach = socket.create_connection(("127.0.0.1", cong))
    khoi = b"x" * (1 << 20)
    so_mb = max(int(toc_do), 1)
    bat_dau = time.time()
    while time.time() - bat_dau < giay:
        dau_giay = time.time()
        for _ in range(so_mb):
            khach.sendall(khoi)
        con_lai = 1 - (time.time() - dau_giay)
        if con_lai > 0:
            time.sleep(con_lai)
    khach.close()
    may_chu.close()
    print(f"Đã gửi khoảng {so_mb} MB mỗi giây qua card lặp lại trong {giay:.0f} giây", flush=True)


LOAI = {"cpu": cpu, "ram": ram, "swap": swap, "dia": dia, "dia_io": dia_io, "mang": mang}

def chay_rieng(*lenh):
    return subprocess.call([sys.executable, os.path.abspath(__file__), *lenh])


def tat_ca():
    la_root = getattr(os, "geteuid")() == 0
    thu_muc = os.path.dirname(os.path.abspath(__file__))
    tam_swap = False
    if la_root and meminfo()["SwapTotal"] == 0:
        lenh = ("fallocate -l 512M /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile")
        if subprocess.call(lenh, shell=True) == 0:
            tam_swap = True
            print("Đã bật swap tạm 512 MB", flush=True)
    viec = [("cpu", []), ("ram", []), ("dia", []), ("dia_io", []), ("mang", []), ("swap", [])]
    mang_loi = os.path.join(thu_muc, "gay_loi_mang_that.py")
    try:
        for ten, them in viec:
            print(f"\n=== {ten} ===", flush=True)
            chay_rieng(ten, "100", *them)
            time.sleep(60)
        for ten in ("goi_rot", "loi_mang"):
            print(f"\n=== {ten} ===", flush=True)
            if la_root and os.path.exists(mang_loi):
                subprocess.call([sys.executable, mang_loi, ten, "100"])
                time.sleep(60)
            else:
                print(f"Bỏ qua, cần sudo và tệp gay_loi_mang_that.py cùng thư mục. Chạy riêng: sudo python3 gay_loi_mang_that.py {ten} 100")
    finally:
        if tam_swap:
            subprocess.call("swapoff /swapfile; rm -f /swapfile", shell=True)
            print("Đã tắt và xóa swap tạm", flush=True)
    print("\nXong cả lượt. Chờ khoảng 1 phút rồi xem tin trên Telegram và Discord.", flush=True)


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "tat_ca":
        tat_ca()
        sys.exit(0)
    if len(sys.argv) < 2 or sys.argv[1] not in LOAI:
        sys.exit(__doc__)
    loai = sys.argv[1]
    giay = float(sys.argv[2]) if len(sys.argv) > 2 else 100.0
    muc = float(sys.argv[3]) if len(sys.argv) > 3 else MACDINH[loai]
    print(f"Tạo sự cố {loai} thật trong {giay:.0f} giây, mức {muc:g}", flush=True)
    LOAI[loai](giay, muc)
    print("Xong. Chờ khoảng 1 phút để cảnh báo được gửi.", flush=True)
