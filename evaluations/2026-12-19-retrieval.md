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

## Rà độ phù hợp tại 12e12ce

Tại c772ae6, hai câu đầu bên dưới lần lượt trả hd-01 và không khớp. Đối chiếu trực tiếp năm đoạn công khai, giữ nguyên fixture và hash. Quy tắc mới chuẩn hóa dấu, chữ hoa và khoảng trắng rồi khớp toàn câu theo từng chủ đề. Các cụm hỏi về ghi chép, liệt kê và nội dung có thể đổi vị trí theo mẫu. Câu ghép có phần ngoài mẫu bị từ chối. Không có tìm kiếm gần đúng, vẫn có thể bỏ sót cách diễn đạt khác hoặc nhầm từ đồng âm khi bỏ dấu.

- hd-01 nêu hai mục cần ghi là giờ nhận ca và việc còn mở. Không xác định giờ thực tế, thời lượng, người phụ trách hay mật khẩu.
- hd-05 nêu mã tủ và số cổng ở hai đầu. Không có căn cứ cho thời hạn dán nhãn.
- hd-02 khớp câu hỏi đối chiếu mã với sơ đồ tủ. Test tại 02/10 chấp nhận, tại mốc demo tháng 12 nguồn quá hạn.
- hd-03 và hd-04 cùng nói về thời hạn nhưng khác nhau 30 và 60 ngày. Không chọn một trong hai. Tự rà thấy mẫu cũ bỏ chữ “cách” ở câu hỏi cách lưu sổ. Nay cả cách lưu và nơi lưu đều không khớp.

Chạy từ source với vòng lặp ở trên, thay thư mục đầu ra bằng .local/review014 và danh sách câu hỏi bằng dòng sau.

    for q in 'Bàn giao ca cần ghi gì?' 'Bàn giao ca gồm những nội dung nào?' 'Ban giao ca gom nhung noi dung nao?' 'Dán nhãn đầu dây bằng gì?' 'Kiểm kê cáp cần đối chiếu gì?' 'So truc can luu may ngay?' 'Lưu sổ trực ở đâu?' 'Bàn giao ca bao lâu?'; do

Ba câu đầu đều trả hd-01, câu thứ tư trả hd-05. Bốn câu cuối đều thiếu căn cứ, lần lượt do quá hạn, mâu thuẫn và hai lần không khớp. Hai lần cmp khớp từng byte. Với -W error, 393/393 test đạt trên từng CPython 3.11.15, 3.12.13 và 3.13.14, tăng 31 ca. Đây là hồi quy truy xuất công khai, chưa đo khả năng khái quát hoặc chất lượng sinh.
