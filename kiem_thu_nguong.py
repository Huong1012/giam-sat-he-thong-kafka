"""Kiểm thử ngưỡng riêng từng máy, chạy được không cần Kafka, Prometheus hay thư viện ngoài.
Cách dùng: python kiem_thu_nguong.py"""
import configparser

from common.nguong import chuan_hoa_may, doc_nguong, lay_nguong

TEN = {"vm-web": "Máy 1", "vm-db": "Máy 2"}

CHUNG = """
[NGUONG]
cpu_canh_bao = 80
cpu_nghiem_trong = 90
ram_canh_bao = 80
ram_nghiem_trong = 90
dia_canh_bao = 80
dia_nghiem_trong = 90
swap_canh_bao = 70
swap_nghiem_trong = 80
pin_canh_bao = 30
pin_nghiem_trong = 20
rot_canh_bao = 2
rot_nghiem_trong = 5
dia_io_canh_bao = 50
dia_io_nghiem_trong = 100
mang_canh_bao = 20
mang_nghiem_trong = 50
loi_canh_bao = 1
loi_nghiem_trong = 5
"""


def doc(them=""):
    c = configparser.ConfigParser(interpolation=None)
    c.read_string(CHUNG + them)
    return doc_nguong(c, TEN)


def phai_loi(them, mau):
    try:
        doc(them)
    except ValueError as e:
        assert mau in str(e), f"Thông báo lỗi không nêu '{mau}': {e}"
        return
    raise AssertionError(f"Đáng lẽ phải báo lỗi: {them!r}")


def main():
    chung, rieng = doc()
    assert rieng == {} and chung["RAM_CAO"] == (80, 90)
    assert lay_nguong("RAM_CAO", "Máy 1", chung, rieng, TEN) == (80, 90), "Không có mục riêng thì dùng ngưỡng chung"

    # Một máy đổi một loại, các loại khác và các máy khác không đổi
    chung, rieng = doc("[NGUONG.LAPTOPcuaHuong]\nram_canh_bao = 90\nram_nghiem_trong = 95\n")
    assert lay_nguong("RAM_CAO", "LAPTOPcuaHuong", chung, rieng, TEN) == (90, 95)
    assert lay_nguong("RAM_CAO", "laptopcuahuong", chung, rieng, TEN) == (90, 95), "Tên máy không phân biệt hoa thường"
    assert lay_nguong("CPU_CAO", "LAPTOPcuaHuong", chung, rieng, TEN) == (80, 90), "Loại khác của máy đó dùng ngưỡng chung"
    assert lay_nguong("RAM_CAO", "Máy 1", chung, rieng, TEN) == (80, 90), "Máy khác dùng ngưỡng chung"
    assert lay_nguong("RAM_CAO", None, chung, rieng, TEN) == (80, 90)

    # Chỉ khai báo một mức thì mức kia lấy theo ngưỡng chung
    chung, rieng = doc("[NGUONG.Máy 2]\ncpu_nghiem_trong = 95\n")
    assert lay_nguong("CPU_CAO", "Máy 2", chung, rieng, TEN) == (80, 95)

    # Khai báo theo tên máy của hệ điều hành vẫn khớp khi cảnh báo mang tên hiển thị, và ngược lại
    chung, rieng = doc("[NGUONG.vm-db]\nswap_canh_bao = 75\nswap_nghiem_trong = 85\n")
    assert lay_nguong("SWAP_CAO", "Máy 2", chung, rieng, TEN) == (75, 85)
    assert lay_nguong("SWAP_CAO", "vm-db", chung, rieng, TEN) == (75, 85)
    chung, rieng = doc("[NGUONG.Máy 1]\nswap_canh_bao = 60\n")
    assert lay_nguong("SWAP_CAO", "vm-web", chung, rieng, TEN) == (60, 80)

    # Ổ đĩa Windows dùng chung ngưỡng đĩa đầy
    chung, rieng = doc("[NGUONG.Máy 1]\ndia_canh_bao = 85\ndia_nghiem_trong = 95\n")
    for loai in ("DIA_DAY", "DIA_DAY_C", "DIA_DAY_D"):
        assert lay_nguong(loai, "Máy 1", chung, rieng, TEN) == (85, 95)

    # Pin ngược chiều: cảnh báo cao hơn nghiêm trọng
    chung, rieng = doc("[NGUONG.Máy 1]\npin_canh_bao = 40\npin_nghiem_trong = 15\n")
    assert lay_nguong("PIN_YEU", "Máy 1", chung, rieng, TEN) == (40, 15)

    # Khai báo sai phải báo lỗi rõ ràng
    phai_loi("[NGUONG.Máy 1]\nram_canh_bao = 95\nram_nghiem_trong = 90\n", "phải thấp hơn")
    phai_loi("[NGUONG.Máy 1]\npin_canh_bao = 10\npin_nghiem_trong = 20\n", "phải cao hơn")
    phai_loi("[NGUONG.Máy 1]\ncpu_canh_bao = 40\ncpu_nghiem_trong = 90\n", "mức lọc thô")
    phai_loi("[NGUONG.Máy 1]\npin_canh_bao = 60\npin_nghiem_trong = 20\n", "mức lọc thô")
    phai_loi("[NGUONG.Máy 1]\nram_canhbao = 90\n", "khóa không hợp lệ")
    phai_loi("[NGUONG.Máy 2]\ncpu_canh_bao = 85\n[NGUONG.vm-db]\ncpu_canh_bao = 86\n", "hai lần")
    # Ngưỡng chung sai cũng bị chặn
    try:
        c = configparser.ConfigParser(interpolation=None)
        c.read_string(CHUNG.replace("cpu_canh_bao = 80", "cpu_canh_bao = 95"))
        doc_nguong(c, TEN)
    except ValueError:
        pass
    else:
        raise AssertionError("Ngưỡng chung sai phải báo lỗi")

    assert chuan_hoa_may(" vm-db ", TEN) == "máy 2"
    print("Đạt: mọi kiểm thử ngưỡng riêng từng máy")


if __name__ == "__main__":
    main()
