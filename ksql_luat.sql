-- Luật lọc thô của ksqlDB. Ngưỡng ở đây chỉ để chọn ứng viên cảnh báo, phải THẤP HƠN hoặc BẰNG
-- mức cảnh báo trong config.ini. Ngưỡng thật và thời gian xác nhận do canhbao.py quyết định.
-- Chạy lại tệp này bao nhiêu lần cũng được: nó xóa các luật cũ rồi tạo lại.

SET 'auto.offset.reset' = 'latest';

TERMINATE ALL;
DROP STREAM IF EXISTS canh_bao;

CREATE STREAM IF NOT EXISTS so_lieu (thoi_gian VARCHAR, host VARCHAR, cpu DOUBLE, ram DOUBLE)
  WITH (KAFKA_TOPIC='system-metrics', VALUE_FORMAT='JSON');

CREATE STREAM IF NOT EXISTS so_lieu_mo_rong (
  thoi_gian VARCHAR, host VARCHAR, swap DOUBLE,
  disk MAP<VARCHAR, DOUBLE>,
  pin STRUCT<phan_tram DOUBLE, cam_sac INT>
) WITH (KAFKA_TOPIC='system-metrics', VALUE_FORMAT='JSON');

CREATE STREAM IF NOT EXISTS so_lieu_mang (
  thoi_gian VARCHAR, host VARCHAR,
  net_loi STRUCT<rot_vao DOUBLE, rot_ra DOUBLE>
) WITH (KAFKA_TOPIC='system-metrics', VALUE_FORMAT='JSON');

CREATE STREAM IF NOT EXISTS so_lieu_vao_ra (
  thoi_gian VARCHAR, host VARCHAR, net_gui DOUBLE, net_nhan DOUBLE,
  disk_io STRUCT<doc_kbps DOUBLE, ghi_kbps DOUBLE>
) WITH (KAFKA_TOPIC='system-metrics', VALUE_FORMAT='JSON');

CREATE STREAM IF NOT EXISTS so_lieu_loi_mang (
  thoi_gian VARCHAR, host VARCHAR,
  net_loi STRUCT<loi_vao DOUBLE, loi_ra DOUBLE>
) WITH (KAFKA_TOPIC='system-metrics', VALUE_FORMAT='JSON');

CREATE STREAM canh_bao (host VARCHAR, loai VARCHAR, gia_tri DOUBLE, thoi_gian VARCHAR)
  WITH (KAFKA_TOPIC='canh-bao', VALUE_FORMAT='JSON');

INSERT INTO canh_bao SELECT host, 'CPU_CAO' AS loai, cpu AS gia_tri, thoi_gian
  FROM so_lieu WHERE cpu > 50;

INSERT INTO canh_bao SELECT host, 'RAM_CAO' AS loai, ram AS gia_tri, thoi_gian
  FROM so_lieu WHERE ram > 50;

INSERT INTO canh_bao SELECT host, 'SWAP_CAO' AS loai, swap AS gia_tri, thoi_gian
  FROM so_lieu_mo_rong WHERE swap > 30;

-- Ổ đầy nhất của máy, bỏ các ổ ảo /dev/loop của Linux
INSERT INTO canh_bao SELECT host, 'DIA_DAY' AS loai,
  ARRAY_MAX(MAP_VALUES(FILTER(disk, (k, v) => NOT (k LIKE '/dev/loop%')))) AS gia_tri, thoi_gian
  FROM so_lieu_mo_rong
  WHERE ARRAY_MAX(MAP_VALUES(FILTER(disk, (k, v) => NOT (k LIKE '/dev/loop%')))) > 50;

INSERT INTO canh_bao SELECT host, 'PIN_YEU' AS loai, pin->phan_tram AS gia_tri, thoi_gian
  FROM so_lieu_mo_rong WHERE pin->phan_tram < 50 AND pin->cam_sac = 0;

INSERT INTO canh_bao SELECT host, 'GOI_ROT' AS loai,
  net_loi->rot_vao + net_loi->rot_ra AS gia_tri, thoi_gian
  FROM so_lieu_mang WHERE net_loi->rot_vao + net_loi->rot_ra > 0;

-- Đọc ghi ổ đĩa và mạng tính bằng megabyte mỗi giây, tổng hai chiều. Lọc thô ở 20 và 5, thấp hơn mức cảnh báo 50 và 20
INSERT INTO canh_bao SELECT host, 'DIA_IO_CAO' AS loai,
  (disk_io->doc_kbps + disk_io->ghi_kbps) / 1024 AS gia_tri, thoi_gian
  FROM so_lieu_vao_ra WHERE (disk_io->doc_kbps + disk_io->ghi_kbps) / 1024 > 20;

INSERT INTO canh_bao SELECT host, 'MANG_CAO' AS loai,
  (net_gui + net_nhan) / 1024 AS gia_tri, thoi_gian
  FROM so_lieu_vao_ra WHERE (net_gui + net_nhan) / 1024 > 5;

INSERT INTO canh_bao SELECT host, 'LOI_MANG' AS loai,
  net_loi->loi_vao + net_loi->loi_ra AS gia_tri, thoi_gian
  FROM so_lieu_loi_mang WHERE net_loi->loi_vao + net_loi->loi_ra > 0;

SHOW QUERIES;
