# Thiết kế: dữ liệu địa điểm từ nguồn mở và làm giàu bằng AI

Ngày: 2026-12-23. Trạng thái: chờ duyệt.

## Mục đích

LocalMate cần biết đủ địa điểm ở Đà Nẵng để tìm kiếm và gợi ý. Hiện hai bảng `places_metadata` và `place_text_embeddings` đang trống. `backend/scripts/import_osm.py` chỉ lấy một nguồn, một khung, vài loại địa điểm, và không biết mình còn thiếu bao nhiêu.

## Mục tiêu

- Gộp OpenStreetMap, Overture Maps và Foursquare OS Places, mỗi địa điểm chỉ xuất hiện một lần.
- Phủ nội thành Đà Nẵng và Hội An (đề xuất của Claude, cần bạn xác nhận).
- Báo cáo được độ phủ: mỗi nguồn đóng góp gì, còn thiếu khoảng bao nhiêu.
- Bổ sung giờ mở cửa, món, giá, mô tả cho những địa điểm có nguồn đọc được, mỗi thông tin kèm link nguồn.
- Chạy lại được mỗi tháng mà không làm hỏng lịch trình người dùng đã lưu.

## Không làm

- Không cào Google Maps, không lấy đánh giá hay ảnh của Google.
- Không thu thập tự động trên Facebook, Instagram, TikTok hay trang đặt phòng.
- Không sao chép ảnh từ website của quán.
- Không lấy toàn bộ tỉnh Quảng Nam cũ.
- Không dựng hàng đợi công việc, cron hay dịch vụ chạy nền.

## Ràng buộc

- Lịch trình đã lưu trỏ tới `place_id`, nên ID đã cấp thì không đổi và không bị xoá.
- Giấy phép: OSM theo ODbL (phải ghi nguồn, và dữ liệu phái sinh từ OSM chịu cùng giấy phép khi phân phối lại), Overture Places theo CDLA-Permissive-2.0 (bản ghi gốc Foursquare theo Apache-2.0), Foursquare OS theo Apache-2.0. Web phải hiện "© OpenStreetMap contributors, Overture Maps Foundation, Foursquare".
- Backend chạy trên Vercel; pipeline chạy tay từ máy bạn, không chạy trong API.

## Điều đo được

Một trang mẫu 100 địa điểm Overture ở trung tâm Đà Nẵng (bản 2026-12-16.0, không phải mẫu ngẫu nhiên):

| Thông tin | Số địa điểm |
|---|---|
| Có số điện thoại | 88 |
| Có link Facebook (`socials`) | 100 |
| Có website không phải mạng xã hội hay sàn | 23 |
| Độ tin cậy dưới 0,5 | 34 |

Cả 100 bản ghi đều đến từ Meta. Mẫu cũng có nhiều loại không liên quan du lịch (sửa điện thoại, dịch vụ cho thuê).

Hệ quả: đọc website của quán chỉ làm giàu được một phần nhỏ, khoảng một phần tư nếu mẫu này đại diện. Phần còn lại chỉ có tên, loại, địa chỉ, toạ độ, điện thoại.

## Các cách đã cân nhắc

| Cách | Được | Mất | Kết quả |
|---|---|---|---|
| Gộp nguồn mở, làm giàu từ website | Miễn phí, được lưu, chạy lại được | Không có đánh giá, ảnh; làm giàu được ít | **Đã chọn** |
| Thêm Google Places API | Có đánh giá, dữ liệu mới | Tốn tiền, hạn chế lưu | Để sau |
| Cào Google Maps | Nhiều thông tin | Trái điều khoản, dễ bị chặn, hay hỏng | Loại |

Bản nháp trước có "chia ô thích ứng" và "hàng đợi". Hai thứ đó chỉ cần khi phải cào theo trang kết quả. Nguồn mở tải được theo khung toạ độ nên bỏ.

## Luồng xử lý

```text
1. collect   OSM, Overture, Foursquare ──► file cục bộ (một file mỗi nguồn)
2. merge     chuẩn hoá ► khử trùng ► lọc ──► danh sách địa điểm + báo cáo độ phủ
3. load      ghi Supabase + embedding
4. enrich    website của quán, Wikipedia ──► thông tin có nguồn
```

Mỗi bước là một lệnh riêng, đọc kết quả bước trước. Bước 1 và 2 không đụng database.

### 1. Thu thập

- Hai khung toạ độ: nội thành Đà Nẵng (gồm Bà Nà) và Hội An. Toạ độ chính xác người viết code chọn và ghi trong một file cấu hình.
- OSM: Overpass, mở rộng thêm `shop`, `historic`, `leisure`; thử lại khi máy chủ trả 502/504.
- Overture: tải theo khung bằng công cụ chính thức `overturemaps`.
- Foursquare: cần token do bạn tự tạo. Thiếu token thì pipeline chạy với hai nguồn và ghi rõ trong báo cáo.
- Thư viện mới nằm trong nhóm phụ thuộc riêng (`pipeline`), không vào bản triển khai API.

### 2. Gộp

- Loại giữ lại: ăn uống, cà phê, bar, lưu trú, tham quan, di tích, bãi biển, chợ, quà lưu niệm, mua sắm lớn, spa, giải trí, bến xe và sân bay. Loại bỏ dịch vụ và cửa hàng không phục vụ khách du lịch.
- Hai bản ghi là một khi: tên đã chuẩn hoá giống nhau (bỏ dấu, bỏ từ chung như "quán", "nhà hàng"), cách nhau dưới ngưỡng, loại tương thích; hoặc trùng số điện thoại và ở gần nhau. Ngưỡng chỉnh theo khoảng 100 cặp được gán nhãn tay.
- Khi giá trị khác nhau: chọn theo thứ tự ưu tiên từng trường, giữ nguyên mọi bản gốc.
- Công bố địa điểm khi có từ hai nguồn xác nhận, hoặc có trong OSM, hoặc độ tin cậy từ 0,5. Bản không đạt vẫn lưu, không hiện.
- Báo cáo độ phủ: số theo nguồn, theo loại, theo ô lưới; ước lượng từ phần trùng giữa các nguồn (chỉ để tham khảo, vì các nguồn không độc lập); và tỷ lệ tìm thấy trong danh sách khoảng 50 địa điểm bạn biết chắc.

### 3. Nạp database

Thêm qua migration:

- `place_sources`: `source`, `source_id` (khoá chính), `place_id`, `payload`, `license`, `fetched_at`.
- `place_facts`: `place_id`, `field`, `value`, `source_url`, `model`, `extracted_at`.
- `places_metadata`: thêm `is_published boolean`.

Hai bảng mới bật RLS và không cấp quyền cho `anon`, giống các bảng hiện có.

`place_id` lấy từ nguồn đầu tiên tạo ra địa điểm (`osm_…`, `ovt_…`, `fsq_…`). Lần chạy sau tra `place_sources` để giữ ID cũ. Địa điểm biến mất khỏi nguồn thì bỏ công bố, không xoá.

Mọi truy vấn tìm kiếm trong backend phải lọc `is_published`; tra theo `place_id` (lịch trình đã lưu) thì không lọc. Embedding dùng lại `build_source_text` và `needs_embedding`, chỉ tạo cho địa điểm được công bố.

### 4. Làm giàu

- Nguồn: website riêng của quán; Wikipedia cho điểm tham quan (ghi nguồn CC BY-SA). Bỏ mạng xã hội và sàn đặt phòng.
- Tôn trọng `robots.txt`, một yêu cầu mỗi vài giây cho mỗi tên miền, giới hạn dung lượng trang, chặn địa chỉ mạng nội bộ.
- Gemini trả về theo schema cố định. Mỗi thông tin phải kèm đoạn trích có thật trong trang; không khớp thì bỏ.
- Nội dung trang là dữ liệu, không phải lệnh: chỉ nhận các trường đã định nghĩa, dạng chữ thuần.
- Chạy lại chỉ xử lý trang đã đổi. Có `--limit` để kiểm soát quota.

## Xử lý lỗi

Một nguồn lỗi thì bước thu thập báo lỗi và giữ file cũ. Bước gộp từ chối chạy khi số bản ghi một nguồn giảm quá nửa so với lần trước. Nạp và làm giàu lưu theo lô nên dừng giữa chừng chạy tiếp được.

## Kiểm thử

Test đơn vị cho chuẩn hoá tên, khớp trùng, ưu tiên trường, giữ `place_id`, lọc công bố, kiểm tra đoạn trích, chặn địa chỉ nội bộ. Không test nào gọi mạng.

## Thứ tự làm

1. Thu thập và gộp, ra báo cáo. **Dừng để bạn xem số liệu.**
2. Migration và nạp database (ghi vào Supabase thật, cần bạn đồng ý trước khi chạy).
3. Làm giàu, thử 50 địa điểm trước.
4. Hiện dòng ghi nguồn trên web.

## Người viết code tự quyết

Tên module, định dạng file trung gian, thư viện so khớp chuỗi, kích thước lô.

## Chưa kiểm chứng

- Số địa điểm thực tế của từng nguồn trong hai khung.
- Cách lấy Foursquare OS hiện tại (Places Portal hay Hugging Face).
- Hạn mức Gemini cho vài nghìn đến vài chục nghìn embedding.
