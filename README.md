# LocalMate Đà Nẵng

Trợ lý du lịch AI cho Đà Nẵng. Ý tưởng sản phẩm: [docs/IDEA.md](docs/IDEA.md).

## Cấu trúc

| Thư mục | Nội dung |
|---|---|
| `backend/` | API FastAPI (Python 3.11): `app/`, `tests/`, `scripts/`, `Dockerfile` |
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

Swagger UI: http://localhost:8000/docs

## Chạy frontend

```powershell
cd frontend
npm ci
Copy-Item .env.example .env   # chỉ lần đầu, khi chưa có .env
npm run dev
```

Frontend gọi API theo `VITE_API_URL` trong `frontend/.env`. Để trống thì dùng API đã deploy trên Hugging Face.

## Deploy

- **Frontend (Vercel):** đặt Root Directory là `frontend`, thêm biến môi trường nếu cần.
- **Backend (Hugging Face Spaces):** `git subtree push --prefix backend hf main`, xem [backend/DEPLOYMENT.md](backend/DEPLOYMENT.md).
