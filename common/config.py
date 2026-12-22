import configparser
import socket
from pathlib import Path

from dotenv import load_dotenv  # type: ignore

# Đọc config.ini nằm cùng thư mục dự án, không phụ thuộc thư mục đang chạy
THU_MUC_DU_AN = Path(__file__).resolve().parent.parent

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

config = configparser.ConfigParser(interpolation=None)
config.read(THU_MUC_DU_AN / "config.ini", encoding="utf-8")

TEN_MAY = socket.gethostname()

# Tên hiển thị của từng máy, khóa là tên máy của hệ điều hành viết thường
TEN_HIEN_THI = dict(config.items("TEN_HIEN_THI")) if config.has_section("TEN_HIEN_THI") else {}


def ten_hien_thi(ten_may):
    """Đổi tên máy của hệ điều hành sang tên hiển thị, máy nào không khai báo thì giữ nguyên."""
    return TEN_HIEN_THI.get(ten_may.lower(), ten_may)

BOOTSTRAP_SERVERS = config.get("KAFKA", "bootstrap_servers")
TOPIC_SO_LIEU = config.get("KAFKA", "topic_so_lieu")
TOPIC_CANH_BAO = config.get("KAFKA", "topic_canh_bao")

CHU_KY = config.getfloat("PRODUCER", "chu_ky")

PRODUCER_KAFKA_CONF = {
    "bootstrap.servers": BOOTSTRAP_SERVERS,
    "client.id": TEN_MAY,
    # Giữ kết nối sống và phát hiện kết nối chết sớm, tránh gián đoạn gửi số liệu từ máy ảo qua NAT
    "socket.keepalive.enable": True,
    "request.timeout.ms": 10000,
    "reconnect.backoff.max.ms": 2000,
}
CONSUMER_KAFKA_CONF = {
    "bootstrap.servers": BOOTSTRAP_SERVERS,
    "group.id": config.get("CONSUMER", "group_id"),
    "auto.offset.reset": config.get("CONSUMER", "auto_offset_reset"),
}
CONG_METRICS = config.getint("CONSUMER", "cong_metrics")

CANHBAO_KAFKA_CONF = {
    "bootstrap.servers": BOOTSTRAP_SERVERS,
    "group.id": config.get("CANHBAO", "group_id"),
    "auto.offset.reset": "latest",
}
KHOANG_NGHI = config.getint("CANHBAO", "khoang_nghi")
CONG_METRICS_CANHBAO = config.getint("CANHBAO", "cong_metrics", fallback=8001)
# Khoảng nghỉ riêng theo (loại, mức), loại nào không khai báo thì dùng KHOANG_NGHI
KHOANG_NGHI_RIENG = {}
if config.has_section("KHOANG_NGHI"):
    for _khoa, _loai in (("dia", "DIA_DAY"), ("cpu", "CPU_CAO"), ("ram", "RAM_CAO"), ("swap", "SWAP_CAO"), ("pin", "PIN_YEU"), ("rot", "GOI_ROT"), ("dia_io", "DIA_IO_CAO"), ("mang", "MANG_CAO"), ("loi", "LOI_MANG"), ("khoi_dong", "KHOI_DONG_LAI")):
        for _muc in ("canh_bao", "nghiem_trong"):
            if config.has_option("KHOANG_NGHI", f"{_khoa}_{_muc}"):
                KHOANG_NGHI_RIENG[(_loai, _muc)] = config.getint("KHOANG_NGHI", f"{_khoa}_{_muc}")

logging_config = {
    "filename": THU_MUC_DU_AN / config.get("LOGGING", "file_name"),
    "level": config.get("LOGGING", "log_level"),
    "format": config.get("LOGGING", "format"),
}

PROMETHEUS_URL = config.get("PROMETHEUS", "dia_chi").rstrip("/")
CUA_SO_GIAY = config.getint("PROMETHEUS", "cua_so_giay")
BUOC_GIAY = config.getint("PROMETHEUS", "buoc_giay")
SAU_CANH_BAO = config.getint("PROMETHEUS", "sau_canh_bao_giay")
DOI_TOI = config.getint("PROMETHEUS", "doi_toi_giay")

CAC_MO_HINH_AI = [m.strip() for m in config.get("AI", "cac_mo_hinh").split(",") if m.strip()]
THOI_GIAN_CHO_AI = config.getint("AI", "thoi_gian_cho")

THU_MUC_ANH = THU_MUC_DU_AN / config.get("ANH", "thu_muc")
THOI_GIAN_XAC_NHAN = config.getint("NGUONG", "thoi_gian_giay")
THOI_GIAN_NGHIEM_TRONG = config.getint("NGUONG", "thoi_gian_nghiem_trong_giay", fallback=0)


def thoi_gian_xac_nhan(muc):
    """Số giây phải vượt ngưỡng liên tục trước khi báo, theo mức: nghiem_trong hoặc canh_bao."""
    return THOI_GIAN_NGHIEM_TRONG if muc == "nghiem_trong" else THOI_GIAN_XAC_NHAN


def _nguong(khoa):
    return (config.getfloat("NGUONG", khoa + "_canh_bao"), config.getfloat("NGUONG", khoa + "_nghiem_trong"))


# Mỗi loại cảnh báo có hai mức: (cảnh báo, nghiêm trọng)
NGUONG_CANH_BAO = {
    "CPU_CAO": _nguong("cpu"),
    "RAM_CAO": _nguong("ram"),
    "DIA_DAY": _nguong("dia"),
    "SWAP_CAO": _nguong("swap"),
    "PIN_YEU": _nguong("pin"),
    "GOI_ROT": _nguong("rot"),
    "DIA_IO_CAO": _nguong("dia_io"),
    "MANG_CAO": _nguong("mang"),
    "LOI_MANG": _nguong("loi"),
}
# Đường ngưỡng vẽ trong ảnh lấy theo mức cảnh báo
NGUONG_VE = NGUONG_CANH_BAO["CPU_CAO"][0]
NGUONG_SWAP = NGUONG_CANH_BAO["SWAP_CAO"][0]
NGUONG_PIN = NGUONG_CANH_BAO["PIN_YEU"][0]
NGUONG_ROT = NGUONG_CANH_BAO["GOI_ROT"][0]
NGUONG_DIA_IO = NGUONG_CANH_BAO["DIA_IO_CAO"][0]
NGUONG_MANG = NGUONG_CANH_BAO["MANG_CAO"][0]
NGUONG_LOI = NGUONG_CANH_BAO["LOI_MANG"][0]

WATCHDOG_CHU_KY = config.getint("WATCHDOG", "chu_ky_giay")
MAT_DU_LIEU_GIAY = config.getint("WATCHDOG", "mat_du_lieu_giay")
