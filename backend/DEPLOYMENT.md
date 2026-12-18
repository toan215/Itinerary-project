# Triển khai LocalMate

Frontend và backend đều chạy trên **Vercel** (hai project riêng), dữ liệu ở **Supabase**.
Không commit khoá hay mật khẩu vào git.

## 1. Supabase

1. Tạo project (gói free), chọn vùng Singapore.
2. Mở **SQL Editor**, dán toàn bộ [db/schema.sql](db/schema.sql) rồi chạy. Chạy lại nhiều lần vẫn an toàn.
3. Lấy các giá trị:
   - **Project Settings > API Keys:** URL, khoá `anon` (hoặc `sb_publishable_…`), khoá `service_role` (hoặc `sb_secret_…`).
   - **Connect > Transaction pooler** (cổng 6543): chuỗi kết nối cho backend trên Vercel.
     Đổi đầu chuỗi thành `postgresql+asyncpg://`. Vercel chỉ có IPv4 nên không dùng được kết nối trực tiếp.
     Khi chạy script trên máy bạn thì dùng **Session pooler** (cổng 5432).

## 2. Khoá Google

- **Gemini API key:** https://aistudio.google.com/apikey
- **OAuth Client ID:** Google Cloud Console > APIs & Services > Credentials > loại **Web application**.
  Thêm vào **Authorized JavaScript origins**: `http://localhost:5173` và địa chỉ Vercel.

## 3. Nạp dữ liệu địa điểm (chạy trên máy bạn)

Điền `backend/.env` theo [.env.example](.env.example), rồi:

```powershell
cd backend
pip install -e .
python scripts/import_osm.py --dry-run
python scripts/import_osm.py
```

Dữ liệu lấy từ OpenStreetMap (khoảng 2.380 địa điểm ở Đà Nẵng). Nếu bị giới hạn lượt gọi Gemini,
chạy lại lệnh cuối: địa điểm đã xử lý sẽ được bỏ qua.

## 4. Backend trên Vercel

1. **Add New > Project**, chọn lại repo này. Đặt **Root Directory** là `backend`.
   Vercel tự nhận FastAPI ở `app/main.py`; [vercel.json](vercel.json) chọn vùng Mumbai (`bom1`),
   cùng vùng với database, và cho mỗi request chạy tối đa 300 giây.
2. Khai các biến môi trường (Production): `APP_ENV=production`, `DATABASE_URL` (cổng 6543),
   `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `GOOGLE_API_KEY`,
   `GOOGLE_CLIENT_ID`, `JWT_SECRET` (chuỗi ngẫu nhiên từ 32 ký tự) và
   `CORS_ORIGINS=https://itinerary-project-sigma.vercel.app,http://localhost:5173`.
3. Deploy, mở `https://<tên-project>.vercel.app/health`, kết quả cần là `"database": "connected"`.

Nếu địa chỉ frontend khác `https://itinerary-project-sigma.vercel.app`, sửa `CORS_ORIGINS`.

## 5. Frontend trên Vercel

Trong project frontend, **Settings > Environment Variables**:

| Biến | Giá trị |
|---|---|
| `VITE_API_URL` | `https://<tên-project-backend>.vercel.app` |
| `VITE_GOOGLE_CLIENT_ID` | OAuth Client ID ở bước 2 |

Kiểm tra **Settings > Environments > Production** đang theo nhánh `main`, rồi deploy lại
(biến `VITE_*` chỉ được nhúng lúc build).

## Giới hạn

- Mỗi request tới backend tối đa 4,5 MB, nên ảnh tải lên bị giới hạn 4 MB.
- Request đầu tiên sau một lúc không dùng sẽ chậm hơn (khởi động lại hàm).
- Supabase free tạm dừng project khi lâu không dùng; vào dashboard bật lại.

## Chạy test lưu trữ

`tests/test_storage.py` cần một Postgres tạm đã chạy `db/schema.sql`, khai qua `TEST_DATABASE_URL`.
Không có biến này thì các test đó được bỏ qua. **Không trỏ vào database thật: test xoá dữ liệu.**
