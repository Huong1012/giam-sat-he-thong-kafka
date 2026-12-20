# Tổng hợp các lệnh hay dùng

Mỗi lệnh Python chạy trong một cửa sổ terminal riêng. Thư mục làm việc là `D:\DATN`.

---

## 1. Môi trường ảo Python

Kích hoạt trên PowerShell, đầu dòng hiện `(myenv)`:

```powershell
.\myenv\Scripts\Activate.ps1
```

Nếu PowerShell báo lỗi không cho chạy script, chạy một lần:

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

Thoát môi trường ảo:

```powershell
deactivate
```

---

## 2. Hạ tầng Docker

Khởi động Kafka, Prometheus, Grafana, ksqlDB:

```powershell
docker compose up -d
docker compose ps
```

Xem nhật ký khi gỡ lỗi, Ctrl+C để thoát:

```powershell
docker compose logs -f kafka
docker compose logs -f ksqldb-server
docker compose logs -f prometheus
```

Dừng dịch vụ, giữ dữ liệu:

```powershell
docker compose down
```

Dừng và xóa toàn bộ dữ liệu:

```powershell
docker compose down -v
```

---

## 3. Luật cảnh báo trong ksqlDB

Nạp toàn bộ luồng và luật từ `ksql_luat.sql`. Phải chạy lại sau mỗi lần `docker compose down` rồi `up`:

```powershell
docker compose cp ksql_luat.sql ksqldb-cli:/tmp/ksql_luat.sql
docker compose exec ksqldb-cli ksql http://ksqldb-server:8088 --file /tmp/ksql_luat.sql
```

Cuối kết quả phải có 7 truy vấn `RUNNING`.

Vào ksqlDB CLI để kiểm tra:

```powershell
docker compose exec ksqldb-cli ksql http://ksqldb-server:8088
```

```sql
SHOW QUERIES;
SHOW STREAMS;
exit
```

---

## 4. Chạy các chương trình Python trên máy chủ giám sát

```powershell
python consumer.py
python producer.py
python canhbao.py
python watchdog.py
```

- `consumer.py` mở chỉ số cổng 8000 cho Prometheus.
- `producer.py` gửi số liệu của máy này.
- `canhbao.py` xác nhận và gửi cảnh báo.
- `watchdog.py` báo khi một máy ngừng gửi.

Nếu chưa kích hoạt môi trường ảo, thay `python` bằng `.\myenv\Scripts\python.exe`.

Trên Windows có thể mở cả bốn chương trình cùng lúc bằng `chay_tat_ca.bat`. `canhbao.py` mở thêm chỉ số cổng 8001 cho Prometheus.

---

## 5. Máy ảo vm-web

Vào máy ảo từ máy thật, cổng 2222 được chuyển tiếp tới cổng SSH của máy ảo:

```powershell
ssh -p 2222 giamsat@127.0.0.1
```

Chạy producer trên máy ảo:

```bash
cd ~/giamsat
source venv/bin/activate
python producer.py
```

Đặt múi giờ cho máy ảo, chạy một lần:

```bash
sudo timedatectl set-timezone Asia/Ho_Chi_Minh
```

Chép tệp từ máy thật sang máy ảo, ví dụ khi sửa `sysinfo.py`:

```powershell
scp -P 2222 sysinfo.py giamsat@127.0.0.1:~/giamsat/
```

---

## 6. Tạo sự cố để thử

Trên máy thật:

```powershell
python stresscpu.py
python stressram.py
```

Trên máy ảo, tạo tải CPU trong 12 giây (tăng đột biến ngắn, không được báo) và 70 giây (kéo dài, phải được báo):

```bash
timeout 12 python3 -c "while True: pass"
timeout 70 python3 -c "while True: pass"
```

Chạy thử một loại cảnh báo không cần gây sự cố thật, ảnh có nhãn CHẠY THỬ. Tham số thứ hai là mức, có thể bỏ:

```powershell
python canhbao_thu.py CPU_CAO
python canhbao_thu.py RAM_CAO nghiem_trong
python canhbao_thu.py DIA_DAY canh_bao
```

Giả lập máy rớt gói tin, tham số là số giây, số gói rớt mỗi giây và tên máy. Tên máy không có trong hệ thống thì sau khi dừng, `watchdog.py` sẽ báo mất dữ liệu của máy đó:

```powershell
python gia_lap_goi_rot.py 100 12 vm-gia-lap
```

Thử lại một cảnh báo đang trong thời gian nghỉ: tắt `canhbao.py`, xóa tệp trạng thái rồi chạy lại:

```powershell
Remove-Item trang_thai_canh_bao.json
python canhbao.py
```

---

## 7. Địa chỉ web

| Giao diện | Địa chỉ | Ghi chú |
| --- | --- | --- |
| Grafana | `http://localhost:3000` | Tài khoản `admin`, mật khẩu `admin` |
| Prometheus | `http://localhost:9090` | Xem nguồn thu tại `/targets` |
| Chỉ số thô | `http://localhost:8000/metrics` | Do `consumer.py` mở |
| ksqlDB | `http://localhost:8088/info` | Kiểm tra trạng thái |

---

## 8. Kiểm tra Kafka nhanh

Danh sách chủ đề:

```powershell
docker exec -it kafka kafka-topics --bootstrap-server localhost:9092 --list
```

Xem 5 bản ghi số liệu:

```powershell
docker exec -it kafka kafka-console-consumer --bootstrap-server localhost:9092 --topic system-metrics --from-beginning --max-messages 5
```

Xem các ứng viên cảnh báo từ ksqlDB:

```powershell
docker exec -it kafka kafka-console-consumer --bootstrap-server localhost:9092 --topic canh-bao --from-beginning
```

---

## 9. Đẩy mã lên GitHub

```powershell
git status
git add .
git commit -m "Nội dung thay đổi"
git push
```
