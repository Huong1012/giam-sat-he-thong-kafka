import json
import time
from datetime import datetime

from confluent_kafka import Consumer  # type: ignore
from prometheus_client import Gauge, start_http_server  # type: ignore

from common.config import CONG_METRICS, CONSUMER_KAFKA_CONF, TOPIC_SO_LIEU, nguong, ten_hien_thi
from common.logger import configure_logger
from common.nguong import KHOA

GIAY_IN_TOM_TAT = 10  # màn hình in tóm tắt số liệu mới nhất mỗi 10 giây
GIAY_XOA_MAY_IM = 300  # máy im lặng quá 300 giây thì gỡ khỏi số liệu hiển thị
GIAY_KIEM_TRA_IM = 10  # chu kỳ kiểm tra máy im lặng

logger = configure_logger("consumer")

_nhan_theo_may: dict = {}  # tên máy -> tập (chỉ số, giá trị nhãn) đã tạo, để gỡ khi máy ngừng gửi


class GaugeTheoMay(Gauge):
    """Gauge ghi nhớ nhãn đã tạo của từng máy."""

    def labels(self, *nhan, **kwargs):
        con = super().labels(*nhan, **kwargs)
        if nhan:
            _nhan_theo_may.setdefault(nhan[0], set()).add((self, nhan))
        return con


def xoa_may(host):
    """Gỡ mọi chỉ số của một máy khỏi trang metrics để Grafana không còn hiển thị máy đó."""
    for chi_so, nhan in _nhan_theo_may.pop(host, set()):
        try:
            chi_so.remove(*nhan)
        except KeyError:
            pass
    for khoa in [k for k in _nhan_top if k[1] == host]:
        _nhan_top.pop(khoa)


def may_im_lang(lan_cuoi_nhan, bay_gio, nguong=GIAY_XOA_MAY_IM):
    """Danh sách máy đã im lặng quá ngưỡng."""
    return [host for host, luc in lan_cuoi_nhan.items() if bay_gio - luc > nguong]


cpu = GaugeTheoMay("system_cpu_percent", "Phần trăm CPU tổng", ["host"])
cpu_core = GaugeTheoMay("system_cpu_core_percent", "Phần trăm CPU từng luồng", ["host", "core"])
ram = GaugeTheoMay("system_memory_percent", "Phần trăm RAM đang dùng", ["host"])
disk = GaugeTheoMay("system_disk_percent", "Phần trăm dung lượng ổ đĩa đã dùng", ["host", "disk"])
net_gui = GaugeTheoMay("system_network_sent_kbps", "Tốc độ mạng gửi đi, KB/s", ["host"])
net_nhan = GaugeTheoMay("system_network_recv_kbps", "Tốc độ mạng nhận về, KB/s", ["host"])
cpu_tan_so = GaugeTheoMay("system_cpu_frequency_mhz", "Tần số CPU hiện tại, MHz", ["host"])
tien_trinh = GaugeTheoMay("system_process_count", "Số tiến trình đang chạy", ["host"])
ram_dung = GaugeTheoMay("system_memory_used_gb", "Dung lượng RAM đã dùng, GB", ["host"])
ram_trong = GaugeTheoMay("system_memory_available_gb", "Dung lượng RAM còn trống, GB", ["host"])
swap = GaugeTheoMay("system_swap_percent", "Phần trăm vùng nhớ tráo đổi đã dùng", ["host"])
disk_doc = GaugeTheoMay("system_disk_read_kbps", "Tốc độ đọc đĩa, KB/s", ["host"])
disk_ghi = GaugeTheoMay("system_disk_write_kbps", "Tốc độ ghi đĩa, KB/s", ["host"])
net_loi = GaugeTheoMay("system_network_errors_per_second", "Số lỗi card mạng mỗi giây", ["host", "huong"])
net_rot = GaugeTheoMay("system_network_drops_per_second", "Số gói rớt mỗi giây", ["host", "huong"])
chay = GaugeTheoMay("system_uptime_seconds", "Số giây từ lúc khởi động máy", ["host"])
pin_pt = GaugeTheoMay("system_battery_percent", "Phần trăm pin", ["host"])
pin_sac = GaugeTheoMay("system_battery_plugged", "Đang cắm sạc, 1 là có", ["host"])
top_cpu = GaugeTheoMay(
    "system_top_process_cpu_percent", "Tiến trình tốn CPU nhất", ["host", "hang", "ten"]
)
top_ram = GaugeTheoMay(
    "system_top_process_memory_mb", "Tiến trình tốn RAM nhất, MB", ["host", "hang", "ten"]
)
disk_dung_gb = GaugeTheoMay("system_disk_used_gb", "Dung lượng ổ đĩa đã dùng, GB", ["host", "disk"])
disk_trong_gb = GaugeTheoMay("system_disk_free_gb", "Dung lượng ổ đĩa còn trống, GB", ["host", "disk"])
disk_tong_gb = GaugeTheoMay("system_disk_total_gb", "Tổng dung lượng ổ đĩa, GB", ["host", "disk"])
_nhan_top: dict = {}
nguong_may = GaugeTheoMay(
    "system_alert_threshold",
    "Ngưỡng cảnh báo đang áp dụng cho từng máy, theo loại và mức",
    ["host", "loai", "muc"],
)
cap_nhat = GaugeTheoMay(
    "system_last_update_timestamp_seconds",
    "Thời điểm nhận bản ghi gần nhất, tính bằng giây",
    ["host"],
)
tre = GaugeTheoMay(
    "system_pipeline_delay_seconds",
    "Độ trễ từ lúc đo đến lúc consumer nhận, tính bằng giây",
    ["host"],
)


def cap_nhat_top(gauge, host, ten_nhom, danh_sach, truong):
    """Đặt lại các dòng top, xóa nhãn của tiến trình đã rời khỏi bảng xếp hạng."""
    khoa = (ten_nhom, host)
    for nhan in _nhan_top.get(khoa, set()):
        try:
            gauge.remove(*nhan)
        except KeyError:
            pass
    moi = set()
    for i, tt in enumerate(danh_sach, start=1):
        nhan = (host, str(i), tt["ten"])
        gauge.labels(*nhan).set(tt[truong])
        moi.add(nhan)
    _nhan_top[khoa] = moi


def cap_nhat_mo_rong(host, b):
    """Các nhóm số liệu mở rộng, dùng .get để bản ghi cũ vẫn đọc được."""
    if "cpu_tan_so" in b:
        cpu_tan_so.labels(host).set(b["cpu_tan_so"])
        tien_trinh.labels(host).set(b["so_tien_trinh"])
        ram_dung.labels(host).set(b["ram_da_dung_gb"])
        ram_trong.labels(host).set(b["ram_con_trong_gb"])
        swap.labels(host).set(b["swap"])
        chay.labels(host).set(b["thoi_gian_chay"])
    io = b.get("disk_io")
    if io:
        disk_doc.labels(host).set(io["doc_kbps"])
        disk_ghi.labels(host).set(io["ghi_kbps"])
    loi = b.get("net_loi")
    if loi:
        net_loi.labels(host, "vao").set(loi["loi_vao"])
        net_loi.labels(host, "ra").set(loi["loi_ra"])
        net_rot.labels(host, "vao").set(loi["rot_vao"])
        net_rot.labels(host, "ra").set(loi["rot_ra"])
    for ten_o, gb in (b.get("disk_gb") or {}).items():
        disk_dung_gb.labels(host, ten_o).set(gb["da_dung"])
        disk_trong_gb.labels(host, ten_o).set(gb["con_trong"])
        disk_tong_gb.labels(host, ten_o).set(gb["tong"])
    pin = b.get("pin")
    if pin:
        pin_pt.labels(host).set(pin["phan_tram"])
        pin_sac.labels(host).set(pin["cam_sac"])
    if b.get("top_cpu"):
        cap_nhat_top(top_cpu, host, "cpu", b["top_cpu"], "cpu")
    if b.get("top_ram"):
        cap_nhat_top(top_ram, host, "ram", b["top_ram"], "ram_mb")


def cap_nhat_nguong(host):
    """Mở ngưỡng của máy ra Prometheus để bảng điều khiển vẽ đúng vạch ngưỡng của từng máy."""
    for loai in KHOA:
        canh_bao, nghiem_trong = nguong(loai, host)
        nguong_may.labels(host, loai, "canh_bao").set(canh_bao)
        nguong_may.labels(host, loai, "nghiem_trong").set(nghiem_trong)


def cap_nhat_chi_so(ban_ghi):
    host = ten_hien_thi(ban_ghi["host"])
    cap_nhat_nguong(host)
    cpu.labels(host).set(ban_ghi["cpu"])
    for i, gia_tri in enumerate(ban_ghi["cpu_tung_luong"]):
        cpu_core.labels(host, f"{i + 1:02d}").set(gia_tri)
    ram.labels(host).set(ban_ghi["ram"])
    for ten_o, phan_tram in ban_ghi["disk"].items():
        disk.labels(host, ten_o).set(phan_tram)
    net_gui.labels(host).set(ban_ghi["net_gui"])
    net_nhan.labels(host).set(ban_ghi["net_nhan"])

    cap_nhat_mo_rong(host, ban_ghi)

    luc_do = datetime.strptime(ban_ghi["thoi_gian"], "%Y-%m-%d %H:%M:%S")
    tre.labels(host).set((datetime.now() - luc_do).total_seconds())
    cap_nhat.labels(host).set(time.time())


def main():
    consumer = Consumer(CONSUMER_KAFKA_CONF)
    consumer.subscribe([TOPIC_SO_LIEU])
    start_http_server(CONG_METRICS)
    logger.info(f"Consumer chạy, số liệu tại http://localhost:{CONG_METRICS}/metrics")
    logger.info("Nhấn Ctrl+C để dừng")

    moi_nhat: dict = {}
    lan_cuoi_nhan: dict = {}
    lan_in_cuoi = 0.0
    lan_kiem_tra_cuoi = 0.0
    try:
        while True:
            msg = consumer.poll(1.0)
            bay_gio = time.time()
            if bay_gio - lan_kiem_tra_cuoi >= GIAY_KIEM_TRA_IM:
                lan_kiem_tra_cuoi = bay_gio
                for host in may_im_lang(lan_cuoi_nhan, bay_gio):
                    xoa_may(host)
                    lan_cuoi_nhan.pop(host, None)
                    moi_nhat.pop(host, None)
                    logger.info(f"Máy {host} im lặng quá {GIAY_XOA_MAY_IM} giây, đã gỡ khỏi số liệu hiển thị")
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
                ban_ghi = json.loads(du_lieu.decode("utf-8"))
                cap_nhat_chi_so(ban_ghi)
                # Từng bản ghi chỉ ghi vào tệp nhật ký, màn hình chỉ in tóm tắt định kỳ để terminal không bị dồn chữ
                logger.info(
                    f"Đã nhận: {ban_ghi['host']} "
                    f"cpu={ban_ghi['cpu']}% ram={ban_ghi['ram']}%",
                    extra={"chi_file": True},
                )
                ten_may = ten_hien_thi(ban_ghi["host"])
                moi_nhat[ten_may] = (ban_ghi["cpu"], ban_ghi["ram"])
                lan_cuoi_nhan[ten_may] = time.time()
                if time.time() - lan_in_cuoi >= GIAY_IN_TOM_TAT:
                    logger.info("Mới nhất: " + " | ".join(
                        f"{host} cpu={cpu}% ram={ram}%" for host, (cpu, ram) in moi_nhat.items()
                    ))
                    lan_in_cuoi = time.time()
            except Exception as e:
                logger.error(f"Bản ghi không hợp lệ hoặc lỗi xử lý: {e}")
    except KeyboardInterrupt:
        logger.info("Đã dừng")
    finally:
        consumer.close()


if __name__ == "__main__":
    main()