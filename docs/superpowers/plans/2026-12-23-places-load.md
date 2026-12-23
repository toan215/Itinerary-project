# Kế hoạch nạp địa điểm vào Supabase

> **For agentic workers:** REQUIRED SUB-SKILL: use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task by task.

**Goal:** Đưa địa điểm đã gộp vào project Supabase "LocalMate Project" (`wbskpjbtqfnrxyrfzbki`) để tìm kiếm và gợi ý dùng được, chạy lại được mà không đổi `place_id` đã cấp.

**Architecture:** Một migration thêm `is_published` và bảng `place_sources`. Một script đọc kết quả gộp, mặc định chỉ chạy thử, chỉ ghi khi có `--apply`. Các truy vấn tìm kiếm lọc `is_published`.

**Spec:** `docs/superpowers/specs/2026-12-23-places-data-pipeline-design.md`, mục 3 "Nạp database".

## Hiện trạng (đo ngày 2026-12-23)

- `places_metadata` và `place_text_embeddings` đang trống. Database 19 MB.
- Kết quả gộp: 86.682 địa điểm; 28.109 có phân loại (30.330 bản ghi nguồn); 21.906 đủ điều kiện hiển thị.
- File dữ liệu chỉ có ở `backend/data/places/` của worktree này, không nằm trong git.

## Cần bạn chốt

| | Đề xuất | Cách khác |
|---|---|---|
| Nạp bao nhiêu | 28.109 địa điểm có phân loại (21.906 hiện, 6.203 ẩn) | Cả 86.682 như spec ghi; 58.573 nơi thêm vào là dịch vụ, cửa hàng ngoài phạm vi, không bao giờ hiện |
| Embedding | Làm sau khi nạp xong, thử 100 nơi trước | Làm cùng lúc |
| Bảng `place_facts` | Để đến bước làm giàu | Tạo luôn |

## Global Constraints

- `place_id` đã cấp thì không đổi và không bị xoá. Địa điểm biến mất khỏi nguồn thì `is_published = false`.
- Truy vấn tìm kiếm lọc `is_published`; tra theo `place_id` (lịch trình đã lưu) thì không lọc.
- Bảng mới bật RLS, không cấp quyền cho `anon`, `authenticated`.
- Web hiện "© OpenStreetMap contributors, Overture Maps Foundation". Thêm Foursquare khi có dữ liệu Foursquare.
- Không thêm thư viện mới. Không in chuỗi kết nối hay khoá ra màn hình.
- Lệnh test chạy trong `backend/`: `.venv/Scripts/python -m pytest -q`.

## Review Focus

1. Lần nạp sau gộp hai địa điểm cũ làm một: chỉ một ID được giữ, ID kia bị ẩn chứ không mất.
2. Lần nạp sau tách một địa điểm cũ làm hai: ID cũ về đúng một bên, không cấp trùng.
3. Nguồn lỗi làm số địa điểm tụt hơn nửa: script từ chối ghi.
4. Người dùng gõ tên địa danh trùng tên quán ("Chợ Hàn" cũng là một quán Hàn): ra địa danh.
5. Script chạy dở thì lỗi: database giữ nguyên trạng thái trước đó.

---

### Task 1: Migration

**Files:** Create `supabase/migrations/20261223170000_place_sources.sql`; Modify `backend/db/schema.sql`

- [ ] Viết SQL:

```sql
alter table public.places_metadata add column if not exists is_published boolean not null default true;

create table if not exists public.place_sources (
    source      text not null,
    source_id   text not null,
    place_id    text not null references public.places_metadata (place_id) on delete cascade,
    payload     jsonb not null,
    license     text not null,
    fetched_at  timestamptz not null,
    primary key (source, source_id)
);
create index if not exists place_sources_place_idx on public.place_sources (place_id);
alter table public.place_sources enable row level security;
revoke all on public.place_sources from anon, authenticated;
```

- [ ] Chép cùng nội dung vào `backend/db/schema.sql`. Commit. Chưa áp dụng (xem Task 4).

### Task 2: Script nạp

**Files:** Create `backend/app/places/pipeline/load.py`, `backend/scripts/load_places.py`, `backend/tests/test_pipeline_load.py`

**Interfaces (trong `load.py`, hàm thuần, không đụng database):**
- `assign_ids(places: list[dict], existing: dict[tuple[str, str], str]) -> list[dict]`: nếu một nguồn của địa điểm đã có trong `existing` thì dùng lại `place_id` cũ. Hai địa điểm đòi cùng một ID cũ: bên chung nhiều nguồn hơn được giữ, hoà thì bên đứng trước.
- `to_row(place: dict) -> dict`: các cột của `places_metadata`; `raw_data` gồm `source`, `phone`, `website`, `socials`, `opening_hours`, `description`, `confidence` (bỏ khoá rỗng); `phone` và `website` là phần tử đầu danh sách, vì backend đang đọc hai khoá này.
- `vanished(existing_ids: set[str], new_ids: set[str]) -> set[str]`
- `too_few(new_published: int, old_published: int) -> bool`: đúng khi `new_published * 2 < old_published`.

- [ ] Viết test trước, chạy thấy fail:

```python
def test_old_id_is_kept_when_the_lead_source_changes():
    places = [_place("ovt_b", [["overture", "b"], ["osm", "a"]])]
    assert assign_ids(places, {("osm", "a"): "osm_a"})[0]["place_id"] == "osm_a"

def test_a_split_place_gives_the_old_id_to_one_side_only():
    places = [_place("ovt_b", [["overture", "b"]]), _place("osm_a", [["osm", "a"], ["overture", "c"]])]
    existing = {("overture", "b"): "osm_a", ("osm", "a"): "osm_a", ("overture", "c"): "osm_a"}
    assert [p["place_id"] for p in assign_ids(places, existing)] == ["ovt_b", "osm_a"]

def test_places_gone_from_the_sources_are_reported():
    assert vanished({"osm_a", "osm_b"}, {"osm_b"}) == {"osm_a"}

def test_a_load_that_lost_half_the_places_is_refused():
    assert too_few(10_000, 21_906) and not too_few(21_000, 21_906)

def test_row_carries_what_the_backend_reads():
    row = to_row(_place("osm_a", [["osm", "a"]], phones=["84905000111"], websites=[]))
    assert row["raw_data"]["phone"] == "84905000111" and "website" not in row["raw_data"]
```

- [ ] Viết `load.py`, rồi `load_places.py`:
  - Mặc định chạy thử: đọc `places.jsonl` và `raw/*.jsonl`, lọc địa điểm có `category`, in số sẽ thêm, sửa, ẩn, và tên máy chủ database (không in chuỗi kết nối). Không ghi.
  - `--apply`: kiểm `too_few`, rồi trong **một transaction**: upsert `places_metadata` theo lô 1.000, ẩn các ID trong `vanished`, thay `place_sources`. `payload` là bản ghi thô, `fetched_at` là giờ sửa file thô.
  - `--embed [--limit N]`: chỉ cho địa điểm `is_published`, dùng lại `build_source_text`, `needs_embedding`, `embed_with_retry` và lô 50 từ `import_osm.py`, mỗi lô một transaction.
- [ ] Chạy test, commit.

### Task 3: Backend và web

**Files:** Modify `backend/app/mcp/tools/graph_tool.py`, `backend/app/mcp/tools/text_tool.py`, `frontend/src/components/Map/BaseMap.jsx`; Create `backend/tests/test_published_filter.py`

- [ ] Test (thay `_fetch` / `db.execute` bằng bản giả, kiểm câu SQL):
  - `find_nearby_places`, `get_nearby_by_relationship`, `get_same_category_places`, `_find_by_name`, `retrieve_context_text` có lọc `is_published`.
  - `get_place_details` không lọc theo địa điểm đang xem.
- [ ] Thêm bộ lọc vào đúng các truy vấn trên.
- [ ] `_find_by_name`: ưu tiên điểm tham quan trước, rồi mới đến tên ngắn: `ORDER BY category IN ('Tourist attraction','Historic site','Beach','Museum','Viewpoint','Market') DESC, length(name)`.
- [ ] `retrieve_context_text` đang kéo mọi dòng vượt ngưỡng về rồi sắp trong Python; với 21.906 dòng thì quá nặng. Đổi thành `ORDER BY e.embedding <=> ... LIMIT :candidates` (`candidates = max(limit * 5, 50)`), giữ nguyên phần cộng điểm. Bỏ `DISTINCT ON` vì mỗi nơi chỉ có một dòng `master`; lọc trùng `place_id` trong Python.
- [ ] Thêm dòng ghi nguồn vào `attributionControl` của `BaseMap.jsx` qua `customAttribution`.
- [ ] Chạy test, commit.

### Task 4: Chạy thật (cần bạn đồng ý, từng bước)

- [ ] Đặt `backend/.env` vào worktree này (bạn chép; script cần `DATABASE_URL`).
- [ ] `python scripts/load_places.py` (chạy thử). Đúng khi: tên máy chủ là của project `wbskpjbtqfnrxyrfzbki`, số thêm mới 28.109, ẩn 0.
- [ ] **Cổng 1:** áp dụng migration Task 1.
- [ ] **Cổng 2:** `python scripts/load_places.py --apply`.
- [ ] Kiểm bằng SQL: 28.109 dòng, 21.906 `is_published`, 30.330 dòng `place_sources`; xem dung lượng database và advisor bảo mật.
- [ ] Chạy lại `--apply` lần hai: 0 thêm mới, 0 ẩn (chứng minh ID ổn định).
- [ ] **Cổng 3:** `--embed --limit 100`, đo thời gian và lỗi hạn mức, báo bạn trước khi chạy phần còn lại (439 lô cho 21.906 nơi).

**Hoàn tác:** lần nạp đầu vào bảng trống nên xoá sạch `places_metadata` là về như cũ (kéo theo `place_sources` và embedding). Đây là thao tác xoá, sẽ hỏi bạn trước.

**Thứ tự triển khai:** migration trước, rồi mới triển khai backend mới (code mới đọc cột `is_published`), rồi nạp. Việc triển khai lên Vercel do bạn quyết.

## Rủi ro còn lại

- Dữ liệu vẫn có trùng và một số cặp gộp nhầm. Lần gộp sau sửa được mà ID không đổi.
- Hạn mức Gemini cho 21.906 embedding chưa kiểm chứng; Cổng 3 để đo.
- Dung lượng ước chừng dưới 200 MB kể cả embedding (vector riêng khoảng 67 MB). Chưa kiểm gói Supabase của bạn.
- Món ăn (`cuisine`) của OSM không đi qua bước gộp nên `specialty` sẽ trống.
