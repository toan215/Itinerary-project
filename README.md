# LocalMate Đà Nẵng

Trợ lý du lịch AI cho Đà Nẵng. Ý tưởng sản phẩm: [docs/IDEA.md](docs/IDEA.md).

## Cấu trúc

| Thư mục | Nội dung |
|---|---|
| `backend/` | API FastAPI (Python 3.11): `app/`, `db/`, `tests/`, `scripts/`, `Dockerfile` |
| `frontend/` | Web React + Vite: `src/`, `public/` |
| `docs/` | Tài liệu chung, `docs/backend/`, `docs/frontend/` |

## Chạy backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env   # chỉ lần đầu, khi chưa có .env; rồi điền giá trị thật
uvicorn app.main:app --reload --port 8000
```

Nạp địa điểm (sau khi đã chạy `db/schema.sql`, trong `backend/`):

```powershell
pip install -e ".[dev,pipeline]"
python scripts/collect_places.py
python scripts/merge_places.py
python scripts/load_places.py            # chạy thử, không ghi
python scripts/load_places.py --apply
python scripts/load_places.py --embed --limit 100
```

Swagger UI: http://localhost:8000/docs

## Chạy frontend

```powershell
cd frontend
npm ci
Copy-Item .env.example .env   # chỉ lần đầu, khi chưa có .env
npm run dev
```

Frontend gọi API theo `VITE_API_URL` trong `frontend/.env`. Để trống thì `npm run dev` gọi `http://127.0.0.1:8000`, còn bản build gọi backend trên cùng tên miền.

## Deploy

Frontend và backend chạy chung một project Vercel ([vercel.json](vercel.json)), dữ liệu ở Supabase.
Xem [backend/DEPLOYMENT.md](backend/DEPLOYMENT.md).
