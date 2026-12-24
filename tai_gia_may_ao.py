"""Tạo tải mô phỏng trên máy ảo để các máy có số liệu khác nhau.

Tải gồm hai phần chạy thật trên máy ảo, không giả số liệu:
- CPU: mức dùng dao động hình sin giữa mức nền và mức đỉnh trong một chu kỳ.
- RAM: giữ cố định một lượng bộ nhớ, giống bộ đệm của cơ sở dữ liệu.

Các mức CPU tính theo tỷ lệ của cả máy, từ 0 đến 1, và bị chặn ở 0,5
để tải mô phỏng không tự gây ra cảnh báo thật.

Ví dụ:
    python tai_gia_may_ao.py --cpu-nen 0.05 --cpu-dinh 0.40 --chu-ky 180
    python tai_gia_may_ao.py --cpu-nen 0.15 --cpu-dinh 0.15 --ram-mb 250
"""
import argparse
import math
import os
import time

TRAN_CPU = 0.5
LAT = 0.1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cpu-nen", type=float, default=0.0, help="mức CPU thấp nhất của cả máy, từ 0 đến 1")
    ap.add_argument("--cpu-dinh", type=float, default=0.0, help="mức CPU cao nhất của cả máy, từ 0 đến 1")
    ap.add_argument("--chu-ky", type=float, default=180.0, help="chu kỳ dao động, tính bằng giây")
    ap.add_argument("--ram-mb", type=int, default=0, help="lượng RAM giữ cố định, tính bằng MB")
    a = ap.parse_args()

    nen = min(max(a.cpu_nen, 0.0), TRAN_CPU)
    dinh = min(max(a.cpu_dinh, nen), TRAN_CPU)
    so_nhan = os.cpu_count() or 1

    giu = None
    if a.ram_mb > 0:
        giu = bytearray(a.ram_mb * 1024 * 1024)
        for i in range(0, len(giu), 4096):
            giu[i] = 1
    print(f"CPU {nen:.0%} đến {dinh:.0%} của cả máy ({so_nhan} nhân), RAM giữ {a.ram_mb} MB", flush=True)

    t0 = time.time()
    while True:
        pha = 0.5 - 0.5 * math.cos(2 * math.pi * (time.time() - t0) / a.chu_ky)
        muc = nen + (dinh - nen) * pha
        ban = min(1.0, muc * so_nhan) * LAT
        t = time.time()
        while time.time() - t < ban:
            pass
        time.sleep(max(0.0, LAT - ban))


if __name__ == "__main__":
    main()
