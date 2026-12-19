# SYS-014 · Tra cứu offline ngày 19/12/2026

[Kho công khai](../fixtures/runbooks.vi.json) gồm năm đoạn tự soạn cho mô phỏng. Mã nguồn trong source_ref chỉ sổ tay giả lập của ca trực, kho và lưu trữ. Mã đoạn id tra trực tiếp trong tệp. observed_at là giờ UTC giả định. Không có quy trình hay dữ liệu máy thật.

[CLI](../app/retrieval.py) từ source trên macOS mở duy nhất tên tệp cố định trong thư mục fixture, từ chối liên kết tượng trưng, giới hạn 8192 byte và kiểm SHA-256 trước khi phân tích JSON nghiêm ngặt. Khi cập nhật phải rà độc lập nguồn công khai và nội dung trước khi đổi hash. Hash phát hiện thay đổi, không chứng minh xuất xứ. Không nhập đề, nhãn hoặc test. Nội dung chỉ là chuỗi JSON, không cấp quyền hay thực thi.

So khớp toàn chủ đề sau khi bỏ dấu, chuẩn hóa khoảng trắng và bỏ một số cụm hỏi. Tự rà phát hiện bỏ “bao lâu” chung có thể trả nhầm hướng dẫn bàn giao. Đã giới hạn mẫu thời hạn và thêm ca hồi quy. Chưa hiểu từ đồng nghĩa hoặc suy luận ngữ nghĩa. Hai đoạn khác chữ cùng chủ đề bị coi là mâu thuẫn kể cả khi có thể tương đương. Tuổi tối đa đề xuất riêng cho demo là 30 ngày, tính cả đúng ngưỡng. Nguồn tương lai, mâu thuẫn, quá hạn hoặc không khớp đều báo thiếu căn cứ (exit 0). Đầu vào sai hoặc vượt trần trả mã 2, không cắt ngầm.

Câu hỏi tối đa 256 ký tự in được. JSON kết quả tối đa 2048 byte UTF-8 kể cả xuống dòng. Kiểm riêng khung JSON chứa cả câu hỏi và kết quả với quy ước một byte UTF-8 bằng một token giả. Cửa sổ 2048, dành 256 cho phản hồi giả. [Test](../tests/test_retrieval.py) nhận 1792 + 256, từ chối đầu vào 1793 hoặc phản hồi 257 và thử sát ngưỡng trên khung thật của CLI. Chưa có tokenizer, mẫu chat hay sinh phản hồi thật.

## Chạy lại

    export TMPDIR="$PWD/.local/retrieval/tmp" PYTHONDONTWRITEBYTECODE=1
    mkdir -p "$TMPDIR"
    for v in 11 12 13; do
        py=.local/final/v$v/bin/python
        for q in "Bàn giao ca cần ghi gì?" "luu so truc bao lau" "kiểm kê cáp" "Bàn giao ca bao lâu?"; do
            "$py" -W error -m app.retrieval "$q" --now 2026-12-19T06:00:00Z || exit 1
        done > ".local/retrieval/demo$v.jsonl"
        "$py" -W error -m pytest -q -p no:cacheprovider || exit 1
    done
    cmp .local/retrieval/demo11.jsonl .local/retrieval/demo12.jsonl
    cmp .local/retrieval/demo11.jsonl .local/retrieval/demo13.jsonl

Mã 71a151a đạt 362/362 từ source trên từng CPython 3.11.15, 3.12.13 và 3.13.14, gồm 326 cũ và 36 mới. Hai lần cmp khớp từng byte. Theo thứ tự demo thu được hd-01, mâu thuẫn hd-03/hd-04, quá hạn hd-02 và không khớp. Chưa thử wheel hay đánh giá chất lượng sinh.
