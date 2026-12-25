"""Xử lý một cảnh báo: lấy số liệu, nhờ AI nhận định, vẽ ảnh, gửi đi."""
import csv
import time
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from prometheus_client import Gauge  # type: ignore

from ai_tom_tat import tom_tat
from common.config import DOI_TOI, MAT_DU_LIEU_GIAY, NGUONG_CANH_BAO, THU_MUC_ANH, THU_MUC_DU_AN, nguong, thoi_gian_xac_nhan
from common.logger import configure_logger
from gui_tin import gui_discord, gui_telegram
from thu_thap import lay_du_lieu
from ve_anh import ve

logger = configure_logger("xu_ly")

# Chỉ số cho Grafana: đánh dấu thời điểm gửi cảnh báo trên biểu đồ và hiển thị độ trễ gần nhất
LAN_CUOI_GUI = Gauge("canh_bao_lan_cuoi_timestamp_seconds", "Thời điểm gửi cảnh báo gần nhất", ["host", "loai", "muc"])
DO_TRE_GAN_NHAT = Gauge("canh_bao_do_tre_giay", "Giây từ mẫu xác nhận đến lúc gửi cảnh báo gần nhất", ["host", "loai", "muc"])

TEN_LOAI = {
    "RAM_CAO": "RAM cao",
    "CPU_CAO": "CPU cao",
    "DIA_DAY_C": "Ổ đĩa C đầy",
    "DIA_DAY_D": "Ổ đĩa D đầy",
    "DIA_DAY": "Ổ đĩa đầy",
    "SWAP_CAO": "Swap cao",
    "PIN_YEU": "Pin yếu",
    "GOI_ROT": "Mạng rớt gói",
    "MAT_DU_LIEU": "Mất dữ liệu từ thiết bị",
    "DIA_IO_CAO": "Ổ đĩa đọc ghi cao",
    "MANG_CAO": "Mạng tải cao",
    "LOI_MANG": "Card mạng báo lỗi",
    "KHOI_DONG_LAI": "Máy khởi động lại",
}
DON_VI = {
    "MAT_DU_LIEU": " giây", "GOI_ROT": " gói/giây", "DIA_IO_CAO": " MB/giây", "MANG_CAO": " MB/giây",
    "LOI_MANG": " lỗi/giây", "KHOI_DONG_LAI": " giây",
}
TEN_MUC = {"canh_bao": "CẢNH BÁO", "nghiem_trong": "NGHIÊM TRỌNG"}
FILE_DO_TRE = THU_MUC_DU_AN / "benchmark.csv"


def ghi_do_tre(hang):
    """Ghi thời gian từng bước của cảnh báo thật vào benchmark.csv để đo độ trễ."""
    moi = not FILE_DO_TRE.exists()
    with open(FILE_DO_TRE, "a", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        if moi:
            w.writerow([
                "thoi_gian_mau_xac_nhan", "may", "loai", "muc", "giay_cho_so_lieu", "giay_lay_so_lieu",
                "giay_ai", "giay_ve_anh", "giay_gui", "giay_tu_mau_xac_nhan_den_gui",
                "giay_tu_luc_bat_dau_vuot_den_gui",
            ])
        w.writerow(hang)


def dong_nguong(host, loai, muc):
    """Dòng nêu ngưỡng của máy này đã bị vượt và thời gian vượt liên tục. Loại không có ngưỡng thì trả chuỗi rỗng."""
    khoa = "DIA_DAY" if loai.startswith("DIA_DAY") else loai
    if khoa == "MAT_DU_LIEU":
        return f"Ngưỡng: quá {MAT_DU_LIEU_GIAY} giây không nhận được số liệu"
    if khoa == "KHOI_DONG_LAI":
        return "Dấu hiệu: thời gian chạy của máy bị đặt lại về gần 0, giá trị là số giây máy đã chạy từ lúc khởi động"
    if khoa not in NGUONG_CANH_BAO:
        return ""
    canh_bao, nghiem_trong = nguong(khoa, host)
    moc = nghiem_trong if muc == "nghiem_trong" else canh_bao
    don_vi = DON_VI.get(khoa, "%")
    so = f"{moc:g}".replace(".", ",")
    huong = "dưới" if khoa == "PIN_YEU" else "trên"
    cho = thoi_gian_xac_nhan(muc)
    if cho <= 0:
        return f"Ngưỡng: {huong} {so}{don_vi}, báo ngay khi vượt"
    return f"Ngưỡng: {huong} {so}{don_vi}, kéo dài liên tục {cho} giây"


def nhan_dinh_du_phong(canh_bao, du_lieu):
    """Dùng khi AI không trả lời được: nêu số liệu và tiến trình tốn nhất, không suy diễn."""
    dong = [f"Nhận định: {canh_bao['ten_loai']}, giá trị {canh_bao['gia_tri']}{canh_bao['don_vi']}, vượt ngưỡng cảnh báo."]
    if du_lieu["top_cpu"] and canh_bao["loai"] == "CPU_CAO":
        t, v = du_lieu["top_cpu"][0]
        dong.append(f"Tiến trình tốn CPU nhất lúc này là {t} với {v:.1f}%.")
    elif du_lieu["top_ram"]:
        t, v = du_lieu["top_ram"][0]
        dong.append(f"Tiến trình tốn RAM nhất lúc này là {t} với {v:.0f} MB.")
    dong.append("Đề xuất: kiểm tra các tiến trình trên và đóng bớt ứng dụng không cần thiết.")
    return "\n".join(dong)


def gia_tri_o_dia(loai, du_lieu, t_canh_bao, dia=None):
    """Với cảnh báo ổ đĩa, trả về dạng 'đã dùng/tổng GB' lấy tại điểm gần lúc cảnh báo nhất. Không có thì trả None."""
    if loai == "RAM_CAO":
        c = du_lieu.get("chuoi", {})
        d, f = c.get("ram_dung_gb"), c.get("ram_trong_gb")
        if not d or not f:
            return None
        gd = min(d, key=lambda p: abs(p[0] - t_canh_bao))[1]
        gf = min(f, key=lambda p: abs(p[0] - t_canh_bao))[1]
        return f"{gd:.1f}/{gd + gf:.1f} GB".replace(".", ",")
    if not loai.startswith("DIA_DAY"):
        return None
    o = dia or (loai[-1] + ":")
    gb = du_lieu.get("disk_gb", {})
    da_dung = gb.get("da_dung", {}).get(o)
    con_trong = gb.get("con_trong", {}).get(o)
    if not da_dung or not con_trong:
        return None
    d = min(da_dung, key=lambda p: abs(p[0] - t_canh_bao))[1]
    t = min(con_trong, key=lambda p: abs(p[0] - t_canh_bao))[1]
    return f"{d:.0f}/{d + t:.0f} GB".replace(".", ",")


def doi_thoi_gian(thoi_gian):
    """Đổi chuỗi thời gian của bản ghi thành mốc giây. Không đọc được thì coi là vừa xảy ra."""
    try:
        return datetime.strptime(thoi_gian, "%Y-%m-%d %H:%M:%S").timestamp()
    except (ValueError, TypeError):
        return time.time() - 2


def xu_ly_canh_bao(host, loai, gia_tri, thoi_gian, chay_thu=False, muc="nghiem_trong", dia=None):
    bat_dau = time.time()
    t_canh_bao = doi_thoi_gian(thoi_gian)
    # Chờ để số liệu sau thời điểm cảnh báo kịp đi qua Kafka và Prometheus
    cho = t_canh_bao + DOI_TOI - time.time()
    if cho > 0:
        time.sleep(cho)
    canh_bao = {
        "host": host,
        "loai": loai,
        "ten_loai": TEN_LOAI.get(loai, loai) if not (loai == "DIA_DAY" and dia) else f"Ổ đĩa {dia} đầy",
        "muc": muc,
        "ten_muc": TEN_MUC.get(muc, "CẢNH BÁO"),
        "dia": dia,
        "don_vi": DON_VI.get(loai, "%"),
        "gia_tri": gia_tri,
        "thoi_gian": thoi_gian,
        "chay_thu": chay_thu,
    }

    t0 = time.time()
    du_lieu = lay_du_lieu(host, t_canh_bao)
    t_so_lieu = time.time() - t0
    if chay_thu and loai == "GOI_ROT":
        tong = du_lieu["chuoi"].get("rot_tong", [])
        if not tong or max(v for _, v in tong) < 1:
            # Máy thật không rớt gói, dựng đoạn mô phỏng quanh lúc cảnh báo để minh họa ảnh
            moc = [t for t, _ in du_lieu["chuoi"].get("cpu", [])] or [t_canh_bao]
            du_lieu["chuoi"]["rot_tong"] = [
                (t, float(gia_tri) if t_canh_bao - 12 <= t <= t_canh_bao + 5 else 0.0) for t in moc
            ]
            canh_bao["mo_phong"] = True
    gia_tri_gb = gia_tri_o_dia(loai, du_lieu, t_canh_bao, dia)
    if gia_tri_gb:
        # Ghi cả phần trăm để đối chiếu thẳng với ngưỡng, kèm dung lượng cho dễ hình dung
        if isinstance(gia_tri, (int, float)):
            phan_tram_chu = f"{gia_tri:g}".replace(".", ",")
            gia_tri_gb = f"{phan_tram_chu}% ({gia_tri_gb})"
        canh_bao["gia_tri_chu"] = gia_tri_gb

    t0 = time.time()
    nhan_dinh = tom_tat(canh_bao, du_lieu)
    t_ai = time.time() - t0
    if nhan_dinh:
        # Gemini hay viết số thập phân bằng dấu chấm, đổi sang dấu phẩy cho đồng nhất với phần còn lại
        nhan_dinh = re.sub(r"(\d)\.(\d)", r"\1,\2", nhan_dinh)
        # Số đứng trước chữ "phần trăm" thì viết thành ký hiệu %
        nhan_dinh = re.sub(r"(\d)\s*phần trăm", r"\1%", nhan_dinh)
    nguon = "Gemini"
    if not nhan_dinh:
        nhan_dinh = nhan_dinh_du_phong(canh_bao, du_lieu)
        nguon = "AI chưa phản hồi, dùng nhận định tự động"

    t0 = time.time()
    anh = ve(canh_bao, du_lieu)
    t_ve = time.time() - t0

    THU_MUC_ANH.mkdir(parents=True, exist_ok=True)
    duong_dan = THU_MUC_ANH / f"{datetime.now():%Y%m%d_%H%M%S}_{loai}.png"
    duong_dan.write_bytes(anh)

    if isinstance(gia_tri, float) and gia_tri.is_integer():
        gia_tri = int(gia_tri)
    gia_tri_hien_thi = canh_bao.get("gia_tri_chu") or f"{gia_tri}".replace(".", ",") + canh_bao["don_vi"]
    bieu_tuong = "🔴" if muc == "nghiem_trong" else "🟠"
    dong_tin = [
        f"{'[CHẠY THỬ] ' if chay_thu else ''}{bieu_tuong} {canh_bao['ten_muc']}: {canh_bao['ten_loai']}",
        f"Thiết bị: {host}",
        f"Giá trị: {gia_tri_hien_thi}",
    ]
    nguong_dong = dong_nguong(host, loai, muc)
    if nguong_dong:
        dong_tin.append(nguong_dong)
    dong_tin.append(f"Thời điểm: {thoi_gian}")
    if nguon == "Gemini":
        dong_tin += ["", nhan_dinh.strip()]
    chu_thich = "\n".join(dong_tin)
    t0 = time.time()
    # Gửi hai nơi song song, thời gian gửi chỉ còn bằng nơi chậm hơn
    with ThreadPoolExecutor(max_workers=2) as pool:
        f_tele = pool.submit(gui_telegram, anh, chu_thich)
        f_disc = pool.submit(gui_discord, anh, chu_thich)
        ok_tele, ok_disc = f_tele.result(), f_disc.result()
    t_gui = time.time() - t0

    tong_tu_mau = time.time() - t_canh_bao
    if not chay_thu:
        LAN_CUOI_GUI.labels(host, loai, muc).set(time.time())
        DO_TRE_GAN_NHAT.labels(host, loai, muc).set(round(tong_tu_mau, 1))
        try:
            ghi_do_tre([
                thoi_gian, host, loai, muc, f"{max(cho, 0):.1f}", f"{t_so_lieu:.1f}", f"{t_ai:.1f}", f"{t_ve:.1f}",
                f"{t_gui:.1f}", f"{tong_tu_mau:.1f}", f"{tong_tu_mau + thoi_gian_xac_nhan(muc):.1f}",
            ])
        except OSError as loi:
            logger.error(f"Không ghi được benchmark.csv: {loi}")
    logger.info(
        f"Cảnh báo {loai} của {host}: số liệu {t_so_lieu:.1f}s, AI {t_ai:.1f}s, vẽ ảnh {t_ve:.1f}s, "
        f"gửi {t_gui:.1f}s, tổng xử lý {time.time() - bat_dau:.1f}s, từ mẫu xác nhận đến lúc gửi {tong_tu_mau:.1f}s, "
        f"Telegram {'ok' if ok_tele else 'lỗi'}, Discord {'ok' if ok_disc else 'không gửi'}, ảnh {duong_dan.name}"
    )
    return ok_tele or ok_disc
