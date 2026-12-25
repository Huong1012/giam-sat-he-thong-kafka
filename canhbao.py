import json
import time
from collections import deque
from datetime import datetime

from confluent_kafka import OFFSET_END, Consumer  # type: ignore
from prometheus_client import start_http_server  # type: ignore

from common.config import CANHBAO_KAFKA_CONF, CONG_METRICS_CANHBAO, KHOANG_NGHI, KHOANG_NGHI_RIENG, THOI_GIAN_NGHIEM_TRONG, THOI_GIAN_XAC_NHAN, THU_MUC_DU_AN, TOPIC_CANH_BAO, nguong, thoi_gian_xac_nhan, ten_hien_thi
from common.logger import configure_logger
from luat import MUC_CANH_BAO, MUC_NGHIEM_TRONG, bao_ngay, kiem_tra, loai_theo_o_dia, o_dia_nang_nhat
from xu_ly import xu_ly_canh_bao

logger = configure_logger("canhbao")

GIAN_CACH_KIEM = 5  # Không hỏi Prometheus quá một lần mỗi 5 giây cho cùng một máy và loại
TUOI_TOI_DA = 30  # Ứng viên chờ trong Kafka lâu hơn số giây này bị bỏ qua, vì số liệu hiện tại không còn khớp
CUA_SO_LECH = 300  # Độ lệch đồng hồ của máy gửi ước lượng trên số mẫu trong khoảng này, tính bằng giây
FILE_TRANG_THAI = THU_MUC_DU_AN / "trang_thai_canh_bao.json"
LOAI_RESET_KHI_BINH_THUONG = {"DIA_DAY"}  # Loại có khoảng nghỉ dài: về hẳn dưới ngưỡng thì cho báo lại ngay
BIEN_DO_RESET = 5  # Phải thấp hơn ngưỡng cảnh báo ít nhất số điểm phần trăm này, tránh dao động quanh ngưỡng
lan_gui_cuoi = {}  # (máy, loại, mức) -> lúc gửi cuối
lan_kiem_cuoi = {}  # (máy, loại) -> lúc kiểm tra cuối
da_bao_loai_bo = {}  # (máy, loại) -> lúc ghi nhật ký loại bỏ gần nhất, để không ghi dày
mau_tuoi = {}  # máy -> các cặp (lúc nhận, tuổi thô), để ước lượng độ lệch đồng hồ
da_bao_cu = {}  # máy -> lúc ghi nhật ký bỏ ứng viên cũ gần nhất


def doc_trang_thai():
    """Nạp lại các lần gửi trước, để chạy lại chương trình không báo lặp lại."""
    try:
        with open(FILE_TRANG_THAI, encoding="utf-8") as f:
            for khoa, lúc in json.load(f).items():
                host, loai, muc = khoa.split("|")
                lan_gui_cuoi[(host, loai, muc)] = float(lúc)
    except FileNotFoundError:
        pass
    except Exception as e:
        logger.error(f"Không đọc được {FILE_TRANG_THAI.name}: {e}")


def luu_trang_thai():
    try:
        with open(FILE_TRANG_THAI, "w", encoding="utf-8") as f:
            json.dump({"|".join(k): v for k, v in lan_gui_cuoi.items()}, f, ensure_ascii=False)
    except Exception as e:
        logger.error(f"Không ghi được {FILE_TRANG_THAI.name}: {e}")


def khoang_nghi(loai, muc):
    return KHOANG_NGHI_RIENG.get((loai, muc), KHOANG_NGHI)


def con_nghi(host, loai, muc, bay_gio):
    """Còn trong thời gian nghỉ không. Mức cảnh báo cũng bị chặn nếu mức nghiêm trọng vừa được báo."""
    lan_nghiem = lan_gui_cuoi.get((host, loai, MUC_NGHIEM_TRONG), 0)
    lan_canh = lan_gui_cuoi.get((host, loai, MUC_CANH_BAO), 0)
    if muc == MUC_NGHIEM_TRONG:
        return bay_gio - lan_nghiem < khoang_nghi(loai, MUC_NGHIEM_TRONG)
    return (
        bay_gio - lan_canh < khoang_nghi(loai, MUC_CANH_BAO)
        or bay_gio - lan_nghiem < khoang_nghi(loai, MUC_NGHIEM_TRONG)
    )


def tuoi_hieu_chinh(host, tuoi_tho, bay_gio):
    """Tuổi của ứng viên sau khi trừ độ lệch đồng hồ của máy gửi.

    Dấu thời gian của bản ghi do máy gửi đặt, nên đồng hồ máy gửi chậm hay nhanh bao nhiêu thì tuổi thô
    sai bấy nhiêu. Các ứng viên đến liên tục, nên tuổi thô nhỏ nhất trong CUA_SO_LECH giây gần nhất chính là
    độ lệch đó cộng độ trễ truyền rất nhỏ. Trừ nó đi thì chỉ còn thời gian ứng viên thật sự chờ trong Kafka."""
    mau = mau_tuoi.setdefault(host, deque())
    mau.append((bay_gio, tuoi_tho))
    while mau and bay_gio - mau[0][0] > CUA_SO_LECH:
        mau.popleft()
    return tuoi_tho - min(t for _, t in mau)


def bat_dau_tu_cuoi(consumer, phan_vung):
    """Khi mới nhận phân vùng, đọc từ cuối. Ứng viên tồn từ lúc chương trình chưa chạy không còn khớp số liệu hiện tại."""
    for p in phan_vung:
        p.offset = OFFSET_END
    consumer.assign(phan_vung)


def main():
    start_http_server(CONG_METRICS_CANHBAO)
    doc_trang_thai()
    consumer = Consumer(CANHBAO_KAFKA_CONF)
    consumer.subscribe([TOPIC_CANH_BAO], on_assign=bat_dau_tu_cuoi)
    logger.info(
        f"Chương trình gửi cảnh báo đang chạy, mức cảnh báo xác nhận vượt ngưỡng liên tục {THOI_GIAN_XAC_NHAN} giây, "
        f"mức nghiêm trọng xác nhận {THOI_GIAN_NGHIEM_TRONG} giây, "
        "nhấn Ctrl+C để dừng"
    )

    try:
        while True:
            msg = consumer.poll(1.0)
            if msg is None:
                continue
            loi = msg.error()
            if loi:
                logger.error(f"Lỗi Kafka: {loi}")
                continue

            du_lieu = msg.value()
            if du_lieu is None:
                continue

            try:
                canh_bao = json.loads(du_lieu.decode("utf-8"))
                host = ten_hien_thi(canh_bao["HOST"])
                loai = canh_bao["LOAI"]
                gia_tri = canh_bao.get("GIA_TRI", "N/A")
                thoi_gian = canh_bao.get("THOI_GIAN", "N/A")
            except (ValueError, KeyError) as e:
                logger.error(f"Bản ghi không hợp lệ: {e}")
                continue

            bay_gio = time.time()
            tuoi_tho = bay_gio - msg.timestamp()[1] / 1000 if msg.timestamp()[1] > 0 else 0
            tuoi = tuoi_hieu_chinh(host, tuoi_tho, bay_gio)
            if tuoi > TUOI_TOI_DA:
                if bay_gio - da_bao_cu.get(host, 0) > 60:
                    da_bao_cu[host] = bay_gio
                    logger.warning(f"Bỏ qua ứng viên {loai} của {host}, đã chờ trong Kafka {tuoi:.0f} giây")
                continue
            # Đã gửi mức cao nhất gần đây thì bỏ qua ngay, không cần hỏi Prometheus
            if bay_gio - lan_gui_cuoi.get((host, loai, MUC_NGHIEM_TRONG), 0) < khoang_nghi(loai, MUC_NGHIEM_TRONG):
                continue
            # Mẫu vượt ngưỡng nghiêm trọng thì báo ngay, không bị giãn cách kiểm tra làm chậm
            if not bao_ngay(host, loai, gia_tri) and bay_gio - lan_kiem_cuoi.get((host, loai), 0) < GIAN_CACH_KIEM:
                continue
            lan_kiem_cuoi[(host, loai)] = bay_gio

            gia_tri_mau = round(gia_tri, 1) if isinstance(gia_tri, float) else gia_tri
            dia = None
            loai_gui = loai
            try:
                if loai == "MAT_DU_LIEU":
                    muc = MUC_NGHIEM_TRONG  # Do watchdog đã đếm đủ thời gian
                else:
                    ket_qua = kiem_tra(host, loai, gia_tri_mau)
                    if not ket_qua:
                        dia_hien, phan_tram_hien = (None, None)
                        if loai in LOAI_RESET_KHI_BINH_THUONG:
                            dia_hien, phan_tram_hien = o_dia_nang_nhat(host)
                        if (
                            loai in LOAI_RESET_KHI_BINH_THUONG
                            and phan_tram_hien is not None
                            and phan_tram_hien < nguong(loai, host)[0] - BIEN_DO_RESET
                        ):
                            # Đã xuống hẳn dưới ngưỡng cảnh báo, lần vượt sau được báo ngay
                            da_xoa = False
                            for muc_xoa in (MUC_CANH_BAO, MUC_NGHIEM_TRONG):
                                da_xoa |= lan_gui_cuoi.pop((host, loai, muc_xoa), None) is not None
                            if da_xoa:
                                luu_trang_thai()
                        if bay_gio - da_bao_loai_bo.get((host, loai), 0) > 60:
                            da_bao_loai_bo[(host, loai)] = bay_gio
                            logger.info(
                                f"Chưa đủ {THOI_GIAN_XAC_NHAN} giây vượt ngưỡng cảnh báo, chưa báo {loai} của {host}"
                            )
                        continue
                    muc, gia_tri_cua_so = ket_qua
                    if loai == "DIA_DAY":
                        dia, phan_tram = o_dia_nang_nhat(host)
                        if dia and phan_tram is not None:
                            loai_gui = loai_theo_o_dia(dia)
                            gia_tri_mau = round(phan_tram, 1)
                if con_nghi(host, loai, muc, bay_gio):
                    continue
                # Dùng giờ của máy chủ giám sát, vì giờ trên mẫu là giờ máy gửi và có thể lệch so với Prometheus
                thoi_gian = datetime.fromtimestamp(time.time()).strftime("%Y-%m-%d %H:%M:%S")
                # Mất dữ liệu và khởi động lại do watchdog đếm, không qua bước xác nhận bằng Prometheus
                cho_log = 0 if loai in ("MAT_DU_LIEU", "KHOI_DONG_LAI") else thoi_gian_xac_nhan(muc)
                logger.info(
                    f"Xác nhận {loai} của {host}, mức {muc}, vượt ngưỡng liên tục {cho_log} giây"
                )
                if xu_ly_canh_bao(host, loai_gui, gia_tri_mau, thoi_gian, muc=muc, dia=dia):
                    lan_gui_cuoi[(host, loai, muc)] = time.time()
                    luu_trang_thai()
            except Exception as e:
                logger.error(f"Lỗi khi xử lý cảnh báo {loai}: {type(e).__name__}: {e}")
    except KeyboardInterrupt:
        logger.info("Đã dừng")
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
