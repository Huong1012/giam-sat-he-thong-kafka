"""Ngưỡng cảnh báo chung và ngưỡng riêng của từng máy.

Ngưỡng chung nằm ở mục [NGUONG] của config.ini. Máy nào cần ngưỡng khác thì khai báo thêm mục
[NGUONG.<tên máy>] với các khóa cùng tên, ví dụ ram_canh_bao và ram_nghiem_trong. Khóa nào không khai báo
thì máy đó dùng ngưỡng chung. Tên máy là tên hiển thị hoặc tên máy của hệ điều hành, không phân biệt hoa thường.
Phần này không đọc tệp và không cần thư viện ngoài, để kiểm thử riêng được."""

# Loại cảnh báo -> tiền tố khóa trong config.ini
KHOA = {
    "CPU_CAO": "cpu",
    "RAM_CAO": "ram",
    "DIA_DAY": "dia",
    "SWAP_CAO": "swap",
    "PIN_YEU": "pin",
    "GOI_ROT": "rot",
    "DIA_IO_CAO": "dia_io",
    "MANG_CAO": "mang",
    "LOI_MANG": "loi",
}
# Ngưỡng lọc thô trong ksql_luat.sql. Ngưỡng cảnh báo của mọi máy không được lỏng hơn mức này,
# vì ksqlDB đã bỏ các mẫu chưa qua nó. Với pin thì ngưỡng không được cao hơn mức lọc.
LOC_THO = {
    "CPU_CAO": 50,
    "RAM_CAO": 50,
    "DIA_DAY": 50,
    "SWAP_CAO": 30,
    "PIN_YEU": 50,
    "GOI_ROT": 0,
    "DIA_IO_CAO": 20,
    "MANG_CAO": 5,
    "LOI_MANG": 0,
}
TIEN_TO_MUC = "NGUONG."
MUC = ("canh_bao", "nghiem_trong")


def loai_goc(loai):
    """DIA_DAY_C, DIA_DAY_D dùng chung ngưỡng với DIA_DAY."""
    return "DIA_DAY" if loai.startswith("DIA_DAY") else loai


def chuan_hoa_may(ten, ten_hien_thi):
    """Đưa tên máy về tên hiển thị viết thường. ten_hien_thi là bảng tên máy hệ điều hành viết thường -> tên hiển thị."""
    ten = ten.strip()
    return ten_hien_thi.get(ten.lower(), ten).lower()


def _kiem_tra_cap(loai, canh_bao, nghiem_trong, noi):
    pin = loai == "PIN_YEU"
    if (canh_bao <= nghiem_trong) if pin else (canh_bao >= nghiem_trong):
        huong = "cao hơn" if pin else "thấp hơn"
        raise ValueError(f"{noi}: ngưỡng cảnh báo của {loai} phải {huong} ngưỡng nghiêm trọng, đang là {canh_bao:g} và {nghiem_trong:g}")
    loc = LOC_THO[loai]
    if (canh_bao > loc) if pin else (canh_bao < loc):
        huong = "cao hơn" if pin else "thấp hơn"
        raise ValueError(f"{noi}: ngưỡng cảnh báo {canh_bao:g} của {loai} {huong} mức lọc thô {loc:g} trong ksql_luat.sql, "
                         "ksqlDB sẽ bỏ các mẫu nằm giữa hai mức. Hãy sửa lại ngưỡng hoặc hạ mức lọc trong ksql_luat.sql")


def doc_nguong(config, ten_hien_thi):
    """Trả về (ngưỡng chung, ngưỡng riêng). Ngưỡng chung: loại -> (cảnh báo, nghiêm trọng).
    Ngưỡng riêng: tên máy viết thường -> loại -> (cảnh báo, nghiêm trọng), chỉ gồm loại có khai báo.
    Khai báo sai thì ném ValueError ngay khi khởi động, để không chạy với ngưỡng sai."""
    chung = {}
    for loai, khoa in KHOA.items():
        cap = tuple(config.getfloat("NGUONG", f"{khoa}_{m}") for m in MUC)
        _kiem_tra_cap(loai, *cap, "Mục [NGUONG]")
        chung[loai] = cap
    hop_le = {f"{khoa}_{m}" for khoa in KHOA.values() for m in MUC}
    rieng = {}
    for muc in config.sections():
        if not muc.startswith(TIEN_TO_MUC):
            continue
        may = chuan_hoa_may(muc[len(TIEN_TO_MUC):], ten_hien_thi)
        if may in rieng:
            raise ValueError(f"Máy {muc[len(TIEN_TO_MUC):]} được khai báo ngưỡng riêng hai lần")
        la = [k for k in config.options(muc) if k not in hop_le]
        if la:
            raise ValueError(f"Mục [{muc}] có khóa không hợp lệ: {', '.join(la)}")
        bang = {}
        for loai, khoa in KHOA.items():
            if not any(config.has_option(muc, f"{khoa}_{m}") for m in MUC):
                continue
            cap = tuple(config.getfloat(muc, f"{khoa}_{m}", fallback=chung[loai][i]) for i, m in enumerate(MUC))
            _kiem_tra_cap(loai, *cap, f"Mục [{muc}]")
            bang[loai] = cap
        rieng[may] = bang
    return chung, rieng


def lay_nguong(loai, host, chung, rieng, ten_hien_thi):
    """Ngưỡng (cảnh báo, nghiêm trọng) của một loại trên một máy. Máy không khai báo thì lấy ngưỡng chung."""
    loai = loai_goc(loai)
    if host:
        bang = rieng.get(chuan_hoa_may(host, ten_hien_thi))
        if bang and loai in bang:
            return bang[loai]
    return chung[loai]
