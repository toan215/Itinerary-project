# Triển khai LocalMate

Backend chạy trên **Render** (gói free), dữ liệu ở **Supabase**, frontend trên **Vercel**.
Không commit khoá hay mật khẩu vào git.

## 1. Supabase

1. Tạo project (gói free), chọn vùng Singapore.
2. Mở **SQL Editor**, dán toàn bộ [db/schema.sql](db/schema.sql) rồi chạy. Chạy lại nhiều lần vẫn an toàn.
3. Lấy các giá trị:
   - **Project Settings > API Keys:** URL, khoá `anon` (hoặc `sb_publishable_…`), khoá `service_role` (hoặc `sb_secret_…`).
   - **Connect > Session pooler** (cổng 5432): chuỗi kết nối. Đổi đầu chuỗi thành `postgresql+asyncpg://`.
     Render chỉ có IPv4 nên không dùng được kết nối trực tiếp.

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

## 4. Render

1. Đăng ký Render bằng GitHub.
2. **New > Blueprint**, chọn repo này. Render đọc [render.yaml](../render.yaml) ở thư mục gốc.
3. Điền các biến còn trống. `JWT_SECRET` được Render tự sinh.
4. Đợi build xong, mở `https://<tên-dịch-vụ>.onrender.com/health`, kết quả cần là `"database": "connected"`.

Nếu địa chỉ frontend khác `https://itinerary-project-sigma.vercel.app`, sửa `CORS_ORIGINS`.

## 5. Vercel

Trong **Settings > Environment Variables**:

| Biến | Giá trị |
|---|---|
| `VITE_API_URL` | `https://<tên-dịch-vụ>.onrender.com` |
| `VITE_GOOGLE_CLIENT_ID` | OAuth Client ID ở bước 2 |

Kiểm tra **Settings > Environments > Production** đang theo nhánh `main`, rồi deploy lại
(biến `VITE_*` chỉ được nhúng lúc build).

## Giới hạn của gói miễn phí

- Render ngủ sau 15 phút không có truy cập, lần gọi đầu tiên mất khoảng 1 phút.
- Supabase free tạm dừng project khi lâu không dùng; vào dashboard bật lại.
- Lịch sử chat và bản nháp trong planner nằm trong bộ nhớ, mất khi server khởi động lại.
