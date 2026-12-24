"""Ghi chú 299 mã HNX chuyển sang HOSE, dùng chung cho ảnh Thống kê giữa phiên và cuối phiên."""
GHI_CHU_HNX = False  # chờ chủ kho duyệt câu chữ; đổi thành True thì ảnh trong khoảng ngày dưới đây có thêm một dòng
TU_NGAY = "2026-12-28"
DEN_NGAY = "2027-01-25"  # phiên thứ 20 kể từ 28/12 (nghỉ 01/01); từ 26/01 các mức trung bình không còn phiên cũ
CAU = ("Từ 28/12 HOSE có thêm 299 mã chuyển từ HNX nên thanh khoản, số mã tăng giảm "
       "chưa so ngang với các phiên trước.")


def dong_ghi_chu(day):
    return f'<p class="sub">{CAU}</p>' if GHI_CHU_HNX and TU_NGAY <= day <= DEN_NGAY else ""
