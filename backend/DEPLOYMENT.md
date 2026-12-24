# Triển khai LocalMate

Frontend và backend chạy chung **một project Vercel**, dữ liệu ở **Supabase**.
Không commit khoá hay mật khẩu vào git.

## 1. Supabase

1. Tạo project (gói free), chọn vùng Mumbai (`ap-south-1`); nếu chọn vùng khác, sửa `regions` trong `vercel.json`.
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

Cần migration `supabase/migrations/20261223150833_place_sources.sql` đã được áp dụng. Điền
`backend/.env` theo [.env.example](.env.example), rồi:

```powershell
cd backend
pip install -e ".[pipeline]"
python scripts/collect_places.py
python scripts/merge_places.py
python scripts/load_places.py
python scripts/load_places.py --apply
python scripts/load_places.py --embed --limit 100
```

Lệnh `load_places.py` không có `--apply` chỉ in số sẽ thay đổi, không ghi. Nếu bị giới hạn lượt gọi
Gemini, chạy lại lệnh `--embed`: địa điểm đã xử lý sẽ được bỏ qua. Không chạy `import_osm.py` sau
khi đã nạp bằng `load_places.py`: nó tạo bản trùng.

## 4. Deploy lên Vercel

Một project Vercel chạy cả hai phần trên cùng một tên miền ([Vercel Services](https://vercel.com/docs/services),
đang ở giai đoạn beta). [vercel.json](../vercel.json) ở gốc repo khai báo:

- `/api/…` và `/health` vào backend (FastAPI), mọi đường dẫn khác vào frontend (Vite).
- Vùng Mumbai (`bom1`), cùng vùng với database; mỗi request tới backend chạy tối đa 300 giây.

Làm theo đúng thứ tự:

1. Trong project Vercel: **Settings > Build and Deployment > Root Directory**, xoá `frontend`
   để trống (gốc repo). Bản đang chạy không đổi cho tới lần build sau.
2. **Settings > Environment Variables**, chọn cả Production và Preview:

   | Biến | Giá trị |
   |---|---|
   | `APP_ENV` | `production` |
   | `DATABASE_URL` | chuỗi Transaction pooler (cổng 6543) |
   | `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` | ở bước 1 |
   | `GOOGLE_API_KEY` | ở bước 2 |
   | `OPENROUTER_API_KEY` | khoá của openrouter.ai, dùng khi Gemini lỗi hoặc chậm (không bắt buộc) |
   | `GOOGLE_CLIENT_ID`, `VITE_GOOGLE_CLIENT_ID` | OAuth Client ID (cùng một giá trị) |
   | `JWT_SECRET` | chuỗi ngẫu nhiên từ 32 ký tự |
   | `VITE_MAPBOX_TOKEN` | token công khai của Mapbox, giới hạn theo địa chỉ web; thiếu thì không hiện bản đồ |

   Không đặt `VITE_API_URL`: frontend tự gọi backend trên cùng tên miền.
   Cũng không cần `CORS_ORIGINS`.
3. Push một nhánh khác `main` để Vercel tạo bản **Preview**, rồi kiểm tra:
   `/health` trả `"database": "connected"`, mở thẳng một trang con vẫn hiện app, đăng nhập và chat được.
4. Đạt rồi mới đưa vào `main`.

Nếu bản mới hỏng: **Deployments**, chọn bản cũ, **Instant Rollback**, rồi đặt lại Root Directory là `frontend`.

Đăng nhập Google trên Preview chỉ chạy khi địa chỉ Preview có trong **Authorized JavaScript origins**.

## Giới hạn

- Mỗi request tới backend tối đa 4,5 MB, nên ảnh tải lên bị giới hạn 4 MB.
- Request đầu tiên sau một lúc không dùng sẽ chậm hơn (khởi động lại hàm).
- Supabase free tạm dừng project khi lâu không dùng; vào dashboard bật lại.

## Chạy test lưu trữ

`tests/test_storage.py` cần một Postgres tạm đã chạy `db/schema.sql`, khai qua `TEST_DATABASE_URL`.
Không có biến này thì các test đó được bỏ qua. **Không trỏ vào database thật: test xoá dữ liệu.**
