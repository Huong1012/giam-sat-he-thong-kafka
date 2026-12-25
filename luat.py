"""Kiểm tra một ứng viên cảnh báo do ksqlDB gửi tới.

ksqlDB chỉ lọc thô bằng ngưỡng thấp. Ở đây xét ứng viên vượt ở mức cảnh báo hay nghiêm trọng.
Mức nghiêm trọng báo ngay khi mẫu vượt ngưỡng, vì cần biết sớm nhất có thể. Mức cảnh báo hỏi Prometheus
xem giá trị có vượt ngưỡng liên tục trong THOI_GIAN_XAC_NHAN giây vừa qua hay không, để lọc đỉnh tải thoáng qua.
Ngưỡng chung, ngưỡng riêng từng máy và thời gian lấy từ config.ini, nên đổi ngưỡng không cần sửa ksqlDB."""
import re

import requests  # type: ignore

from common.config import NGUONG_CANH_BAO, PROMETHEUS_URL, nguong, thoi_gian_xac_nhan
from common.logger import configure_logger

logger = configure_logger("luat")

BUOC_QUET = 5  # Prometheus thu thập mỗi 5 giây
LOOP = "/dev/loop.*"  # Ổ ảo của Linux, luôn đầy, bỏ qua

MUC_NGHIEM_TRONG = "nghiem_trong"
MUC_CANH_BAO = "canh_bao"


def _nhan_host(host):
    return host.replace("\\", "").replace('"', "")


def _hoi(truy_van):
    kq = requests.get(f"{PROMETHEUS_URL}/api/v1/query", params={"query": truy_van}, timeout=10)
    kq.raise_for_status()
    du_lieu = kq.json()
    if du_lieu.get("status") != "success":
        raise RuntimeError(f"Prometheus báo lỗi: {du_lieu.get('error')}")
    return du_lieu["data"]["result"]


def _truy_van(loai, host, nguong, so_giay):
    """Câu PromQL trả về kết quả khi giá trị vượt ngưỡng suốt so_giay giây, ngược lại trả về rỗng."""
    h = f'host="{_nhan_host(host)}"'
    toi_thieu = max(2, int(so_giay / BUOC_QUET * 0.6))
    cua_so = f"{so_giay}s"
    don = {"CPU_CAO": "system_cpu_percent", "RAM_CAO": "system_memory_percent", "SWAP_CAO": "system_swap_percent"}
    if loai in don:
        m = f"{don[loai]}{{{h}}}"
        return f"(min_over_time({m}[{cua_so}]) > {nguong}) and (count_over_time({m}[{cua_so}]) >= {toi_thieu})"
    if loai == "PIN_YEU":
        m = f"system_battery_percent{{{h}}}"
        return (
            f"(max_over_time({m}[{cua_so}]) < {nguong}) and (count_over_time({m}[{cua_so}]) >= {toi_thieu})"
            f" and on(host) (system_battery_plugged{{{h}}} == 0)"
        )
    if loai == "GOI_ROT":
        e = f"sum(system_network_drops_per_second{{{h}}})"
        return f"min_over_time(({e})[{cua_so}:{BUOC_QUET}s]) > {nguong}"
    if loai == "LOI_MANG":
        e = f"sum(system_network_errors_per_second{{{h}}})"
        return f"min_over_time(({e})[{cua_so}:{BUOC_QUET}s]) > {nguong}"
    if loai == "DIA_IO_CAO":
        # Tổng đọc và ghi, đổi từ KB/s sang MB/s
        e = f"(sum(system_disk_read_kbps{{{h}}}) + sum(system_disk_write_kbps{{{h}}})) / 1024"
        return f"min_over_time(({e})[{cua_so}:{BUOC_QUET}s]) > {nguong}"
    if loai == "MANG_CAO":
        e = f"(sum(system_network_sent_kbps{{{h}}}) + sum(system_network_recv_kbps{{{h}}})) / 1024"
        return f"min_over_time(({e})[{cua_so}:{BUOC_QUET}s]) > {nguong}"
    if loai == "DIA_DAY":
        e = f'max(system_disk_percent{{{h},disk!~"{LOOP}"}})'
        return f"min_over_time(({e})[{cua_so}:{BUOC_QUET}s]) > {nguong}"
    return None


def _vuot_cung(loai, gia_tri, nguong):
    return gia_tri < nguong if loai == "PIN_YEU" else gia_tri > nguong


def bao_ngay(host, loai, gia_tri_mau):
    """True nếu mẫu vượt ngưỡng nghiêm trọng của máy này và mức này không đòi xác nhận kéo dài, tức là báo ngay."""
    if loai not in NGUONG_CANH_BAO or thoi_gian_xac_nhan(MUC_NGHIEM_TRONG) > 0:
        return False
    return isinstance(gia_tri_mau, (int, float)) and _vuot_cung(loai, gia_tri_mau, nguong(loai, host)[1])


def kiem_tra(host, loai, gia_tri_mau):
    """Trả về (mức, giá trị nhỏ nhất trong cửa sổ) nếu được xác nhận, không thì None.
    Mức nghiêm trọng được xét trước. Lỗi truy vấn Prometheus thì ném ngoại lệ."""
    if loai == "KHOI_DONG_LAI":
        # Máy khởi động lại là thông tin cần biết, không phải sự cố vượt ngưỡng nên chỉ ở mức cảnh báo
        return MUC_CANH_BAO, gia_tri_mau
    if loai not in NGUONG_CANH_BAO:
        return MUC_NGHIEM_TRONG, gia_tri_mau
    canh_bao, nghiem_trong = nguong(loai, host)
    for muc, moc in ((MUC_NGHIEM_TRONG, nghiem_trong), (MUC_CANH_BAO, canh_bao)):
        cho = thoi_gian_xac_nhan(muc)
        if cho <= 0:
            # Không yêu cầu kéo dài: so thẳng giá trị của bản ghi
            if isinstance(gia_tri_mau, (int, float)) and _vuot_cung(loai, gia_tri_mau, moc):
                return muc, gia_tri_mau
            continue
        ket_qua = _hoi(_truy_van(loai, host, moc, cho))
        if ket_qua:
            return muc, float(ket_qua[0]["value"][1])
    return None


def o_dia_nang_nhat(host):
    """Tên ổ đĩa đầy nhất của máy (bỏ ổ ảo) và phần trăm đã dùng. Không có thì trả (None, None)."""
    h = f'host="{_nhan_host(host)}"'
    ket_qua = _hoi(f'topk(1, system_disk_percent{{{h},disk!~"{LOOP}"}})')
    if not ket_qua:
        return None, None
    return ket_qua[0]["metric"].get("disk"), float(ket_qua[0]["value"][1])


def loai_theo_o_dia(ten_o):
    """Ổ kiểu Windows (C:, D:) giữ tên cũ DIA_DAY_C, DIA_DAY_D. Ổ khác dùng chung DIA_DAY."""
    m = re.fullmatch(r"([A-Za-z]):", ten_o or "")
    return f"DIA_DAY_{m.group(1).upper()}" if m else "DIA_DAY"
