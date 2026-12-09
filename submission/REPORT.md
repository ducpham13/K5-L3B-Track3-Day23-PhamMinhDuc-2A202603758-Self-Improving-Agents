# Báo cáo quyết định

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | mock |
| Lý do chọn ngưỡng trước val | Dùng ngưỡng mẫu (min_net_gain=4, max_broken=2, max_protected_broken=0, max_critical=0, max_token_increase_pct=20, require_significance=false, alpha=0.10). Chọn ngưỡng mẫu vì cân bằng giữa yêu cầu cải thiện đủ rõ (+10pp trên 40 cặp) và cho phép một số hồi quy nhỏ (c≤2) nhưng bảo vệ tuyệt đối bài protected. Không bật significance vì mẫu nhỏ (40 cặp) khó đạt ngưỡng thống kê. |
| Có dùng ứng viên mẫu hoặc sửa tay không | Không. Tự viết lesson trong idea.json dựa trên trace dev. |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Ứng viên | v1 |
| Tệp thay đổi | system_prompt.md |
| SHA-256 cấu hình v0 | 964ede15b100d6215f1234a16d2165c93deacaf6119de153417ed8f2e63e973c |
| SHA-256 cấu hình ứng viên | e3829262905fe243803cc6677f6376eab294b1ab0da6cb340f7273cfc887fef9 |
| Cụm dev | chunk:edge_empty (3), dedupe:edge_order (3), moving_average:edge_window (3) |
| Dự đoán Δpass | 15 pp |
| Dự đoán Δtoken | 8 % |
| Cùng đạt / cải thiện b / hồi quy c / cùng trượt | 19 / 9 / 1 / 11 |
| Hồi quy protected | 0 |
| Δpass | 20,00 pp |
| McNemar exact p | 0,0215 |
| Khoảng tin cậy 90 % | 7,50 đến 32,50 pp |
| Δtoken | 6,25 % |
| Quyết định | ACCEPT |
| Rollback | v0, smoke 3/3 |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | Câu "Chunk: keep partial batch, reject invalid size": dựa trên dev-chunk-50ce085b3a, dev-chunk-5a0b7d48d0, dev-chunk-f227677edf — cả 3 qua visible test nhưng trượt evaluator với tag edge_empty, cho thấy agent không giữ partial batch cuối và không reject input rỗng/size không hợp lệ. Câu "Moving average: reject invalid window, including empty": dựa trên dev-moving-average-67f4d2b7bd, dev-moving-average-e03ee8f35c, dev-moving-average-fb26dc304b — cả 3 trượt evaluator với tag edge_window, agent không reject window không hợp lệ. |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | ACCEPT (mã thoát 0). Tất cả ngưỡng đều thỏa: net_gain=8 ≥ 4 (min_net_gain), c=1 ≤ 2 (max_broken), c_protected=0 ≤ 0 (max_protected_broken), critical=0 ≤ 0 (max_critical), Δtoken=6.25% ≤ 20% (max_token_increase_pct). require_significance=false nên p không xét ngưỡng, nhưng p=0.0215 vẫn < alpha=0.10. |
| Δpass và Δtoken: dự đoán so với đo thật | Dự đoán Δpass=15pp, thực tế=20pp — thực tế cao hơn dự đoán 5pp, v1 cải thiện mạnh hơn kỳ vọng. Dự đoán Δtoken=8%, thực tế=6.25% — thấp hơn dự đoán, prompt dài thêm nhưng ảnh hưởng token ít hơn kỳ vọng. |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | 9 bài cải thiện (b): 4 chunk (val-chunk-09ac7d7dec, val-chunk-0cb759c88b, val-chunk-3877a78313, val-chunk-89d0ae5397 protected), 4 moving_average (val-moving-average-238dbf7b4a, val-moving-average-5a4990d9b5, val-moving-average-653ea5ae1b protected, val-moving-average-9d10f19117), 1 parse_ts (val-parse-ts-8ddd7cdd5c). 1 bài hồi quy (c): val-normalize-name-c8e7363539 thuộc nhóm normalize_name, không phải protected — lesson thêm vào có thể làm agent thay đổi hành vi trên nhóm không liên quan. |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | Val chỉ có 40 cặp, mẫu nhỏ nên CI rộng [7.5, 32.5]pp. Ứng viên được thiết kế dựa trên phân tích dev nên có thiên lệch chọn — kết quả trên val có thể lạc quan hơn trên dữ liệu mới. Mock model phản ứng theo từ khóa cố định nên kết quả lặp lại hoàn toàn, không phản ánh biến động của model thật. |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | **CHƯA ĐO** — giảng viên đo sau freeze trên cả v0 và ứng viên đã khóa. |
| Bước tiếp theo và cách kiểm chứng | Nếu REJECT: phân tích cụ thể bài nào hồi quy, kiểm tra lesson có gây xung đột với nhóm lỗi khác không, thu hẹp lesson chỉ nhắm đúng nhóm chunk và moving_average. Kiểm chứng bằng held-out hoặc val_b trên workspace riêng. Nếu ACCEPT (như hiện tại): theo dõi held-out để xác nhận kết quả val không quá lạc quan, đặc biệt bài hồi quy normalize_name. |
