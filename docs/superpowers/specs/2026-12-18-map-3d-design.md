# Thiết kế: bản đồ 3D miễn phí, chạy mượt

Ngày: 2026-12-18. Trạng thái: **chờ duyệt**.

## Cập nhật 2026-12-22: chuyển sang Mapbox Standard

Sau khi chạy thử cả hai, chọn Mapbox Standard vì nhiều nhà 3D và đẹp hơn. Quyết định này thay cho các phần bên dưới nói về MapLibre, OpenFreeMap, Mapterhorn, "miễn phí" và "không thêm dịch vụ trả phí".

- Cần `VITE_MAPBOX_TOKEN` (public token) ở `frontend/.env` và trên Vercel. Mapbox tính tiền theo lượt mở bản đồ.
- Đo trên cùng máy khi xoay 3D: Mapbox khoảng 67 FPS, MapLibre khoảng 145 FPS. Vẫn đạt mức từ 50 FPS. Chưa đo trên điện thoại.
- Đà Nẵng không có mô hình 3D địa danh.
- Bản MapLibre còn trong lịch sử git (commit `7194e0b`).

## Mục đích

Bản đồ nhìn được 3D để gây ấn tượng khi khách xem lịch trình và khi demo, không tốn phí và không giật.

**Xong khi:**
- Hai màn hình bản đồ (bản đồ AI và lịch trình) xoay, nghiêng được, nhà nổi khối.
- Lịch trình trên 5 điểm vẫn vẽ được đường; bấm tối ưu không còn ra 0 km.
- Trên máy của bạn đạt từ 50 FPS khi xoay bản đồ, đo bằng trình duyệt thường.

## Phạm vi

**Làm:** đổi Leaflet sang MapLibre, địa hình núi, nút chuyển 2D/3D, nút bay qua từng điểm, sửa vẽ đường và tối ưu tuyến.

**Chưa làm:** mô hình 3D địa danh (Cầu Rồng, Cầu Vàng), đổi dịch vụ chỉ đường, đổi giao diện ngoài bản đồ, sửa giá và thời gian Grab đang ghi cứng.

**Không được:** thêm dịch vụ trả phí; chèn tên địa điểm vào bản đồ dưới dạng HTML thô.

## Các hướng đã cân nhắc

| Hướng | Đánh đổi |
|---|---|
| **A. MapLibre + OpenFreeMap + Mapterhorn (đã chọn)** | Miễn phí, dùng thương mại được, không cần khoá. Không cam kết uptime. |
| B. A + mô hình địa danh | Ấn tượng hơn, tốn công và phải kiểm tra bản quyền. Làm sau được. |
| C. Mapbox Standard | Đẹp sẵn, nhưng tính tiền sau 50.000 lượt tải/tháng. |
| Google 3D ảnh thật | Loại: Google ghi Việt Nam chưa có Maps 3D. |

## Cách làm

- **Thư viện:** `maplibre-gl` 6.x và `@vis.gl/react-maplibre` 8.1.3. Vite cần khai báo worker (`setWorkerUrl` với `maplibre-gl-worker.mjs?worker&url`). Gỡ `leaflet`, `react-leaflet`.
- **Nền:** style `liberty` của OpenFreeMap (đã có sẵn lớp nhà 3D).
- **Một component nền dùng chung** cho cả hai màn hình: style, địa hình, nút 2D/3D, xử lý khi máy không chạy được WebGL2 (hiện thông báo, app không sập).
- **Marker** viết bằng React, giữ kiểu dáng hiện tại.
- **Đường đi:** vẽ bằng lớp line của bản đồ. Chia request GraphHopper thành từng đoạn tối đa 5 điểm, nối điểm cuối đoạn trước với đầu đoạn sau.
- **Tối ưu tuyến:** thay xáo ngẫu nhiên bằng nearest-neighbor + 2-opt chạy ngay trên máy khách, giữ cố định điểm đầu (giống backend). Không gọi API. Khoảng cách là đường chim bay.
- **Lấy toạ độ điểm dừng** dùng một hàm duy nhất, để điểm nào hiện trên bản đồ thì cũng có trong đường đi.
- **Bay qua từng điểm:** một nút chạy và dừng.
- Bỏ `RouteDebugger`.

## Hiệu năng

Số đo trên máy của bạn (RTX 3060, Chromium, màn 100 Hz), xoay và trượt bản đồ liên tục:

| Cấu hình | FPS |
|---|---|
| Vector 2D phẳng | 96 |
| 3D nhà nổi khối | 87 |
| 3D + địa hình + đổ bóng | 88 |
| 3D + địa hình + 30 marker nặng hiệu ứng | 88 |

Nghĩa là trên máy này 3D không lag nếu cấu hình đúng. Khung trình duyệt trong ứng dụng Claude thì bị hãm (vector 2D phẳng chỉ 35 FPS, có lúc 1 FPS), không dùng để đánh giá. Máy yếu và điện thoại **chưa đo**.

Quy tắc bắt buộc:

1. Nguồn địa hình khai `maxzoom: 12`, `encoding: terrarium`, `tileSize: 512`. Thiếu `maxzoom` sẽ có hàng trăm request 404.
2. Giới hạn `pixelRatio` tối đa 1,5 và độ nghiêng tối đa 65°.
3. Địa hình chỉ bật khi ở chế độ 3D.
4. Marker không dùng `backdrop-blur` và bóng đổ lớn.
5. Thư viện bản đồ chỉ tải khi mở trang có bản đồ.
6. Máy yếu: nếu FPS dưới 25 liên tục vài giây thì tự chuyển 2D và nhớ lựa chọn.
7. Người bật "giảm chuyển động" thì không tự bay camera.

## Người làm tự quyết

Tên file và component, kiểu nút, tốc độ camera.

## Rủi ro

- OpenFreeMap và Mapterhorn là dịch vụ miễn phí, không cam kết uptime.
- Mapterhorn cho dùng thương mại theo giấy phép của từng nguồn dữ liệu; cần ghi nguồn trên bản đồ.
- GraphHopper gói miễn phí chỉ cho phi thương mại (đã vậy từ trước).
- Dữ liệu chiều cao nhà ở Đà Nẵng rất thiếu (khoảng 400 trong 54.000 toà có số tầng).
