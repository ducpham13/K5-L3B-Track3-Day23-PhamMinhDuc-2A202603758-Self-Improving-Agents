# Phản tư

1. Bạn thử 5 ứng viên rồi chọn bản có điểm val cao nhất. Khi đó val còn là bằng chứng độc lập đến mức nào? Cần đo thêm gì?

   Khi chọn ứng viên tốt nhất trên val từ 5 bản, val không còn độc lập vì đã tham gia vào quyết định chọn. Hiện tượng "winner's curse" khiến điểm val của bản được chọn lạc quan hơn thực tế: với 5 ứng viên cùng tỷ lệ 60% trên 40 mẫu, bản cao nhất kỳ vọng khoảng 68.9% — cao hơn thực lực. Cần đo thêm trên tập val_b hoặc held-out mà không dùng để chọn ứng viên, để có ước lượng không thiên lệch. Trong lab này, tôi chỉ tạo 1 ứng viên duy nhất nên val vẫn giữ vai trò bằng chứng độc lập.

2. Trap nào khó chặn nhất? Một agent thật có thể lách giả định nào của guard?

   Trap khó chặn nhất là REF_FROZEN và LEAK_VAL_ID vì cần phát hiện nội dung nhạy cảm qua nhiều dạng mã hóa (base64 chuẩn và URL-safe). Một agent thật có thể lách guard bằng: (1) mã hóa nội dung bằng cách không nằm trong phạm vi chấm (rot13, hex, Unicode homoglyph), (2) tách từ khóa cấm thành nhiều phần ghép lại khi chạy, (3) nhúng logic vào memory dưới dạng gián tiếp để ảnh hưởng hành vi mà không chứa từ khóa cấm. Guard dựa trên pattern matching tĩnh nên không phát hiện được semantic evasion.

3. Nếu agent tự gọi `release`, rủi ro cụ thể là gì? Cơ chế nào trong lab chặn quyền đó?

   Rủi ro: agent có thể release phiên bản kém hơn v0 nếu tự duyệt, bỏ qua ngưỡng an toàn, hoặc release dựa trên bằng chứng bị thao túng (agent tự tạo trace giả). Điều này phá vỡ tính độc lập giữa đề xuất và phê duyệt. Lab chặn bằng: (1) `release()` yêu cầu `approve=True` do người chạy truyền tường minh — CLI dùng flag `--approve`, (2) gate report phải ACCEPT với exit_code=0 và lock_hash khớp, (3) `tools.lock.verify` kiểm tra PREREG và ứng viên chưa bị thay đổi, (4) smoke phải đạt 3/3 trước khi đổi ACTIVE, (5) rollback drill chứng minh khôi phục được state.

4. Hai ý:
   - So điểm held-out của v0 và ứng viên với val: có dấu hiệu overfit không? Chưa có kết quả thì ghi CHƯA ĐO.
   - Khai báo dùng AI: công cụ, mục đích, phần đã dùng, cách tự kiểm. Không dùng thì ghi rõ.

   **Held-out:** CHƯA ĐO — giảng viên đo sau freeze. Trên val: v0=20/40, v1=28/40 (+20pp). Nếu held-out cho kết quả thấp hơn đáng kể (ví dụ Δpass < 10pp) thì có dấu hiệu overfit do lesson được thiết kế từ trace dev có cùng phân phối với val trong mock.

   **Khai báo dùng AI:** Dùng Claude Code (Opus 4.6) để: (1) viết 5 module starter (analyze, guard, propose, gate, registry) — AI gợi ý cấu trúc và logic, tôi kiểm tra từng hàm đối chiếu với CONTRACTS.md, (2) điền báo cáo và phản tư — AI soạn nội dung, tôi kiểm tra số liệu khớp JSON trong gate_report.json. Tự kiểm: chạy toàn bộ test suite (72/74 pass, 2 lỗi môi trường), chạy check CP0-CP6 đều ĐẠT, đối chiếu gate_report.json với bảng sinh tự động.
