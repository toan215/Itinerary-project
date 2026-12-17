# Thiết kế: dựng lại backend LocalMate cho riêng mình

Ngày: 2026-12-17. Trạng thái: **chờ duyệt**.

## Mục đích

Backend cũ phụ thuộc hạ tầng của nhóm cũ, và database (Supabase, Neo4j) không còn nữa. Giữ code FastAPI, chạy lại trên tài khoản của bạn, tốn ít tiền và ít thứ phải quản nhất.

**Xong khi:** web trên Vercel gọi được backend mới, tìm được địa điểm ở Đà Nẵng, đăng nhập Google được và lưu được lịch trình.

## Phạm vi

**Làm:** database mới, nạp địa điểm từ OpenStreetMap, bỏ Neo4j và SigLIP/torch, đổi sang model Gemini còn chạy, vá lỗ hổng đăng nhập, đưa lên Render.

**Chưa làm:** ảnh và đánh giá địa điểm, đặt chỗ (booking), MegaLLM/DeepSeek, lưu lịch sử chat và bản nháp planner vào database, khu vực ngoài thành phố Đà Nẵng (Hội An, Quảng Nam), đổi giao diện.

**Không được:** chép quyền ghi cho người lạ từ schema cũ; đưa key vào git; đụng vào tài khoản của người khác.

## Các hướng đã cân nhắc

| Hướng | Được | Mất |
|---|---|---|
| **A (đã chọn)**: chỉ Supabase + Gemini, host Render | Một database, một key AI, có gói miễn phí | Phải viết lại truy vấn địa điểm và tìm theo ảnh |
| B: Supabase + Neo4j mới, giữ SigLIP | Sửa ít code | Cần host trả phí, hai database |
| C: như B, chạy trên máy nhà qua tunnel | Miễn phí | Máy phải bật |

Chọn A vì phần đồ thị của Neo4j không được code nào gọi tới, còn PostGIS làm được việc tìm quanh một vị trí.

## Kiến trúc

```text
Vercel (React) ──► Render (FastAPI) ──► Supabase: Postgres + PostGIS + pgvector, Auth, Storage
                                   └──► Gemini: chat, embedding, đọc ảnh
                                   └──► Brave (tuỳ chọn), Nominatim (tìm toạ độ)
```

## Dữ liệu

- Script `backend/scripts/import_osm.py` lấy từ Overpass API trong khung bao thành phố (gồm cả Bà Nà): quán ăn, cafe, bar, khách sạn, điểm tham quan, bãi biển, phòng gym. Đếm thử ngày 2026-12-17 với khung hẹp hơn: **2.331 địa điểm** có tên.
- Loại địa điểm được đổi sang tên mà code đang lọc (`cafe` thành `Coffee shop`, món ăn thành `Seafood restaurant`...).
- Chạy lại nhiều lần được: cập nhật chỗ cũ, chỉ tạo lại embedding khi nội dung đổi, dừng giữa chừng thì chạy tiếp.
- Giấy phép ODbL: web phải ghi "© OpenStreetMap contributors".

**Chất lượng dữ liệu thấp hơn trước.** Trong 2.331 địa điểm chỉ 22 có mô tả, 14 có ảnh, 319 có giờ mở cửa, không có đánh giá. Web phải ẩn điểm sao khi không có, không hiện 0 sao.

## Database

Bảng: `profiles` (có cột `email`), `itineraries`, `itinerary_stops`, `places_metadata`, `place_text_embeddings` (vector 768 chiều).

- Viết lại schema từ các câu SQL trong code. File `docs/backend/schema_supabase.txt` đã lệch (thiếu `profiles.email` mà đăng nhập cần).
- Bật Row Level Security trên mọi bảng, không cấp quyền cho `anon`. Chỉ backend đọc ghi.
- Không tạo `bookings` và `place_image_embeddings` (chưa dùng).

## Thay đổi ở backend

| Phần | Thay đổi |
|---|---|
| Địa điểm (`graph_tool.py`) | Truy vấn PostGIS thay Cypher. Xoá Neo4j client, biến môi trường, thư viện. `/health` kiểm tra Postgres. |
| Tìm theo ảnh (`visual_tool.py`) | Gemini mô tả ảnh người dùng gửi, rồi tìm theo mô tả đó. Không cần ảnh địa điểm. Xoá SigLIP, torch. |
| Embedding | `gemini-embedding-2`, 768 chiều. |
| Chat | Mặc định `gemini-3.8-flash` (đổi được bằng biến môi trường), nhà cung cấp mặc định là Google. |
| Đăng nhập | Xem mục dưới. |
| CORS | Chỉ cho domain Vercel của bạn và localhost. |
| Đóng gói | Dockerfile gọn, nghe cổng `PORT` của Render. |

### Lỗ hổng đăng nhập phải vá

Hiện các API lịch trình và planner tin `user_id` gửi trên URL, không kiểm tra token. Ai biết `user_id` của người khác thì đọc, sửa, xoá được dữ liệu của họ.

- Backend lấy người dùng từ token trong header `Authorization`, bỏ tham số `user_id`.
- Lịch trình, planner, upload ảnh: bắt buộc đăng nhập.
- Chat: không đăng nhập vẫn dùng được.
- Bỏ lệnh ghi vào `auth.audit_log` khi đăng xuất.

## Thay đổi ở frontend

- `VITE_API_URL` trỏ sang Render; bỏ địa chỉ Hugging Face viết sẵn.
- Mọi lệnh gọi cần đăng nhập gửi kèm token, bỏ `user_id` trên URL.
- Google Client ID đọc từ `VITE_GOOGLE_CLIENT_ID`; bỏ tài khoản thử viết cứng.
- Thêm dòng ghi nguồn OpenStreetMap, ẩn điểm sao khi trống.

## Việc bạn cần làm

Mình không nhập key hay mật khẩu thay bạn.

1. Đồng ý cho mình tạo project Supabase mới (gói miễn phí), hoặc bạn tự tạo.
2. Tạo Gemini API key ở Google AI Studio.
3. Tạo Google OAuth Client ID của bạn.
4. Tạo tài khoản Render và nối GitHub.
5. Tự dán các key vào `backend/.env` và phần biến môi trường của Render.

## Giới hạn chấp nhận ở giai đoạn này

- Render miễn phí ngủ sau 15 phút không ai dùng, lần gọi sau chờ khoảng 1 phút ([tài liệu Render](https://render.com/docs/free)).
- Lịch sử chat và bản nháp planner đang nằm trong bộ nhớ, nên mất khi server ngủ. Lịch trình đã lưu thì không mất.
- Hạn mức miễn phí của Gemini mình chưa kiểm tra; script nạp dữ liệu phải chạy theo lô và nghỉ khi bị chặn.
- Tên model lấy từ [trang deprecations của Gemini](https://ai.google.dev/gemini-api/docs/deprecations) ngày 2026-12-17.

## Cách kiểm tra

1. Test tự động: không có token thì bị từ chối; không đọc được lịch trình của người khác; đổi loại địa điểm từ OSM đúng.
2. "Quán cafe gần Cầu Rồng" trả về địa điểm kèm khoảng cách.
3. Gửi một ảnh bãi biển thì ra địa điểm liên quan.
4. Đăng nhập Google, tạo lịch trình, tải lại trang vẫn còn.
5. `/health` trên Render báo tốt và bản preview Vercel gọi được.

## Thứ tự làm

1. Schema và nạp dữ liệu OpenStreetMap.
2. Thay Neo4j.
3. Đổi model Gemini, bỏ torch.
4. Vá đăng nhập (backend và frontend).
5. Đưa lên Render, nối Vercel.

Chi tiết SQL, cỡ lô và cấu trúc hàm để người làm tự quyết.
