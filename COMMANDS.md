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

Cuối kết quả phải có 9 truy vấn `RUNNING`.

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
- `watchdog.py` báo khi một máy ngừng gửi hoặc vừa khởi động lại.

Nếu chưa kích hoạt môi trường ảo, thay `python` bằng `.\myenv\Scripts\python.exe`.

Trên Windows có thể mở cả bốn chương trình cùng lúc bằng `chay_tat_ca.bat`. `canhbao.py` mở thêm chỉ số cổng 8001 cho Prometheus.

Thứ tự mở lại dự án sau khi tắt máy:

- Bật Docker Desktop, rồi chạy `docker compose up -d` trong `D:\DATN`.
- Chạy `chay_tat_ca.bat`, hoặc chạy từng tệp ở trên. Không chạy cả hai cách cùng lúc vì cảnh báo sẽ gửi trùng.
- Bật Máy 1 và Máy 2 trong VirtualBox, producer trong máy ảo tự chạy.
- Mở Grafana tại `http://localhost:3000` và kiểm tra đủ ba máy.

Khi dừng dự án, đóng các cửa sổ chương trình, chạy `docker compose down` rồi tắt máy ảo. Không dùng `docker compose down -v` vì lệnh này xóa dữ liệu.

---

## 5. Máy ảo Máy 1 và Máy 2

Hai máy ảo Ubuntu mô phỏng thêm máy cần giám sát. Máy 1 có tên hệ điều hành là `vm-web`, Máy 2 là `vm-db`. Tên máy hiển thị trên Grafana và trong cảnh báo được đổi trong `config.ini` ở máy chủ giám sát.

Vào máy ảo bằng SSH từ máy thật:

```powershell
ssh -p 2222 giamsat@127.0.0.1
ssh giamsat@192.168.56.102
```

- Dòng đầu vào Máy 1, qua cổng 2222 chuyển tiếp tới cổng SSH của máy ảo.
- Dòng sau vào Máy 2, qua địa chỉ Host-only. Địa chỉ này có thể đổi khi máy ảo khởi động lại, xem địa chỉ mới bằng `ip -4 -br addr`.

Producer trên cả hai máy chạy như một dịch vụ systemd tên `giamsat-producer`. Dịch vụ chạy nền, tự chạy khi bật máy ảo và tự chạy lại sau 5 giây nếu bị lỗi. Không cần gõ lệnh gì mỗi lần bật máy ảo.

Kiểm tra và điều khiển dịch vụ trong máy ảo:

```bash
systemctl is-active giamsat-producer
sudo systemctl restart giamsat-producer
sudo systemctl stop giamsat-producer
journalctl -u giamsat-producer -n 20 --no-pager
```

Chạy producer bằng tay để thử, nhớ dừng dịch vụ trước để không gửi trùng:

```bash
cd ~/giamsat
source venv/bin/activate
python producer.py
```

Tắt máy ảo cho sạch bằng lệnh sau, hoặc chọn Machine rồi Shut Down trong VirtualBox:

```bash
sudo poweroff
```

Đặt múi giờ cho máy ảo, chạy một lần:

```bash
sudo timedatectl set-timezone Asia/Ho_Chi_Minh
```

Chép tệp từ máy thật sang máy ảo, ví dụ khi sửa `sysinfo.py`, rồi chạy lại dịch vụ:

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

Tạo gói rớt và lỗi card mạng thật trên máy Linux, chạy trong máy ảo với quyền root. Nhân tự đếm nên số liệu là thật. Chương trình in bộ đếm tăng lên khi xong, và tự dọn card ảo:

```bash
sudo python3 gay_loi_mang_that.py goi_rot 100
sudo python3 gay_loi_mang_that.py loi_mang 100
```

Tạo thêm các sự cố thật khác trên máy Linux, chỉ dùng thư viện chuẩn, không cần quyền root trừ lúc bật swap. Tham số gồm loại, số giây và mức. `cpu` đặt CPU cả máy ở mức phần trăm cho trước, `ram` giữ RAM đã dùng ở mức phần trăm cho trước, `swap` đẩy swap lên mức cho trước, `dia` tạo tệp lớn để ổ đĩa đầy tới mức cho trước, `dia_io` ghi đĩa với tốc độ MB mỗi giây, `mang` gửi dữ liệu qua card lặp với tốc độ MB mỗi giây. Mặc định các mức nằm giữa ngưỡng cảnh báo và ngưỡng nghiêm trọng. Chương trình tự dọn tệp khi xong.

```bash
python3 gay_su_co_that.py cpu 100 85
python3 gay_su_co_that.py ram 100 85
python3 gay_su_co_that.py dia 100 85
python3 gay_su_co_that.py dia_io 100 70
python3 gay_su_co_that.py mang 100 15
# swap cần có tệp swap, chương trình in lệnh bật khi máy chưa có
python3 gay_su_co_that.py swap 100 75
```

Chạy một lượt tất cả các loại, kể cả gói rớt và lỗi card mạng, mất khoảng 20 phút. Dùng sudo để chương trình tự bật swap tạm và tạo hai lỗi mạng:

```bash
sudo python3 gay_su_co_that.py tat_ca
```

Giả lập máy rớt gói tin, tham số là số giây, số gói rớt mỗi giây và tên máy. Tên máy không có trong hệ thống thì sau khi dừng, `watchdog.py` sẽ báo mất dữ liệu của máy đó:

```powershell
python gia_lap_goi_rot.py 100 12 vm-gia-lap
```

Giả lập các sự cố còn lại bằng số liệu đẩy vào Kafka. Loại là một trong `swap`, `pin`, `dia_io`, `mang`, `loi_mang`, `khoi_dong_lai`. Sau khi nạp lại `ksql_luat.sql` và khởi động lại `canhbao.py`, `watchdog.py`:

```powershell
python gia_lap_su_co.py swap 100
python gia_lap_su_co.py pin 100
python gia_lap_su_co.py dia_io 100
python gia_lap_su_co.py mang 100
python gia_lap_su_co.py loi_mang 100
python gia_lap_su_co.py khoi_dong_lai 100
```

Chạy một lần cả sáu kịch bản trên, mỗi kịch bản 100 giây, nghỉ 45 giây giữa hai kịch bản. Chương trình tự nạp lại `ksql_luat.sql`:

```powershell
python kiem_thu_tat_ca.py
```

Kiểm thử ngưỡng riêng từng máy, không cần Kafka hay Prometheus:

```powershell
python kiem_thu_nguong.py
```

Trên máy ảo, tạo tải CPU dao động và giữ cố định một lượng RAM để mỗi máy có số liệu khác nhau. Mức CPU bị chặn dưới 50% nên tải này không tự gây cảnh báo. Ví dụ dưới đây đặt CPU từ 5% đến 40% trong chu kỳ 180 giây:

```bash
python3 tai_gia_may_ao.py --cpu-nen 0.05 --cpu-dinh 0.40 --chu-ky 180
python3 tai_gia_may_ao.py --cpu-nen 0.15 --cpu-dinh 0.15 --ram-mb 250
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
