# Hệ thống giám sát tài nguyên theo thời gian thực và cảnh báo sự cố sử dụng Confluent Kafka

Đồ án tốt nghiệp. Hệ thống thu thập số liệu tài nguyên của máy tính, truyền qua Kafka, hiển thị trên Grafana và tự động cảnh báo khi có sự cố. Khi có cảnh báo, hệ thống nhờ trí tuệ nhân tạo Gemini nhận định, vẽ ảnh chụp số liệu và gửi qua Telegram, đồng thời gửi qua Discord.

![Sơ đồ luồng](so_do_luong.png)

## 1. Tính năng

- Thu thập CPU tổng, CPU từng luồng, tần số CPU, RAM, swap, dung lượng từng ổ đĩa, đọc ghi đĩa, tốc độ mạng, lỗi và gói rớt của card mạng, tiến trình tốn tài nguyên nhất, pin, thời gian chạy.
- Giám sát nhiều máy cùng lúc, mỗi máy là một nhãn `host`. Các máy Windows và Linux cùng gửi vào một cụm Kafka. Khi thử nghiệm, máy ảo được dùng để mô phỏng thêm máy.
- Truyền số liệu qua Kafka mỗi 2 giây, hiển thị trên một dashboard Grafana. Ô chọn máy cho chọn một hoặc nhiều máy cùng lúc, đầu trang có bảng tình trạng từng máy.
- Phát hiện sự cố hai lớp. ksqlDB lọc thô theo ngưỡng thấp, chương trình `canhbao.py` xác nhận vượt ngưỡng liên tục một khoảng thời gian bằng Prometheus để tránh cảnh báo giả.
- Mỗi loại cảnh báo có hai mức, cảnh báo và nghiêm trọng. Ngưỡng và thời gian xác nhận nằm trong `config.ini`, đổi được mà không sửa mã. Mỗi máy có thể có ngưỡng riêng.
- Nhờ trí tuệ nhân tạo Gemini nhận định mức độ nghiêm trọng, nguyên nhân có thể và đề xuất xử lý.
- Vẽ ảnh cảnh báo gồm các biểu đồ quanh thời điểm sự cố, gửi qua Telegram và Discord. Tin đi kèm ảnh nêu mức độ, tên máy, giá trị đo, ngưỡng đã vượt, thời gian kéo dài và phần nhận định của trí tuệ nhân tạo.
- Chương trình canh gác phát hiện máy ngừng gửi số liệu và máy vừa khởi động lại.
- Ghi thời gian từng bước vào `benchmark.csv` để đo độ trễ từ lúc xác nhận sự cố đến lúc gửi tin.
- Dashboard đánh dấu thời điểm gửi cảnh báo trên biểu đồ và hiển thị độ trễ của cảnh báo gần nhất.

## 2. Các loại cảnh báo

Mỗi loại có hai mức. Mức nghiêm trọng được xét trước và báo ngay khi một mẫu vượt ngưỡng, vì cần biết sớm nhất có thể. Mức cảnh báo chỉ gửi khi giá trị vượt ngưỡng liên tục trong `thoi_gian_giay` giây, mặc định 30 giây, để lọc đỉnh tải thoáng qua.

| Loại | Mức cảnh báo | Mức nghiêm trọng | Giá trị trong tin nhắn |
| --- | --- | --- | --- |
| CPU_CAO | trên 80% | trên 90% | Phần trăm CPU |
| RAM_CAO | trên 80% | trên 90% | Đã dùng trên tổng, gigabyte |
| DIA_DAY | trên 80% | trên 90% | Ổ đĩa đầy nhất của máy, đã dùng trên tổng, gigabyte |
| SWAP_CAO | trên 70% | trên 80% | Phần trăm swap |
| PIN_YEU | dưới 30% | dưới 20% | Phần trăm pin, chỉ khi không cắm sạc |
| GOI_ROT | trên 2 gói mỗi giây | trên 5 gói mỗi giây | Tổng gói rớt hai chiều |
| DIA_IO_CAO | trên 50 MB/giây | trên 100 MB/giây | Tổng đọc cộng ghi của mọi ổ đĩa, megabyte mỗi giây |
| MANG_CAO | trên 20 MB/giây | trên 50 MB/giây | Tổng gửi cộng nhận của mọi card mạng, megabyte mỗi giây |
| LOI_MANG | trên 1 lỗi mỗi giây | trên 5 lỗi mỗi giây | Tổng lỗi card mạng hai chiều |
| MAT_DU_LIEU | không có | quá 15 giây không nhận số liệu | Số giây mất liên lạc |
| KHOI_DONG_LAI | không có | thời gian chạy của máy tụt về gần 0 | Số giây máy đã chạy từ lúc khởi động lại |

Ổ đĩa được chọn tự động theo máy, ví dụ ổ C trên Windows hay `/dev/sda2` trên Linux, bỏ qua các ổ ảo `/dev/loop`.

Khoảng nghỉ giữa hai cảnh báo cùng một loại trên cùng một máy là 900 giây, tức 15 phút, đối với CPU và RAM. Riêng ổ đĩa, vì đầy chậm nên mức cảnh báo nghỉ 24 giờ và mức nghiêm trọng nghỉ 1 giờ, khi ổ đĩa về dưới ngưỡng thì được báo lại ngay. Các lần gửi được lưu trong `trang_thai_canh_bao.json` nên chạy lại chương trình không báo lặp.

## 3. Kiến trúc

Số liệu đi theo hai nhánh sau khi vào Kafka.

- Nhánh hiển thị: `consumer.py` đọc Kafka và mở các chỉ số ở cổng 8000, `canhbao.py` mở chỉ số cảnh báo đã gửi ở cổng 8001, Prometheus thu thập mỗi 5 giây, Grafana hiển thị và đánh dấu thời điểm gửi cảnh báo trên biểu đồ.
- Khởi động nhanh trên Windows: chạy `chay_tat_ca.bat` để mở consumer, canhbao, watchdog và producer của máy chủ.
- Nhánh cảnh báo gồm hai lớp:
  - Lớp lọc thô: ksqlDB lọc số liệu vượt ngưỡng thấp và ghi vào chủ đề `canh-bao` làm ứng viên.
  - Lớp xác nhận: `canhbao.py` đọc ứng viên, nhờ `luat.py` hỏi Prometheus xem giá trị có vượt ngưỡng liên tục đủ thời gian xác nhận không. Nếu có, lấy số liệu quanh sự cố, hỏi Gemini, vẽ ảnh và gửi đi. Tăng đột biến ngắn bị loại và chỉ ghi nhật ký.

Ngưỡng thô trong ksqlDB phải thấp hơn hoặc bằng mức cảnh báo trong `config.ini`, để không bỏ sót ứng viên. Ứng viên nằm trong Kafka quá 30 giây bị bỏ qua.

ksqlDB chỉ phản ứng khi có bản ghi đến nên không tự phát hiện được việc máy ngừng gửi, cũng không thấy máy vừa khởi động lại khi nó gửi lại ngay. Hai việc này do `watchdog.py` đảm nhiệm: chương trình hỏi Prometheus về tuổi số liệu và thời gian chạy của từng máy, rồi đẩy `MAT_DU_LIEU` hoặc `KHOI_DONG_LAI` vào chủ đề `canh-bao`.

Các máy khác gửi số liệu vào Kafka qua cổng 9094 của máy chủ giám sát. Với máy ảo VirtualBox, máy ảo dùng thêm card mạng Host-only để kết nối tới địa chỉ 192.168.56.1.

## 4. Cấu trúc thư mục

```text
DATN/
├── sysinfo.py             Đọc số liệu của máy bằng psutil
├── producer.py            Gửi số liệu vào chủ đề system-metrics
├── consumer.py            Đọc Kafka, mở chỉ số cho Prometheus ở cổng 8000
├── canhbao.py             Đọc ứng viên từ chủ đề canh-bao, xác nhận rồi gửi cảnh báo
├── luat.py                Hỏi Prometheus xem giá trị vượt ngưỡng liên tục đủ lâu chưa
├── xu_ly.py               Lấy số liệu, hỏi Gemini, vẽ ảnh, gửi tin
├── thu_thap.py            Truy vấn Prometheus lấy số liệu quanh thời điểm sự cố
├── ai_tom_tat.py          Tạo câu lệnh gửi Gemini và nhận nhận định
├── ve_anh.py              Vẽ ảnh cảnh báo bằng matplotlib
├── gui_tin.py             Gửi ảnh qua Telegram và Discord
├── watchdog.py            Phát hiện máy ngừng gửi số liệu hoặc khởi động lại
├── canhbao_thu.py         Chạy thử một loại cảnh báo
├── stresscpu.py           Tạo tải giả cho CPU
├── stressram.py           Tạo tải giả cho RAM
├── gia_lap_goi_rot.py     Giả lập máy rớt gói tin ở mức số liệu
├── gay_loi_mang_that.py   Tạo gói rớt và lỗi card mạng thật trên máy Linux, cần sudo
├── gia_lap_su_co.py       Giả lập swap cao, pin yếu, đĩa, mạng, lỗi mạng, khởi động lại
├── gay_su_co_that.py      Tạo sự cố thật trên máy Linux: cpu, ram, swap, dia, dia_io, mang
├── kiem_thu_tat_ca.py     Nạp lại luật ksqlDB rồi chạy lần lượt các kịch bản giả lập
├── tai_gia_may_ao.py      Tạo tải CPU và RAM dao động trên máy ảo để các máy có số liệu khác nhau
├── chay_tat_ca.bat        Mở các chương trình Python trên Windows
├── COMMANDS.md            Tổng hợp các lệnh hay dùng
├── telegram_thu.py        Kiểm tra bot Telegram
├── gemini_thu.py          Kiểm tra khóa Gemini
├── common/                Cấu hình, ngưỡng chung và riêng từng máy, ghi nhật ký dùng chung
├── kiem_thu_nguong.py     Kiểm thử ngưỡng riêng từng máy, không cần Kafka
├── config.ini             Cấu hình chung
├── .env.example           Mẫu tệp biến môi trường
├── docker-compose.yml     Kafka, Prometheus, Grafana, ksqlDB
├── ksql_luat.sql          Các luồng và luật lọc thô của ksqlDB
├── prometheus.yml         Cấu hình Prometheus
├── grafana_giam_sat_tong_hop.json   Dashboard Grafana
└── requirements.txt       Thư viện Python
```

Các tệp kết quả đo: `benchmark.csv` (thời gian từng bước của mỗi cảnh báo), `ket_qua_do_tre.csv` và `bieu_do_do_tre.png` (số liệu tổng hợp và biểu đồ độ trễ). Các tệp sinh ra khi chạy: `trang_thai_canh_bao.json` (lần gửi gần nhất), `giam_sat.log` (nhật ký), thư mục `anh_canh_bao` (ảnh đã gửi), ba tệp này không đưa lên GitHub.

## 5. Yêu cầu

- Python 3.10 trở lên.
- Docker Desktop.
- Một bot Telegram và khóa Gemini. Kênh Discord là tùy chọn.

## 6. Cài đặt và chạy

### Bước 1: Môi trường Python

```powershell
python -m venv myenv
.\myenv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Bước 2: Tệp `.env`

Sao chép `.env.example` thành `.env` rồi điền giá trị thật. Không đưa tệp `.env` lên GitHub.

```env
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
GEMINI_API_KEY=
DISCORD_WEBHOOK_URL=
```

- Tạo bot Telegram qua BotFather để lấy `TELEGRAM_BOT_TOKEN`.
- Mở bot trong Telegram và gửi một tin bất kỳ, rồi chạy `python telegram_thu.py`. Chương trình in ra mã cuộc trò chuyện để điền vào `TELEGRAM_CHAT_ID` và gửi một tin thử.
- Lấy khóa Gemini ở Google AI Studio, kiểm tra bằng `python gemini_thu.py`.

### Bước 3: Khởi động Kafka, Prometheus, Grafana, ksqlDB

```powershell
docker compose up -d
docker compose ps
```

Các dịch vụ mở tại Kafka `localhost:9092`, Prometheus `http://localhost:9090`, Grafana `http://localhost:3000`, ksqlDB `http://localhost:8088`.

### Bước 4: Tạo luật cảnh báo trong ksqlDB

Toàn bộ luồng và luật nằm trong `ksql_luat.sql`. Chép tệp vào container rồi chạy:

```powershell
docker compose cp ksql_luat.sql ksqldb-cli:/tmp/ksql_luat.sql
docker compose exec ksqldb-cli ksql http://ksqldb-server:8088 --file /tmp/ksql_luat.sql
```

Cuối kết quả phải liệt kê 9 truy vấn ở trạng thái `RUNNING`, mỗi truy vấn ứng với một loại sự cố do ksqlDB lọc. Kiểm tra lại sau này bằng `SHOW QUERIES;` trong ksqlDB CLI.

Tệp này xóa và tạo lại luồng `canh_bao`, nên chạy lại bao nhiêu lần cũng được. Khi chạy `docker compose down` rồi `up` lại thì các luồng trong ksqlDB bị mất, cần chạy lại hai lệnh trên.

### Bước 5: Chạy các chương trình Python

Mỗi lệnh chạy trong một cửa sổ terminal riêng.

```powershell
python consumer.py
python producer.py
python canhbao.py
python watchdog.py
```

### Bước 6: Dashboard Grafana

1. Mở `http://localhost:3000`, thêm nguồn dữ liệu Prometheus với địa chỉ `http://prometheus:9090`.
2. Chọn Dashboards, New, Import, tải tệp `grafana_giam_sat_tong_hop.json` và chọn nguồn dữ liệu Prometheus vừa thêm.
3. Prometheus thu thập hai nguồn, `consumer.py` ở cổng 8000 và `canhbao.py` ở cổng 8001, khai báo trong `prometheus.yml`.

Dashboard gồm bảng tình trạng từng máy, các biểu đồ CPU, RAM, ổ đĩa, mạng, tiến trình và đường truyền dữ liệu. Các thời điểm gửi cảnh báo được đánh dấu bằng đường dọc trên biểu đồ, có thể tắt bằng công tắc Cảnh báo đã gửi ở đầu trang. Ô chọn máy có mục Tất cả, hoặc chọn một số máy bằng ô tích. Chữ Selected trong ô chọn là chuỗi cố định của Grafana, chưa có tiếng Việt.

## 7. Cấu hình

Tệp `config.ini` chứa các tham số chính.

- `NGUONG thoi_gian_giay`: thời gian vượt ngưỡng liên tục trước khi báo mức cảnh báo, mặc định 30 giây. Đặt 0 để báo ngay.
- `NGUONG thoi_gian_nghiem_trong_giay`: thời gian vượt ngưỡng liên tục trước khi báo mức nghiêm trọng, mặc định 0 là báo ngay khi một mẫu vượt ngưỡng.
- `NGUONG cpu_canh_bao`, `cpu_nghiem_trong` và các khóa tương tự cho `ram`, `dia`, `swap`, `pin`, `rot`, `dia_io`, `mang`, `loi`: hai mức ngưỡng của từng loại.
- `KHOANG_NGHI`: khoảng nghỉ riêng theo loại và mức, ví dụ `dia_canh_bao = 86400`, `cpu_canh_bao = 900`. Loại nào không khai báo dùng `CANHBAO khoang_nghi`, mặc định 300 giây.
- `PRODUCER chu_ky`: chu kỳ gửi số liệu, mặc định 2 giây.
- `PROMETHEUS cua_so_giay`, `sau_canh_bao_giay`, `doi_toi_giay`: khoảng thời gian lấy số liệu quanh sự cố và thời gian chờ để Prometheus có đủ số liệu.
- `AI cac_mo_hinh`: danh sách mô hình Gemini, thử lần lượt khi gặp lỗi.
- `WATCHDOG chu_ky_giay`, `mat_du_lieu_giay`: chu kỳ kiểm tra và ngưỡng báo mất dữ liệu.
- `TEN_HIEN_THI`: đổi tên máy của hệ điều hành sang tên hiển thị trên Grafana và trong cảnh báo, theo dạng `vm-web = Máy 1`. Máy không khai báo giữ nguyên tên. Việc đổi tên làm ở máy chủ giám sát nên không phải sửa gì trên các máy gửi số liệu. Sau khi đổi, chạy lại `consumer.py`, `canhbao.py` và `watchdog.py`.

Ngưỡng riêng từng máy khai báo trong mục `[NGUONG.<tên máy>]`, tên máy là tên hiển thị hoặc tên máy của hệ điều hành, không phân biệt hoa thường. Chỉ cần ghi khóa khác ngưỡng chung, khóa không ghi dùng ngưỡng chung. Ví dụ máy thật chạy thêm máy ảo nên RAM thường trên 80%:

```ini
[NGUONG.LAPTOPcuaHuong]
ram_canh_bao = 90
ram_nghiem_trong = 95
```

Chương trình kiểm tra khi khởi động và dừng với thông báo rõ nếu khóa gõ sai, hai mức sai thứ tự, hoặc ngưỡng cảnh báo nằm lỏng hơn mức lọc thô của ksqlDB. Ngưỡng riêng áp dụng cho việc xác nhận, nội dung tin và vạch ngưỡng trên ảnh. Kiểm thử bằng `python kiem_thu_nguong.py`.

Sau khi đổi ngưỡng trong `[NGUONG]` hoặc `[NGUONG.<tên máy>]`, chạy lại `canhbao.py`. Ngưỡng thô của ksqlDB nằm trong `ksql_luat.sql` và chỉ cần sửa khi muốn đặt mức cảnh báo thấp hơn các giá trị đó.

## 8. Kiểm thử

Chạy thử một loại cảnh báo mà không cần gây sự cố thật. Ảnh gửi đi có nhãn CHẠY THỬ.

```powershell
python canhbao_thu.py CPU_CAO
python canhbao_thu.py RAM_CAO nghiem_trong
python canhbao_thu.py DIA_DAY canh_bao
python canhbao_thu.py GOI_ROT
python canhbao_thu.py DIA_IO_CAO
python canhbao_thu.py MANG_CAO
python canhbao_thu.py LOI_MANG
python canhbao_thu.py KHOI_DONG_LAI
```

Tạo gói rớt và lỗi card mạng thật trên máy Linux, chạy trong máy ảo với quyền root. Chương trình không sửa số liệu mà làm cho nhân tự đếm: gói rớt từ một card mạng ảo kiểu tun nhận gói sai định dạng, lỗi từ một đường hầm ipip gửi tới địa chỉ không có đường đi. Tham số gồm loại, số giây và số gói mỗi giây. Cuối lần chạy chương trình in bộ đếm của nhân tăng bao nhiêu, rồi tự xóa card ảo.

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

Giả lập máy rớt gói tin ở mức số liệu, khi không có máy Linux để gây sự cố thật. Kịch bản gửi số liệu rớt 12 gói mỗi giây vào Kafka dưới tên máy chỉ định, các bước phía sau chạy thật. Tham số gồm số giây, số gói rớt mỗi giây và tên máy, tên máy mặc định là `vm-gia-lap`.

```powershell
python gia_lap_goi_rot.py 100 12 vm-db
```

Giả lập sự cố khác bằng số liệu đẩy vào Kafka dưới tên máy riêng, các bước phía sau chạy thật. Loại gồm `swap`, `pin`, `dia_io`, `mang`, `loi_mang`, `khoi_dong_lai`. Tham số gồm loại, số giây và tên máy, mặc định 100 giây và `vm-gia-lap`.

```powershell
python gia_lap_su_co.py swap 100
python gia_lap_su_co.py pin 100
python gia_lap_su_co.py dia_io 100
python gia_lap_su_co.py mang 100
python gia_lap_su_co.py loi_mang 100
python gia_lap_su_co.py khoi_dong_lai 100
```

Tạo sự cố thật bằng tải giả trên máy thật. Trên máy ảo, `tai_gia_may_ao.py` tạo tải CPU dao động và giữ cố định một lượng RAM, giới hạn dưới 50% CPU để không tự gây cảnh báo.

```powershell
python stresscpu.py
python stressram.py
python kiem_thu_tat_ca.py
```

Lệnh cuối chạy lần lượt sáu kịch bản giả lập, mỗi kịch bản 100 giây, nghỉ 45 giây giữa hai kịch bản.

Thử cảnh báo giả: tạo tải CPU ở mức 80 đến 90% dưới 30 giây thì nhật ký `canhbao.py` ghi "Chưa đủ 30 giây vượt ngưỡng cảnh báo" và không có tin nhắn. Giữ trên 40 giây thì có tin nhắn mức cảnh báo. Tải trên 90% thì có tin mức nghiêm trọng ngay sau mẫu đầu tiên vượt ngưỡng.

Thử cảnh báo mất dữ liệu: để `watchdog.py` và `canhbao.py` chạy, tắt `producer.py` hơn 15 giây.

Muốn thử lại một cảnh báo đã gửi trong thời gian nghỉ, tắt `canhbao.py`, xóa `trang_thai_canh_bao.json` rồi chạy lại.

## 8.1. Chạy thêm máy giám sát

Mỗi máy muốn giám sát chỉ cần chạy `producer.py` và gửi được tới Kafka. Khi thử nghiệm, máy ảo VirtualBox được dùng để mô phỏng thêm máy. Trên máy chủ giám sát cần mở cổng Kafka 9094 và địa chỉ 192.168.56.1 của card Host-only, đã khai báo trong `docker-compose.yml`. Máy ảo Ubuntu có hai card mạng, card NAT để vào mạng ngoài và cổng chuyển tiếp 2222 cho SSH, card Host-only để gửi vào Kafka.

Trên máy ảo, cài `python3-venv`, tạo môi trường ảo và cài `psutil`, `confluent-kafka`, `python-dotenv`. Chép `sysinfo.py`, `producer.py`, `config.ini`, thư mục `common` sang máy ảo bằng `scp`, rồi sửa trong `config.ini` của máy ảo:

```ini
bootstrap_servers = 192.168.56.1:9094
```

Đặt múi giờ `Asia/Ho_Chi_Minh` cho máy ảo, rồi chạy `python producer.py` để thử. Tên máy trên Grafana và trong cảnh báo lấy từ tên máy của hệ điều hành.

Để producer chạy nền và tự chạy khi bật máy ảo, cài thành dịch vụ systemd `giamsat-producer` với `User=giamsat`, `WorkingDirectory=/home/giamsat/giamsat`, `ExecStart=/home/giamsat/giamsat/venv/bin/python producer.py` và `Restart=always`. Sau đó bật dịch vụ bằng `sudo systemctl enable --now giamsat-producer`. Cả Máy 1 và Máy 2 trong thử nghiệm đều chạy theo cách này.

Tạo tải CPU trên máy ảo để thử:

```bash
timeout 70 python3 -c "while True: pass"
```

## 9. Hạn chế

- Tin mức cảnh báo được gửi sau khoảng thời gian xác nhận, mặc định 30 giây, cộng thêm thời gian xử lý của trí tuệ nhân tạo, vẽ ảnh và gửi tin. Mức nghiêm trọng không chờ xác nhận. Số đo nằm trong `benchmark.csv`.
- Vì mức nghiêm trọng không xác nhận, một mẫu đọc ghi ổ đĩa hay mạng tăng vọt ngắn vẫn có thể gây cảnh báo nghiêm trọng nếu vượt ngưỡng 100 hoặc 50 MB/giây.
- Mỗi cảnh báo được xử lý lần lượt, nên khi nhiều sự cố xảy ra cùng lúc, các cảnh báo sau phải chờ. Chưa đo trường hợp nhiều máy cùng gặp sự cố.
- Ngưỡng thô trong ksqlDB là hằng số dùng chung cho mọi máy, phải giữ thấp hơn mức cảnh báo của mọi máy.
- Mới thử trên một nút Kafka và ba máy, một máy thật và hai máy ảo.
- Gói rớt và lỗi card mạng được thử thật bằng `gay_loi_mang_that.py`, nhưng trên card mạng ảo do chương trình tạo, chưa thử với card vật lý rớt gói hoặc lỗi do phần cứng.
- Ngưỡng 80% và 90% là giá trị khởi điểm theo thông lệ, chưa suy ra từ số liệu đo nhiều tuần.
- Máy ngừng gửi số liệu vẫn hiện trên dashboard với giá trị cuối cùng cho đến khi chạy lại `consumer.py`, cột cập nhật cách đây cho biết máy đã im lặng.
- Đồng hồ giữa các máy có thể lệch nên thời điểm cảnh báo lấy theo giờ của máy chủ giám sát.
- Ứng viên cảnh báo chờ trong Kafka quá 30 giây bị bỏ. Tuổi này tính theo dấu thời gian do máy gửi đặt, nên `canhbao.py` trừ độ lệch đồng hồ ước lượng riêng cho từng máy, lấy bằng tuổi nhỏ nhất trong 5 phút gần nhất. Cơ chế này chưa thử với đồng hồ lệch thật. Đồng hồ nhảy đột ngột hàng chục giây có thể làm ứng viên bị bỏ trong tối đa 5 phút, nhật ký ghi dòng "Bỏ qua ứng viên". Nên đồng bộ giờ bằng NTP.
- Số liệu và tên tiến trình được gửi tới dịch vụ Gemini của Google khi có cảnh báo.

## 10. Kết quả đo độ trễ

Thời gian trung bình từ lúc xác nhận sự cố đến lúc gửi tin, chưa tính 30 giây chờ xác nhận, đo với cấu hình hiện tại. Mẫu gồm cảnh báo của máy thật, Máy 1 và Máy 2, không tính số liệu giả lập và đã bỏ các cảnh báo báo nhầm. Các mẫu chậm nhất là những lần Telegram hoặc Discord phản hồi chậm, kéo bước gửi lên hàng chục giây. Số liệu tổng hợp trong `ket_qua_do_tre.csv`, biểu đồ trong `bieu_do_do_tre.png`.

| Loại sự cố | Số lần đo | Trung bình | Độ lệch chuẩn |
| --- | --- | --- | --- |
| CPU cao | 6 | 19,3 giây | 11,2 |
| RAM cao | 34 | 13,7 giây | 7,6 |
| Swap cao | 1 | 20,2 giây | 0 |
| Pin yếu | 3 | 35,3 giây | 4,2 |
| Ổ đĩa đầy | 1 | 18,1 giây | 0 |
| Ổ đĩa đọc ghi | 2 | 13,4 giây | 0 |
| Mạng tải cao | 1 | 13,5 giây | 0 |
| Mạng rớt gói | 1 | 14,9 giây | 0 |
| Lỗi card mạng | 1 | 14,8 giây | 0 |
| Khởi động lại | 6 | 18,9 giây | 15,9 |
| Mất dữ liệu | 9 | 15,9 giây | 5,7 |
| Tất cả | 65 | 16,2 giây | 9,3 |

Thời gian chờ số liệu sau sự cố đến Prometheus là 7,5 giây, trí tuệ nhân tạo 2,5 giây, vẽ ảnh 1,3 giây và gửi tin 4,2 giây, tổng cộng khoảng 16 giây. Mức nghiêm trọng không chờ xác nhận nên tin đến sau khoảng 17 giây kể từ mẫu vượt ngưỡng, trung bình của 8 lần đo sau khi đặt quy tắc báo ngay, chậm nhất khoảng 42 giây. Mức cảnh báo cộng thêm 30 giây xác nhận nên tin đến sau khoảng 46 giây.

## 11. Dừng hệ thống

Nhấn Ctrl+C ở các cửa sổ đang chạy chương trình Python, rồi tắt các dịch vụ.

```powershell
docker compose down
```
