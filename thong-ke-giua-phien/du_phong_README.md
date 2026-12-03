# Ảnh HOSE khi MCP VCBS mất kết nối

Chạy bộ lấy số bằng Python 3.12 hoặc 3.13. `du_phong.py` chỉ dùng thư viện chuẩn. Hai mẫu dùng chung bộ lấy số và phần dựng ảnh rút gọn. Playwright, trình duyệt Chromium và Pillow là các phụ thuộc sẵn có của bước dựng PNG.

## Chạy từ gốc kho zalo-images

```sh
PY=$(command -v python3.13 || command -v python3.12)
export PYTHONIOENCODING=utf-8
ISO=$(TZ=Asia/Ho_Chi_Minh date +%F)
"$PY" thong-ke-giua-phien/du_phong.py "$ISO" --phien giua --thu &&
  "$PY" thong-ke-giua-phien/build.py --du-phong "$ISO" --thu
"$PY" thong-ke-giua-phien/du_phong.py "$ISO" --phien cuoi --thu &&
  "$PY" thong-ke-cuoi-phien/build.py --du-phong "$ISO" --thu
```

Trên Windows, dùng `$env:PYTHONIOENCODING='utf-8'` và thay `"$PY"` bằng `python`. Để kiểm tra lại ngày 03/12, đặt ISO thành `2026-12-03`. Với `--thu`, cả JSON, HTML và PNG nằm trong `thong-ke-{giua,cuoi}-phien/_du-phong-thu/ISO/`. Khi bỏ `--thu` ở **cả hai** lệnh, đích là thư mục ngày thật. Nếu đích thật đã có JSON khác, bước lấy số dừng và giữ file đó. Lịch sử khối lượng sáng chỉ do luồng VCBS đầy đủ cập nhật.

Lệnh lấy số in đường dẫn, nguồn, các trường có dữ liệu, số mốc trống và nguyên nhân lỗi API nếu có. Mã 0 cho phép dựng bản rút gọn. Mã 4 báo chưa đủ chỉ số đúng ngày, sai giờ, dữ liệu mâu thuẫn, lỗi mạng hoặc không ghi được file. Chỉ chuyển sang bước dựng sau mã 0 của **lần chạy hiện tại**. `build.py ISO` vẫn là lệnh dựng mẫu đầy đủ. Cờ `--du-phong` chọn bộ kiểm tra và phần trình bày riêng, dùng lại CSS, phông, logo và hàm chụp/nén của mẫu.

## Nguồn và ánh xạ

Tất cả thời điểm dùng UTC+7. Các yêu cầu HTTPS GET không cần khóa hoặc cookie. Dữ liệu trong một báo cáo có thể có hai mốc thời gian, giờ chốt giao dịch và giờ nguồn công bố bản ghi.

| Endpoint của VNDirect | Tham số chính |
|---|---|
| [DChart history](https://dchart-api.vndirect.com.vn/dchart/history) | `resolution=1`, `symbol=VNINDEX`, `VN30` hoặc mã hợp đồng cụ thể, `from` và `to` tính bằng giây Unix. Dùng thêm `resolution=D` cho VNINDEX khi cần xác nhận phiên tham chiếu qua kỳ nghỉ hoặc Finfo thiếu bản ghi. |
| [vnmarket_prices](https://api-finfo.vndirect.com.vn/v4/vnmarket_prices) | `q=code:VNINDEX~date:lte:ISO`, `sort=date:desc`, `size=2` |
| [stock_prices](https://api-finfo.vndirect.com.vn/v4/stock_prices) | `q=code:<các mã universe>~date:ISO` |
| [stock_intraday_latest](https://api-finfo.vndirect.com.vn/v4/stock_intraday_latest) | `q=code:<mã>`, `sort=time`, các trang 5.000 lệnh. Dùng khi bản ghi giá cổ phiếu mang giờ khác phiên sáng |

| Trường JSON | Nguồn, đơn vị và điều kiện |
|---|---|
| `date, time, asof, source` | Ngày yêu cầu được kiểm tra bằng ngày của nến. `time` là 11:30 hoặc 15:00. `asof` là giờ của snapshot HOSE được dùng, nếu thiếu thì dùng giờ nến cuối thật. `source` là VNDirect. `phien, provisional` kiểm soát nhãn và đường dựng. |
| `index.value, index.ref` | Close nến cuối buổi. Cuối phiên cần bản ghi ngày VNINDEX sau 15:00 có cùng close với nến 14:45. Tham chiếu lấy từ close phiên liền trước hoặc `close − change` của bản ghi đúng ngày. Khi cả hai có số thì kiểm tra chéo. |
| `index.high, index.low, index.low_time` | Ưu tiên high/low của bản ghi đúng buổi khớp close. Nếu thiếu snapshot và nến phủ đủ thời gian khớp liên tục, dùng max(high), min(low) của nến. `low_time` là phút có **close** thấp nhất, lấy lần đầu nếu bằng nhau. Có lỗ hổng thì để trống trường phụ thuộc độ phủ. |
| `series` | Close của nến 1 phút có nhãn 09:15, 09:20… 11:25 và các mốc 5 phút buổi chiều đến 14:45. Giá chốt sáng lấy nến 11:30 hoặc nến 11:29 bao phủ phút cuối. Ghi mốc chốt là 11:30, giữ giờ nến thật khi dùng nó cho `asof`. Bỏ nghỉ trưa. Biểu đồ ngắt nét ở mốc thiếu. |
| `liq.curr, liq.put_through, morning_volume` | `vnmarket_prices.nmValue / 1e9`, `ptValue / 1e9`, `accumulatedVol` (gồm thỏa thuận). Chỉ lấy snapshot cùng ngày, đúng buổi, có close khớp nến cuối. Giữa phiên chỉ điền `curr[30]`; cuối phiên chỉ điền `curr[54]`. Mọi mốc chưa quan sát là `null`. |
| `liq.prev, liq.total.curr, liq.total.prev` | Khi đóng cửa, `prev[54]` lấy `nmValue / 1e9` phiên trước. Tổng giao dịch lấy `accumulatedVal / 1e9` của bản ghi sau 15:00 tương ứng. Thiếu bản ghi đối chiếu sáng thì `prev` sáng trống. |
| `liq.week1, week2, month` và các mốc TB trong `liq.total` | Thiếu chuỗi giá trị khớp cùng giờ của toàn HOSE và tập phiên bình quân theo quy ước VCBS. Giữ các mốc trống trong cấu trúc 31/55 phần tử. |
| `contrib.up/down, industries, lagging` | Danh sách rỗng. Chưa có số chia chỉ số, bộ trọng số đúng hiệu lực và phân ngành tương ứng để tính điểm đóng góp. |
| `foreign.net, buy, sell` | Thiếu tập khớp lệnh riêng của nhà đầu tư nước ngoài toàn HOSE đúng giờ. Giá trị ròng để `null`, các xếp hạng để `[]`. |
| `deriv.name, price, ref, vn30` | Tên/mã theo `vn30f_code(ngày)` của mẫu. Giá hợp đồng và VN30 dùng close nến đúng mốc theo từng mã. Chưa có giá tham chiếu thanh toán của hợp đồng, `ref` để trống. |
| `breadth.up/down/flat` | Để trống. Độ rộng của rổ VNINDEX do VNDirect công bố và tập chứng khoán HOSE trong mẫu VCBS có phạm vi khác nhau. |
| `pct.<mã>` | `100 × (giá khớp − basicPrice) / basicPrice`, với `basicPrice` đúng mã và ngày. Dùng close của `stock_prices` khi timestamp thuộc buổi cần lấy. Nếu chạy lại buổi sáng, chọn lệnh cuối trước 11:31 từ `stock_intraday_latest`, phân thứ tự bằng thời gian và khối lượng tích lũy. Thiếu giao dịch hoặc tham chiếu thì ô hiển thị dấu gạch. |

Các phép tính dùng giá chưa điều chỉnh, cùng đơn vị giữa giá khớp và giá tham chiếu. Mẫu VCBS có thể dùng ảnh chụp đúng giây, còn DChart lấy close của phút mang nhãn đó. Vì vậy có thể có sai lệch ở các mốc giữa buổi. Chuỗi lệnh `latest` có thể chỉ giữ ngày giao dịch mới nhất. `vnmarket_prices` có thể chưa có bản ghi hôm nay lúc nghỉ trưa hoặc lúc 15:05.

Đối chiếu dữ liệu lưu ngày 02/12/2026 cho thấy bình quân giá trị khớp của 5 phiên VNDirect liền trước là 9.699 tỷ đồng sau làm tròn, trong khi `liq.week1[54]` trong mẫu VCBS là 10.013 tỷ. Chênh lệch này là lý do để trống đường bình quân khi chưa xác nhận được tập phiên và phương pháp.

## Đoạn chèn vào prompt routine

> Nếu bước gọi MCPVcbs lỗi do connector từ chối, hết đăng nhập hoặc timeout, thay bước 4–5 bằng đường dự phòng sau. Trong đúng thư mục mẫu của routine, đặt `PY=$(command -v python3.13 || command -v python3.12)`, `ISO=$(TZ=Asia/Ho_Chi_Minh date +%F)` và `export PYTHONIOENCODING=utf-8`. Nếu thư mục hiện tại là `thong-ke-giua-phien` thì chạy `"$PY" du_phong.py "$ISO" --phien giua`. Nếu là `thong-ke-cuoi-phien` thì chạy `"$PY" ../thong-ke-giua-phien/du_phong.py "$ISO" --phien cuoi`. Khi mã thoát bằng 0, dùng `"$PY" build.py --du-phong "$ISO"` ở bước 6 rồi kiểm ảnh và phông như bước 7. Nếu bước lấy số hoặc dựng ảnh lỗi, dừng và ghi nguyên nhân, kể cả khi thư mục còn ảnh cũ. Cuối phiên chỉ tiếp tục khi `provisional=false`. Khi soạn lời bình, ghi nguồn VNDirect, chỉ dùng trường có số. Nếu thiếu thanh khoản, khối ngoại hoặc ngành thì bỏ nhận xét tương ứng, có thể bình luận diễn biến chỉ số từ chuỗi quan sát được. Giữ các bước kiểm tra và gửi của routine. Khi commit đầu ra, chỉ thêm các file thực sự được dựng trong thư mục ngày.

## Rủi ro vận hành

Endpoint, trường JSON, thời gian lưu nến và độ trễ cập nhật có thể thay đổi. Script dùng HTTPS thường, giữ kiểm tra chứng chỉ và báo lỗi khi nguồn từ chối. Chưa xác minh được quyền tái phân phối dữ liệu của VNDirect cho kho công khai và Zalo. Cần đối chiếu điều khoản áp dụng trước khi bật đường dự phòng trong routine phát hành.
