"""Dựng ảnh báo cáo sự cố: biểu đồ số liệu, tiến trình tốn tài nguyên và nhận định của AI."""
import io
from datetime import datetime

import matplotlib  # type: ignore

matplotlib.use("Agg")
import matplotlib.dates as mdates  # type: ignore  # noqa: E402
import matplotlib.pyplot as plt  # type: ignore  # noqa: E402
from matplotlib import font_manager  # type: ignore  # noqa: E402
from matplotlib.ticker import FuncFormatter  # type: ignore  # noqa: E402

from common.config import BUOC_GIAY, nguong as nguong_may  # noqa: E402
from thu_thap import tong_hai_chuoi  # noqa: E402

# Chọn phông có sẵn trong máy, ưu tiên phông hỗ trợ tiếng Việt đầy đủ
_PHONG = ["Segoe UI", "Arial", "DejaVu Sans"]
_co_san = {f.name for f in font_manager.fontManager.ttflist}
plt.rcParams["font.family"] = next((p for p in _PHONG if p in _co_san), "sans-serif")

NEN = "#111827"
O_NEN = "#1f2937"
CHU = "#e5e7eb"
CHU_MO = "#9ca3af"
LUOI = "#374151"
XANH_LA = "#34d399"
XANH_DUONG = "#60a5fa"
VANG = "#fbbf24"
DO = "#f87171"
CAM = "#fb923c"


def so(v, nd=1):
    """Số thập phân theo kiểu Việt Nam, dùng dấu phẩy."""
    return f"{v:.{nd}f}".replace(".", ",")


def _nhan_so(v, _vi_tri=None):
    """Nhãn trục số theo kiểu Việt Nam: dấu phẩy thập phân, bỏ số 0 thừa."""
    return f"{v:g}".replace(".", ",")


def _dinh_dang_truc(ax, tieu_de):
    ax.set_facecolor(O_NEN)
    ax.set_title(tieu_de, color=CHU, fontsize=11, loc="left", pad=8)
    ax.tick_params(colors=CHU_MO, labelsize=8)
    ax.yaxis.set_major_formatter(FuncFormatter(_nhan_so))
    for canh in ax.spines.values():
        canh.set_color(LUOI)
    ax.grid(color=LUOI, linewidth=0.6, alpha=0.7)


def _khong_co_du_lieu(ax):
    ax.text(0.5, 0.5, "Không có dữ liệu", color=CHU_MO, ha="center", va="center", transform=ax.transAxes)
    ax.set_xticks([])
    ax.set_yticks([])


def _ve_chuoi(ax, tieu_de, cac_duong, t_canh_bao, khoang, nguong=None, gioi_han_tren=None, duoi=False, hep=False, don_vi_nguong="%", gioi_han_duoi=0):
    """Vẽ một hoặc nhiều đường theo giờ thật. Có ngưỡng thì tô đỏ đoạn vượt ngưỡng."""
    _dinh_dang_truc(ax, tieu_de)
    co_ve = False
    da_co_nhan_vuot = False
    for chuoi, nhan, mau in cac_duong:
        if not chuoi:
            continue
        co_ve = True
        x = [datetime.fromtimestamp(t) for t, _ in chuoi]
        y = [v for _, v in chuoi]
        ax.plot(x, y, color=mau, linewidth=1.8, label=nhan if len(cac_duong) > 1 else "_nolegend_")
        if nguong:
            ax.fill_between(x, nguong, y, where=[(v <= nguong) if duoi else (v >= nguong) for v in y], color=DO, alpha=0.55,
                            interpolate=True,
                            label=("_nolegend_" if da_co_nhan_vuot else ("Dưới ngưỡng" if duoi else "Vượt ngưỡng")))
            da_co_nhan_vuot = True
    if not co_ve:
        _khong_co_du_lieu(ax)
        return
    ax.set_xlim(datetime.fromtimestamp(khoang[0]), datetime.fromtimestamp(khoang[1]))
    ax.set_ylim(bottom=gioi_han_duoi, top=gioi_han_tren)
    if gioi_han_tren is None and all(v <= 0 for chuoi, _, _ in cac_duong for _, v in chuoi):
        ax.set_ylim(0, 1)
    if nguong:
        ax.axhline(nguong, color=DO, linestyle="--", linewidth=1, label=f"Ngưỡng {nguong:.0f}{don_vi_nguong}")
    ax.axvline(datetime.fromtimestamp(t_canh_bao), color=CHU, linestyle=":", linewidth=1.3, label="Lúc cảnh báo")
    ax.xaxis.set_major_locator(mdates.AutoDateLocator(maxticks=4, minticks=3))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S"))
    ax.legend(facecolor=O_NEN, edgecolor=LUOI, labelcolor=CHU, fontsize=7 if hep else 8,
              loc="upper center", bbox_to_anchor=(0.5, -0.17),
              ncol=2 if hep else ((3 if len(cac_duong) > 1 else 2) if nguong else 3))


def _ve_o_dia(ax, ten, da_dung, con_trong, t_canh_bao, khoang, moc, tieu_de=None):
    """Một ổ đĩa: đường phần trăm dung lượng đã dùng, cùng kiểu với biểu đồ CPU và RAM, vạch ngưỡng đĩa đầy là moc."""
    ten_o = tieu_de or f"Ổ {ten.rstrip(':')}"
    if not da_dung or not con_trong:
        _dinh_dang_truc(ax, f"{ten_o} (%)")
        _khong_co_du_lieu(ax)
        return
    n = min(len(da_dung), len(con_trong))
    chuoi = []
    for (t, d), (_, tr) in zip(da_dung[-n:], con_trong[-n:]):
        if d + tr > 0:
            chuoi.append((t, d / (d + tr) * 100))
    if len(chuoi) == 1:
        # Mới có một điểm thì kéo dài thêm một bước để vẫn thấy đường
        chuoi.append((chuoi[0][0] + BUOC_GIAY, chuoi[0][1]))
    tong = max(d + t for (_, d), (_, t) in zip(da_dung[-n:], con_trong[-n:]))
    # Dung lượng ổ đĩa đổi chậm nên thu hẹp trục dưới để thấy rõ mức đang dùng so với ngưỡng
    gia_tri = [v for _, v in chuoi]
    day = max(0, int((min(gia_tri + [moc]) - 20) // 10 * 10)) if gia_tri else 0
    _ve_chuoi(ax, f"{ten_o} (%), tổng {so(tong, 1 if tong < 100 else 0)} GB", [(chuoi, "Đã dùng", VANG)],
              t_canh_bao, khoang, nguong=moc, gioi_han_tren=100, gioi_han_duoi=day)


def _ve_thanh(ax, tieu_de, muc, don_vi, toi_da=None, nguong=None):
    _dinh_dang_truc(ax, tieu_de)
    if not muc:
        _khong_co_du_lieu(ax)
        return
    # Tiến trình trùng tên thì đánh số (1), (2) để phân biệt từng thanh
    tong_ten = {}
    for m in muc:
        tong_ten[m[0]] = tong_ten.get(m[0], 0) + 1
    da_dem = {}
    ten_day_du = []
    for m in muc:
        if tong_ten[m[0]] > 1:
            da_dem[m[0]] = da_dem.get(m[0], 0) + 1
            ten_day_du.append(f"{m[0][:13]}… ({da_dem[m[0]]})" if len(m[0]) > 17 else f"{m[0]} ({da_dem[m[0]]})")
        else:
            ten_day_du.append((m[0][:16] + "…") if len(m[0]) > 17 else m[0])
    ten = ten_day_du[::-1]
    gia_tri = [m[1] for m in muc][::-1]
    mau = [DO if (nguong and v >= nguong) else XANH_DUONG for v in gia_tri]
    # Dùng vị trí số thay cho tên, vì nhiều tiến trình có thể trùng tên
    vi_tri = list(range(len(ten)))
    ax.barh(vi_tri, gia_tri, color=mau, height=0.6)
    ax.set_yticks(vi_tri)
    ax.set_yticklabels(ten)
    ax.set_xlim(0, toi_da if toi_da else (max(gia_tri) * 1.3 or 1))
    ax.xaxis.set_major_formatter(FuncFormatter(_nhan_so))
    for i, v in enumerate(gia_tri):
        ax.text(v, i, f" {so(v, 0 if don_vi == ' MB' else 1)}{don_vi}", va="center", color=CHU, fontsize=8)
    if nguong:
        ax.axvline(nguong, color=DO, linestyle="--", linewidth=1)
    ax.grid(axis="y", visible=False)


def ve(canh_bao, du_lieu):
    """Trả về nội dung ảnh PNG dạng bytes."""
    t_cb = du_lieu["t_canh_bao"]
    host = canh_bao["host"]

    def ng(loai):
        """Ngưỡng cảnh báo của máy này, dùng làm vạch trên biểu đồ."""
        return nguong_may(loai, host)[0]

    khoang = (du_lieu["bat_dau"], du_lieu["ket_thuc"])

    fig = plt.figure(figsize=(9.2, 12.4), dpi=140, facecolor=NEN)
    luoi = fig.add_gridspec(
        5, 6, height_ratios=[2.0, 2.0, 2.0, 1.7, 2.0], hspace=1.0, wspace=1.4,
        left=0.14, right=0.97, top=0.885, bottom=0.03,
    )

    # Dải tiêu đề
    tieu_de = f"{canh_bao.get('ten_muc', 'CẢNH BÁO')}: {canh_bao['ten_loai']}"
    if canh_bao.get("chay_thu"):
        tieu_de += "  (CHẠY THỬ)"
    fig.text(0.14, 0.955, tieu_de, color=VANG if canh_bao.get("chay_thu") else (CAM if canh_bao.get("muc") == "canh_bao" else DO), fontsize=20, fontweight="bold", va="center")
    gia_tri = canh_bao["gia_tri"]
    if isinstance(gia_tri, (int, float)):
        gia_tri_hien_thi = str(int(gia_tri)) if float(gia_tri).is_integer() else so(gia_tri)
    else:
        gia_tri_hien_thi = gia_tri
    gia_tri_hien_thi = canh_bao.get("gia_tri_chu") or f"{gia_tri_hien_thi}{canh_bao.get('don_vi', '%')}"
    ten_may = canh_bao['host']
    fig.text(0.14, 0.925,
            f"{ten_may}   |   Giá trị {gia_tri_hien_thi}   |   Lúc {canh_bao['thoi_gian']}",
            color=CHU, fontsize=10.5, va="center")

    c = du_lieu["chuoi"]
    # Hàng 1: CPU và RAM, mỗi chỉ số một biểu đồ riêng
    _ve_chuoi(fig.add_subplot(luoi[0, 0:3]), "CPU (%)", [(c.get("cpu"), "CPU", XANH_DUONG)],
              t_cb, khoang, nguong=ng("CPU_CAO"), gioi_han_tren=100)
    tieu_de_ram = "RAM (%)"
    if c.get("ram_dung_gb") and c.get("ram_trong_gb"):
        # Ghi tổng dung lượng và mức đang dùng tại lúc cảnh báo ngay trên tiêu đề cho dễ đọc
        n = min(len(c["ram_dung_gb"]), len(c["ram_trong_gb"]))
        tong_gb = max(d + t for (_, d), (_, t) in zip(c["ram_dung_gb"][-n:], c["ram_trong_gb"][-n:]))
        tieu_de_ram = f"RAM (%), tổng {so(tong_gb, 1)} GB"
    # RAM thường ở mức cao nên thu hẹp trục dưới để thấy rõ đoạn lên xuống quanh ngưỡng
    gia_tri_ram = [v for _, v in (c.get("ram") or [])]
    day_ram = max(0, int((min(gia_tri_ram + [ng("RAM_CAO")]) - 20) // 10 * 10)) if gia_tri_ram else 0
    _ve_chuoi(fig.add_subplot(luoi[0, 3:6]), tieu_de_ram, [(c.get("ram"), "RAM", VANG)],
              t_cb, khoang, nguong=ng("RAM_CAO"), gioi_han_tren=100, gioi_han_duoi=day_ram)
    # Hàng 2: đĩa và mạng
    loai_cb = canh_bao.get("loai")
    if loai_cb == "DIA_IO_CAO":
        _ve_chuoi(fig.add_subplot(luoi[1, 0:3]), "Đọc cộng ghi ổ đĩa (MB/s)",
                  [(tong_hai_chuoi(c.get("doc") or [], c.get("ghi") or [], 1024), "Tổng", DO)], t_cb, khoang,
                  nguong=ng("DIA_IO_CAO"), don_vi_nguong=" MB/s")
    else:
        _ve_chuoi(fig.add_subplot(luoi[1, 0:3]), "Đọc và ghi ổ đĩa (KB/s)",
                  [(c.get("doc"), "Đọc", XANH_LA), (c.get("ghi"), "Ghi", VANG)], t_cb, khoang)
    if loai_cb == "MANG_CAO":
        _ve_chuoi(fig.add_subplot(luoi[1, 3:6]), "Gửi cộng nhận qua mạng (MB/s)",
                  [(tong_hai_chuoi(c.get("gui") or [], c.get("nhan") or [], 1024), "Tổng", DO)], t_cb, khoang,
                  nguong=ng("MANG_CAO"), don_vi_nguong=" MB/s")
    else:
        _ve_chuoi(fig.add_subplot(luoi[1, 3:6]), "Tốc độ mạng (KB/s)",
                  [(c.get("gui"), "Gửi", XANH_LA), (c.get("nhan"), "Nhận", XANH_DUONG)], t_cb, khoang)
    # Hàng 3: mỗi ổ đĩa một biểu đồ riêng, tính bằng phần trăm dung lượng đã dùng
    gb = du_lieu["disk_gb"]
    cac_o = [o for o in sorted(set(gb["da_dung"]) & set(gb["con_trong"]))
             if gb["da_dung"][o] and gb["da_dung"][o][-1][1] + gb["con_trong"][o][-1][1] > 0][:3]
    if cac_o:
        rong = 6 // len(cac_o)
        for k, o in enumerate(cac_o):
            _ve_o_dia(fig.add_subplot(luoi[2, k * rong:(k + 1) * rong]), o,
                      gb["da_dung"][o], gb["con_trong"][o], t_cb, khoang, ng("DIA_DAY"))
    else:
        ax = fig.add_subplot(luoi[2, :])
        _dinh_dang_truc(ax, "Ổ đĩa (GB)")
        _khong_co_du_lieu(ax)
    # Hàng 4: gói rớt, swap và pin (pin chỉ có trên máy xách tay)
    co_pin = bool(c.get("pin"))
    cot = [(0, 2), (2, 4), (4, 6)] if co_pin else [(0, 3), (3, 6)]
    if canh_bao.get("loai") == "GOI_ROT":
        _ve_chuoi(fig.add_subplot(luoi[3, cot[0][0]:cot[0][1]]), "Gói rớt/giây (mô phỏng)" if canh_bao.get("mo_phong") else "Gói rớt mỗi giây (tổng vào và ra)",
                  [(c.get("rot_tong"), "Tổng", DO)], t_cb, khoang, nguong=ng("GOI_ROT"), hep=co_pin,
                  don_vi_nguong=" gói")
    elif loai_cb == "LOI_MANG":
        _ve_chuoi(fig.add_subplot(luoi[3, cot[0][0]:cot[0][1]]), "Lỗi card mạng mỗi giây (tổng vào và ra)",
                  [(c.get("loi_tong"), "Tổng", DO)], t_cb, khoang, nguong=ng("LOI_MANG"), hep=co_pin,
                  don_vi_nguong=" lỗi")
    else:
        _ve_chuoi(fig.add_subplot(luoi[3, cot[0][0]:cot[0][1]]), "Gói rớt mỗi giây",
                  [(c.get("rot_vao"), "Rớt vào", XANH_DUONG), (c.get("rot_ra"), "Rớt ra", VANG)],
                  t_cb, khoang, hep=co_pin)
    _ve_chuoi(fig.add_subplot(luoi[3, cot[1][0]:cot[1][1]]), "Swap (%)", [(c.get("swap"), "Swap", XANH_LA)],
              t_cb, khoang, nguong=ng("SWAP_CAO"), gioi_han_tren=100, hep=co_pin)
    if co_pin:
        _ve_chuoi(fig.add_subplot(luoi[3, cot[2][0]:cot[2][1]]), "Pin (%)", [(c.get("pin"), "Pin", VANG)],
                  t_cb, khoang, nguong=ng("PIN_YEU"), gioi_han_tren=100, duoi=True, hep=True)
    # Hàng 5: tiến trình tốn tài nguyên, lấy đúng thời điểm cảnh báo
    _ve_thanh(fig.add_subplot(luoi[4, 0:3]), "Top CPU (%)", du_lieu["top_cpu"], "%")
    _ve_thanh(fig.add_subplot(luoi[4, 3:6]), "Top RAM (MB)", du_lieu["top_ram"], " MB")

    bo_nho = io.BytesIO()
    fig.savefig(bo_nho, format="png", facecolor=NEN)
    plt.close(fig)
    return bo_nho.getvalue()
