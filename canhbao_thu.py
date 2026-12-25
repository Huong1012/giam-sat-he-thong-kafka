"""Chạy thử toàn bộ luồng cảnh báo một lần, không cần Kafka hay ksqlDB.
Với CPU, RAM, Swap và Pin, lấy điểm cao nhất (hoặc thấp nhất với Pin) trong vài phút gần nhất
làm thời điểm cảnh báo. Ảnh gửi đi sẽ ghi rõ CHẠY THỬ.
Cách dùng: python canhbao_thu.py [RAM_CAO|CPU_CAO|SWAP_CAO|PIN_YEU|DIA_DAY_C|DIA_DAY_D|DIA_DAY|GOI_ROT|DIA_IO_CAO|MANG_CAO|LOI_MANG|KHOI_DONG_LAI|MAT_DU_LIEU] [canh_bao|nghiem_trong]"""
import sys
import time
from datetime import datetime

from common.config import NGUONG_CANH_BAO, TEN_MAY, nguong
from thu_thap import lay_du_lieu
from xu_ly import xu_ly_canh_bao

loai = sys.argv[1] if len(sys.argv) > 1 else "RAM_CAO"
MAU_CHAY_THU = {"DIA_IO_CAO": 75.0, "MANG_CAO": 30.0, "LOI_MANG": 3.0, "KHOI_DONG_LAI": 25.0}
muc = sys.argv[2] if len(sys.argv) > 2 else None
dia = None
du_lieu = lay_du_lieu(TEN_MAY)
chuoi = {"RAM_CAO": "ram", "CPU_CAO": "cpu", "SWAP_CAO": "swap", "PIN_YEU": "pin", "GOI_ROT": "rot_tong"}.get(loai)

t_dinh, gia_tri = time.time() - 15, 0.0
if chuoi and du_lieu["chuoi"].get(chuoi):
    chon = min if loai == "PIN_YEU" else max
    t_dinh, gia_tri = chon(du_lieu["chuoi"][chuoi], key=lambda p: p[1])
    if loai == "GOI_ROT" and gia_tri <= 0:
        t_dinh, gia_tri = time.time() - 15, 12.0  # Máy bình thường không rớt gói, đặt giá trị mẫu để thử ảnh
elif loai == "DIA_DAY":
    if du_lieu["disk"]:
        dia, gia_tri = max(du_lieu["disk"].items(), key=lambda p: p[1])
elif loai.startswith("DIA_DAY_"):
    gia_tri = du_lieu["disk"].get(loai[-1] + ":", 0.0)
elif loai == "MAT_DU_LIEU":
    gia_tri = 45.0
elif loai in MAU_CHAY_THU:
    # Các loại này máy bình thường không có, đặt giá trị mẫu để thử ảnh và tin
    gia_tri = MAU_CHAY_THU[loai]

if muc is None:
    # Không chỉ định mức thì chọn theo giá trị so với ngưỡng, để ngưỡng ghi trong tin khớp với số liệu
    khoa = "DIA_DAY" if loai.startswith("DIA_DAY") else loai
    if khoa in NGUONG_CANH_BAO:
        nguong_cb, nguong_nt = nguong(khoa, TEN_MAY)
        muc = "nghiem_trong" if (gia_tri <= nguong_nt if khoa == "PIN_YEU" else gia_tri >= nguong_nt) else "canh_bao"
    else:
        muc = "nghiem_trong"

thoi_gian = datetime.fromtimestamp(t_dinh).strftime("%Y-%m-%d %H:%M:%S")
print(f"Chạy thử cảnh báo {loai} lúc {thoi_gian}, giá trị {gia_tri:.1f}. Đây không phải cảnh báo thật, ảnh sẽ ghi CHẠY THỬ.")
xu_ly_canh_bao(TEN_MAY, loai, round(gia_tri, 1), thoi_gian, chay_thu=True, muc=muc, dia=dia)
