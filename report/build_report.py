"""Sinh báo cáo Word (.docx) môn Học máy nâng cao từ kết quả thí nghiệm thật.

  python report/build_report.py                 # đọc runs/rtr, ghi report/BaoCao_HocMayNangCao_NCF.docx
  python report/build_report.py --run runs/rtr --out report/BaoCao.docx

Mọi bảng số liệu đọc từ: runs/rtr/data_stats.json, tuned.json, tuning.csv, summary.csv,
results.csv và runs/rtr/figures/*.png. Chạy lại sau mỗi lần chạy thí nghiệm để báo cáo
luôn khớp số liệu. Mở file trong Word, nếu được hỏi cập nhật mục lục thì chọn Yes.
"""
import argparse
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from docx import Document  # noqa: E402
from docx.enum.section import WD_SECTION  # noqa: E402
from docx.enum.table import WD_TABLE_ALIGNMENT  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK  # noqa: E402
from docx.oxml import OxmlElement  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402
from docx.shared import Cm, Pt, RGBColor  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = "Times New Roman"
NAMES = {"pop": "Popularity", "gmf": "GMF", "mlp": "MLP", "mlp_f": "MLP + đặc trưng",
         "neumf": "NeuMF", "neumf_pre": "NeuMF (pre-train)", "neumf_f": "NeuMF + đặc trưng"}


# ====================================================================== tiện ích định dạng

def set_font(run_or_style, size=None, bold=None, italic=None, color=None):
    f = run_or_style.font
    f.name = FONT
    rpr = run_or_style.element.get_or_add_rPr() if hasattr(run_or_style.element, "get_or_add_rPr") \
        else run_or_style.element.rPr
    if rpr is not None:
        fonts = rpr.find(qn("w:rFonts"))
        if fonts is None:
            fonts = OxmlElement("w:rFonts")
            rpr.append(fonts)
        for k in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            fonts.set(qn(k), FONT)
        for k in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            if fonts.get(qn(k)) is not None:
                del fonts.attrib[qn(k)]
    if size:
        f.size = Pt(size)
    if bold is not None:
        f.bold = bold
    if italic is not None:
        f.italic = italic
    if color is not None:
        f.color.rgb = color


def setup(doc):
    s = doc.sections[0]
    s.page_width, s.page_height = Cm(21), Cm(29.7)
    s.top_margin, s.bottom_margin, s.left_margin, s.right_margin = Cm(2), Cm(2), Cm(3), Cm(2)
    normal = doc.styles["Normal"]
    set_font(normal, 13)
    normal.paragraph_format.line_spacing = 1.3
    normal.paragraph_format.space_after = Pt(6)
    for name, size, before in (("Heading 1", 16, 18), ("Heading 2", 14, 12), ("Heading 3", 13, 8)):
        st = doc.styles[name]
        set_font(st, size, bold=True, italic=False, color=RGBColor(0, 0, 0))
        st.paragraph_format.space_before = Pt(before)
        st.paragraph_format.space_after = Pt(6)
        st.paragraph_format.keep_with_next = True
    for name in ("List Bullet", "List Number", "Caption"):
        set_font(doc.styles[name], 13 if name != "Caption" else 12)
    # Word tự hỏi cập nhật mục lục khi mở file
    upd = OxmlElement("w:updateFields")
    upd.set(qn("w:val"), "true")
    doc.settings.element.append(upd)


def para(doc, text="", align=None, bold=False, italic=False, size=None, indent=True, space_after=None):
    p = doc.add_paragraph()
    if align == "center":
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif align != "left":
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    if indent and align not in ("center",):
        p.paragraph_format.first_line_indent = Cm(1)
    if space_after is not None:
        p.paragraph_format.space_after = Pt(space_after)
    add_rich(p, text, bold, italic, size)
    return p


def add_rich(p, text, bold=False, italic=False, size=None):
    """**đậm** trong chuỗi được in đậm."""
    parts = text.split("**")
    for k, part in enumerate(parts):
        if part:
            r = p.add_run(part)
            set_font(r, size, bold=bold or k % 2 == 1, italic=italic)


def bullets(doc, items, style="List Bullet"):
    for it in items:
        p = doc.add_paragraph(style=style)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        add_rich(p, it)


def equation(doc, text, label=None):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(text)
    set_font(r, 13, italic=True)
    if label:
        r = p.add_run(f"      ({label})")
        set_font(r, 13)


def shade(cell, fill):
    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcpr.append(shd)


def table(doc, header, rows, widths=None, caption=None, size=11, bold_rows=()):
    if caption:
        cap = doc.add_paragraph()
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap.paragraph_format.keep_with_next = True
        r = cap.add_run(caption)
        set_font(r, 12, bold=True)
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(header):
        c = t.rows[0].cells[i]
        c.text = ""
        r = c.paragraphs[0].add_run(str(h))
        set_font(r, size, bold=True)
        c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        shade(c, "D9E2F3")
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            p.paragraph_format.first_line_indent = Cm(0)
            add_rich(p, str(v), bold=ri in bold_rows, size=size)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.1
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def figure(doc, path, caption, width=16):
    if not os.path.exists(path):
        para(doc, f"[Chưa có hình: {os.path.relpath(path, ROOT)} - chạy thí nghiệm rồi sinh lại báo cáo]",
             align="center", italic=True)
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(path, width=Cm(width))
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = cap.add_run(caption)
    set_font(r, 12, italic=True)


def field(paragraph, instr, placeholder=""):
    r = paragraph.add_run()
    for tag, attr in (("w:fldChar", "begin"), ("w:instrText", None), ("w:fldChar", "separate")):
        el = OxmlElement(tag)
        if attr:
            el.set(qn("w:fldCharType"), attr)
        else:
            el.set(qn("xml:space"), "preserve")
            el.text = instr
        r._r.append(el)
    t = paragraph.add_run(placeholder)
    set_font(t, 12, italic=True)
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    paragraph.add_run()._r.append(end)


def page_break(doc):
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def fmt(x, d=4):
    return "-" if x is None or pd.isna(x) else f"{x:.{d}f}"


def pm(mean, std, d=4):
    if mean is None or pd.isna(mean):
        return "-"
    return f"{mean:.{d}f} ± {std:.{d}f}" if std is not None and not pd.isna(std) else f"{mean:.{d}f}"


# ====================================================================== hình kiến trúc

def draw_architecture(path):
    fig, ax = plt.subplots(figsize=(11, 6.2))
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 6.6)
    ax.axis("off")

    def box(x, y, w, h, text, fc):
        ax.add_patch(plt.Rectangle((x, y), w, h, fc=fc, ec="#333", lw=1.2))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=9.5)

    def arrow(x1, y1, x2, y2):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="->", color="#333", lw=1.1))

    box(0.3, 0.2, 2.2, 0.6, "Khách u (one-hot)", "#eeeeee")
    box(4.6, 0.2, 2.2, 0.6, "Trang phục i (one-hot)", "#eeeeee")
    box(8.2, 0.2, 2.5, 0.6, "Số đo khách + loại đồ\n(chỉ bản mở rộng)", "#fff2cc")
    box(0.1, 1.3, 1.7, 0.6, "Embedding\nGMF  p_u", "#dae8fc")
    box(2.0, 1.3, 1.7, 0.6, "Embedding\nMLP  p'_u", "#d5e8d4")
    box(4.2, 1.3, 1.7, 0.6, "Embedding\nGMF  q_i", "#dae8fc")
    box(6.1, 1.3, 1.7, 0.6, "Embedding\nMLP  q'_i", "#d5e8d4")
    box(8.2, 1.3, 2.5, 0.6, "Embedding phân loại\n+ chuẩn hóa z-score", "#fff2cc")
    for x in (1.2, 1.2):
        arrow(1.4, 0.8, 0.95, 1.3)
        arrow(1.4, 0.8, 2.85, 1.3)
    arrow(5.7, 0.8, 5.05, 1.3)
    arrow(5.7, 0.8, 6.95, 1.3)
    arrow(9.45, 0.8, 9.45, 1.3)
    box(0.6, 2.6, 2.6, 0.6, "Lớp GMF: p_u ⊙ q_i\n(tích từng phần tử)", "#dae8fc")
    arrow(0.95, 1.9, 1.6, 2.6)
    arrow(5.05, 1.9, 2.4, 2.6)
    box(5.0, 2.4, 3.4, 0.5, "Nối [p'_u, q'_i, đặc trưng]", "#d5e8d4")
    arrow(2.85, 1.9, 5.8, 2.4)
    arrow(6.95, 1.9, 6.7, 2.4)
    arrow(9.45, 1.9, 8.0, 2.4)
    box(5.0, 3.1, 3.4, 0.45, "Tầng ẩn 1: Linear + ReLU (32)", "#d5e8d4")
    box(5.0, 3.7, 3.4, 0.45, "Tầng ẩn 2: Linear + ReLU (16)", "#d5e8d4")
    box(5.0, 4.3, 3.4, 0.45, "Tầng ẩn 3: Linear + ReLU (8)", "#d5e8d4")
    arrow(6.7, 2.9, 6.7, 3.1)
    arrow(6.7, 3.55, 6.7, 3.7)
    arrow(6.7, 4.15, 6.7, 4.3)
    box(2.6, 5.15, 3.6, 0.55, "Nối [GMF, MLP] → Linear (NeuMF)", "#f8cecc")
    arrow(1.9, 3.2, 3.6, 5.15)
    arrow(6.7, 4.75, 5.4, 5.15)
    box(2.6, 5.95, 3.6, 0.5, "σ(·) → ŷ_ui  |  loss: BCE", "#f8cecc")
    arrow(4.4, 5.7, 4.4, 5.95)
    ax.text(0.1, 6.35, "Nhánh GMF (tuyến tính)", color="#1f4e99", fontsize=9.5)
    ax.text(7.3, 5.2, "Nhánh MLP (phi tuyến)", color="#2d6a2d", fontsize=9.5)
    fig.tight_layout()
    fig.savefig(path, dpi=170)
    plt.close(fig)


# ====================================================================== nạp kết quả

def load_results(run):
    def read_json(name):
        p = os.path.join(run, name)
        return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None

    def read_csv(name):
        p = os.path.join(run, name)
        return pd.read_csv(p) if os.path.exists(p) else None

    return {"stats": read_json("data_stats.json"), "tuned": read_json("tuned.json"),
            "tuning": read_csv("tuning.csv"), "summary": read_csv("summary.csv"),
            "results": read_csv("results.csv"), "fig": os.path.join(run, "figures"), "run": run}


# ====================================================================== nội dung

def cover(doc):
    for line, size, bold in (("BỘ GIÁO DỤC VÀ ĐÀO TẠO", 13, False),
                             ("TRƯỜNG ……………………………………………", 13, True),
                             ("KHOA ……………………………………………", 13, True)):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        set_font(p.add_run(line), size, bold=bold)
    for _ in range(3):
        doc.add_paragraph()
    for line, size, bold in (("BÁO CÁO TIỂU LUẬN", 20, True), ("MÔN HỌC MÁY NÂNG CAO", 16, True)):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        set_font(p.add_run(line), size, bold=bold)
    doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_font(p.add_run("Đề tài:"), 14, italic=True)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_font(p.add_run("NGHIÊN CỨU VÀ ỨNG DỤNG MÔ HÌNH NEURAL COLLABORATIVE FILTERING "
                       "TRONG HỆ THỐNG GỢI Ý TRANG PHỤC CÁ NHÂN HÓA"), 16, bold=True)
    for _ in range(3):
        doc.add_paragraph()
    for label in ("Giảng viên hướng dẫn:", "Sinh viên thực hiện:", "Mã số sinh viên:", "Lớp:"):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(4)
        p.paragraph_format.space_after = Pt(2)
        set_font(p.add_run(f"{label}  "), 13, bold=True)
        set_font(p.add_run("……………………………………………"), 13)
    for _ in range(3):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_font(p.add_run("……………, năm 2026"), 13, italic=True)
    page_break(doc)


def toc(doc):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_font(p.add_run("MỤC LỤC"), 16, bold=True)
    field(doc.add_paragraph(), 'TOC \\o "1-3" \\h \\z \\u',
          "Nhấn chuột phải vào đây → Update Field (hoặc F9) để hiện mục lục.")
    page_break(doc)


def abbreviations(doc):
    doc.add_heading("DANH MỤC TỪ VIẾT TẮT", 1)
    table(doc, ["Viết tắt", "Tiếng Anh", "Ý nghĩa"], [
        ["NCF", "Neural Collaborative Filtering", "Lọc cộng tác bằng mạng nơ-ron"],
        ["MF", "Matrix Factorization", "Phân rã ma trận"],
        ["GMF", "Generalized Matrix Factorization", "Phân rã ma trận tổng quát"],
        ["MLP", "Multi-Layer Perceptron", "Mạng perceptron nhiều tầng"],
        ["NeuMF", "Neural Matrix Factorization", "Mô hình kết hợp GMF và MLP"],
        ["ReLU", "Rectified Linear Unit", "Hàm kích hoạt max(0, z)"],
        ["BCE", "Binary Cross-Entropy", "Hàm mất mát phân loại nhị phân"],
        ["ERM", "Empirical Risk Minimization", "Tối thiểu hóa rủi ro thực nghiệm"],
        ["Adam", "Adaptive Moment Estimation", "Thuật toán tối ưu có tốc độ học thích nghi"],
        ["HR@K", "Hit Ratio at K", "Tỉ lệ mẫu thật nằm trong top K"],
        ["NDCG@K", "Normalized Discounted Cumulative Gain at K", "Độ đo xếp hạng có tính vị trí"],
        ["RTR", "Rent the Runway", "Bộ dữ liệu thuê trang phục dùng để thực nghiệm"],
        ["CSDL", "Database", "Cơ sở dữ liệu"],
    ], widths=[2.5, 6.5, 7])
    page_break(doc)


def chapter1(doc):
    doc.add_heading("LỜI MỞ ĐẦU", 1)
    para(doc, "Trong thương mại điện tử, khách hàng thường không biết bắt đầu từ đâu giữa hàng nghìn sản phẩm. "
              "Hệ thống gợi ý (recommender system) giải quyết vấn đề này bằng cách học sở thích của từng khách "
              "từ lịch sử tương tác, rồi đề xuất những sản phẩm họ có khả năng quan tâm nhất. Với dịch vụ "
              "**cho thuê trang phục**, bài toán còn khó hơn: khách thuê ít lần, mỗi mẫu có nhiều kích cỡ, và "
              "một bộ đồ phù hợp phụ thuộc cả vào gu thẩm mỹ lẫn vóc dáng người mặc.")
    para(doc, "Tiểu luận này nghiên cứu mô hình **Neural Collaborative Filtering (NCF)** của He và cộng sự (2017), "
              "một mô hình dùng mạng nơ-ron nhiều tầng để học quan hệ giữa người dùng và sản phẩm thay cho tích "
              "vô hướng tuyến tính của phương pháp phân rã ma trận truyền thống. Đề tài cài đặt lại toàn bộ "
              "họ mô hình NCF, đề xuất một bản mở rộng có dùng thông tin số đo cơ thể của khách, đánh giá trên "
              "bộ dữ liệu thuê trang phục thật Rent the Runway, và xây dựng web demo gợi ý trang phục kèm phụ kiện "
              "phối cùng cho khách mới, dùng danh sách sản phẩm của website cho thuê trang phục CostumeHub.")
    para(doc, "Nội dung đề tài bám sát kiến thức của môn học: học có giám sát và nguyên lý tối thiểu hóa rủi ro "
              "thực nghiệm (Bài 1), nơ-ron và perceptron (Bài 2), giới hạn tuyến tính của perceptron với bài toán "
              "XOR (Bài 3), mạng MLP, hàm mất mát cross-entropy, lan truyền ngược và các kỹ thuật huấn luyện, "
              "chống overfitting (Bài 4).")

    doc.add_heading("CHƯƠNG 1. TỔNG QUAN ĐỀ TÀI", 1)
    doc.add_heading("1.1. Bối cảnh và lý do chọn đề tài", 2)
    para(doc, "Các website cho thuê trang phục (ví dụ CostumeHub: áo dài, váy tiệc, phụ kiện) thường chỉ hiển thị "
              "mẫu mới về hoặc mẫu được thuê nhiều, giống nhau cho mọi khách. Một khách nhỏ nhắn hay thuê áo dài "
              "kỷ yếu và một khách cao, thường dự tiệc nhìn thấy cùng một danh sách. Đề tài đặt mục tiêu cá nhân "
              "hóa danh sách này bằng học máy, dựa trên lịch sử thuê và số đo cơ thể của khách.")
    para(doc, "NCF được chọn vì ba lý do: (1) đây là mô hình kinh điển, có cơ sở lý thuyết rõ ràng và nhiều "
              "nghiên cứu đối chứng; (2) kiến trúc của nó được ghép từ đúng các thành phần đã học trong môn "
              "(nơ-ron, MLP, sigmoid, cross-entropy, lan truyền ngược); (3) mô hình phù hợp với dữ liệu "
              "**phản hồi ngầm** (lượt thuê, lượt yêu thích) vốn là dạng dữ liệu website có sẵn.")
    doc.add_heading("1.2. Phát biểu bài toán", 2)
    para(doc, "Cho tập khách hàng U, tập trang phục I và ma trận tương tác Y kích thước |U| × |I|, trong đó "
              "y_ui = 1 nếu khách u đã thuê (hoặc yêu thích, đánh giá) trang phục i, và y_ui = 0 nếu chưa. "
              "Giá trị 0 không có nghĩa là khách không thích, mà chỉ là chưa quan sát được. Cần học hàm")
    equation(doc, "ŷ_ui = f(u, i | Θ) ∈ (0, 1)", "1.1")
    para(doc, "ước lượng xác suất khách u sẽ thuê trang phục i, rồi gợi ý cho mỗi khách K trang phục có ŷ_ui "
              "cao nhất trong số những mẫu khách chưa thuê. Đây là bài toán **phân loại nhị phân** trên các cặp "
              "(khách, trang phục), được đánh giá như một bài toán **xếp hạng top-K**.")
    doc.add_heading("1.3. Mục tiêu", 2)
    bullets(doc, [
        "Nghiên cứu cơ sở lý thuyết của NCF và liên hệ với kiến thức mạng nơ-ron của môn học.",
        "Cài đặt bằng PyTorch ba mô hình GMF, MLP, NeuMF (có và không có pre-training).",
        "**Đề xuất mở rộng**: đưa số đo cơ thể của khách (dáng người, chiều cao, cân nặng, vòng ngực, cỡ cup, "
        "tuổi) và loại trang phục vào nhánh MLP.",
        "Đánh giá công bằng: dò siêu tham số riêng cho từng mô hình, chạy nhiều seed, so sánh với baseline "
        "độ phổ biến, dùng cả hai kiểu đánh giá sampled và full-ranking.",
        "Giải quyết **khách mới** (chưa có lịch sử) bằng kỹ thuật fold-in, kết hợp số đo cơ thể; gợi ý thêm "
        "phụ kiện phối cùng; xây dựng web demo.",
    ])
    doc.add_heading("1.4. Phạm vi và đối tượng nghiên cứu", 2)
    bullets(doc, [
        "Dữ liệu thực nghiệm: bộ Rent the Runway (UCSD, McAuley) gồm 192.544 lượt thuê thật.",
        "Dữ liệu demo: 80 sản phẩm của website CostumeHub (chỉ đọc) và 300 khách mô phỏng có số đo; dùng để "
        "kiểm chứng kỹ thuật fold-in và chạy web demo, không dùng để kết luận trên khách thật.",
        "Không xét ảnh trang phục, văn bản đánh giá, và các mô hình tuần tự (sequential recommendation).",
    ])
    doc.add_heading("1.5. Bố cục báo cáo", 2)
    bullets(doc, [
        "Chương 2 trình bày cơ sở lý thuyết, từ nơ-ron đơn lẻ đến NeuMF.",
        "Chương 3 mô tả và phân tích dữ liệu.",
        "Chương 4 trình bày thiết kế hệ thống và chi tiết cài đặt.",
        "Chương 5 trình bày kết quả thực nghiệm và thảo luận.",
        "Chương 6 tổng hợp các vấn đề gặp phải và cách xử lý.",
        "Chương 7 kết luận và nêu hướng phát triển.",
    ])


def chapter2(doc, fig_arch):
    doc.add_heading("CHƯƠNG 2. CƠ SỞ LÝ THUYẾT", 1)
    doc.add_heading("2.1. Học có giám sát và nguyên lý tối thiểu hóa rủi ro thực nghiệm", 2)
    para(doc, "Trong học có giám sát, ta có tập dữ liệu D = {(x_n, y_n)} và cần tìm hàm f(x; θ) dự đoán nhãn y. "
              "Theo nguyên lý tối thiểu hóa rủi ro thực nghiệm (ERM), tham số được chọn để cực tiểu trung bình "
              "hàm mất mát trên dữ liệu huấn luyện:")
    equation(doc, "θ* = argmin_θ (1/N) Σ_n ℓ(f(x_n; θ), y_n)", "2.1")
    para(doc, "Trong đề tài, mỗi mẫu x là một cặp (khách u, trang phục i), nhãn y ∈ {0, 1}. Bài toán gợi ý vì "
              "vậy trở thành bài toán phân loại nhị phân, và f chính là mô hình NCF.")

    doc.add_heading("2.2. Nơ-ron nhân tạo, perceptron và giới hạn tuyến tính", 2)
    para(doc, "Một nơ-ron tính tổng có trọng số của đầu vào rồi đưa qua hàm kích hoạt:")
    equation(doc, "z = wᵀx + b,      a = φ(z)", "2.2")
    para(doc, "Perceptron dùng hàm bước làm φ và tạo ra một **siêu phẳng phân tách** wᵀx + b = 0. Như đã chứng "
              "minh ở Bài 3, perceptron đơn không thể giải bài toán XOR, vì không tồn tại đường thẳng nào tách "
              "được (0,1), (1,0) khỏi (0,0), (1,1). Muốn biểu diễn quan hệ không tách tuyến tính được, cần ghép "
              "nhiều nơ-ron thành các tầng ẩn với hàm kích hoạt phi tuyến.")
    para(doc, "Giới hạn này xuất hiện trực tiếp trong bài toán gợi ý. Phương pháp phân rã ma trận (Matrix "
              "Factorization, MF) dự đoán ŷ_ui = p_uᵀq_i, tức là một hàm **tuyến tính** theo từng thành phần "
              "của vector khách và vector sản phẩm. He và cộng sự (2017) chỉ ra ví dụ cụ thể về những quan hệ "
              "tương đồng giữa người dùng mà tích vô hướng trong không gian ít chiều không biểu diễn được. Đây "
              "là cùng một lập luận với XOR: cần tầng ẩn phi tuyến.")

    doc.add_heading("2.3. Mạng MLP, hàm kích hoạt và hàm mất mát", 2)
    para(doc, "Mạng perceptron nhiều tầng (MLP) gồm các tầng nối tiếp, đầu ra tầng trước là đầu vào tầng sau:")
    equation(doc, "a⁽ˡ⁾ = φ(W⁽ˡ⁾ a⁽ˡ⁻¹⁾ + b⁽ˡ⁾),   l = 1, …, L", "2.3")
    para(doc, "Đề tài dùng **ReLU** φ(z) = max(0, z) cho tầng ẩn và **sigmoid** σ(z) = 1 / (1 + e⁻ᶻ) cho tầng "
              "đầu ra để được xác suất. Hàm mất mát là **binary cross-entropy** (BCE):")
    equation(doc, "L = −(1/N) Σ [ y log ŷ + (1 − y) log(1 − ŷ) ]", "2.4")
    para(doc, "BCE phạt rất nặng những dự đoán tự tin nhưng sai (ví dụ y = 1 mà ŷ = 0,1 cho loss 2,30, còn "
              "ŷ = 0,9 chỉ cho 0,11). Với phản hồi ngầm, BCE tương ứng với việc cực đại hóa likelihood của mô "
              "hình Bernoulli trên nhãn thuê / không thuê, như phân tích trong bài báo NCF.")

    doc.add_heading("2.4. Lan truyền ngược và tối ưu", 2)
    para(doc, "Gradient của L theo mọi tham số được tính bằng **lan truyền ngược** (backpropagation): áp dụng "
              "quy tắc chuỗi từ tầng cuối về tầng đầu, dùng lại các giá trị z, a đã lưu ở bước lan truyền thuận. "
              "Đề tài dùng **mini-batch** 256 mẫu: mỗi batch thực hiện lan truyền thuận → tính loss → lan truyền "
              "ngược → cập nhật tham số. Bộ tối ưu là **Adam** (Kingma & Ba, 2015), một biến thể của gradient "
              "descent có tốc độ học thích nghi theo từng tham số.")
    para(doc, "Khởi tạo trọng số rất quan trọng. Các lớp tuyến tính được khởi tạo theo **Xavier/Glorot** "
              "(Glorot & Bengio, 2010) với bias bằng 0, để phương sai tín hiệu được giữ ổn định qua các tầng. "
              "Chương 6 mô tả lỗi \"ReLU chết\" thực tế đã gặp khi dùng khởi tạo mặc định.")

    doc.add_heading("2.5. Overfitting và các kỹ thuật điều chuẩn", 2)
    bullets(doc, [
        "**Chia train / validation / test**: validation dùng để chọn siêu tham số và dừng sớm; test chỉ dùng "
        "một lần ở cuối để báo cáo.",
        "**Early stopping**: dừng huấn luyện khi chỉ số trên validation không cải thiện sau một số epoch "
        "(patience = 3), giữ lại trọng số tốt nhất.",
        "**Weight decay** (điều chuẩn L2): thêm λ‖θ‖² vào mục tiêu, phạt trọng số lớn.",
        "**Dropout**: tắt ngẫu nhiên một tỉ lệ nơ-ron khi huấn luyện (có hỗ trợ trong mã nguồn).",
    ])

    doc.add_heading("2.6. Hệ gợi ý và lọc cộng tác", 2)
    para(doc, "**Lọc cộng tác** (collaborative filtering) dựa trên giả thuyết: những khách có lịch sử giống nhau "
              "sẽ có sở thích giống nhau. Phương pháp này không cần biết nội dung sản phẩm, chỉ cần ma trận "
              "tương tác. Dữ liệu có hai dạng: **phản hồi tường minh** (điểm đánh giá 1–5 sao) và **phản hồi "
              "ngầm** (lượt xem, lượt thuê). Phản hồi ngầm phổ biến hơn nhiều nhưng chỉ có mẫu dương. Vì vậy "
              "cần **lấy mẫu âm** (negative sampling): chọn ngẫu nhiên các trang phục khách chưa thuê làm mẫu "
              "nhãn 0.")
    para(doc, "Mỗi khách u và mỗi trang phục i được gán một vector **embedding** học được (p_u, q_i ∈ ℝᵏ). "
              "Về bản chất, embedding chính là một lớp tuyến tính z = Wᵀx (Bài 2) nhân với vector one-hot x của "
              "khách: phép nhân này chọn ra đúng một cột của W. Đây là ví dụ cụ thể của **học biểu diễn** "
              "(representation learning) đã giới thiệu ở Bài 1.")

    doc.add_heading("2.7. Mô hình Neural Collaborative Filtering", 2)
    doc.add_heading("2.7.1. GMF (Generalized Matrix Factorization)", 3)
    equation(doc, "ŷ_ui = σ( hᵀ (p_u ⊙ q_i) )", "2.5")
    para(doc, "Trong đó ⊙ là tích từng phần tử. Khi h là vector toàn số 1 và bỏ σ, GMF trở về đúng MF. GMF vẫn "
              "là mô hình tuyến tính trên không gian tích p_u ⊙ q_i, tương tự một perceptron đơn.")
    doc.add_heading("2.7.2. MLP", 3)
    equation(doc, "z₀ = [p'_u ; q'_i],   zₗ = ReLU(Wₗ zₗ₋₁ + bₗ),   ŷ_ui = σ(hᵀ z_L)", "2.6")
    para(doc, "Nhánh MLP nối hai embedding (dùng bộ embedding riêng, khác GMF) rồi đưa qua các tầng ẩn hình tháp "
              "64 → 32 → 16 → 8. Các tầng ẩn ReLU cho phép mô hình học quan hệ phi tuyến giữa khách và trang phục.")
    doc.add_heading("2.7.3. NeuMF", 3)
    equation(doc, "ŷ_ui = σ( hᵀ [ p_u ⊙ q_i ;  z_L ] )", "2.7")
    para(doc, "NeuMF chạy song song GMF và MLP, nối vector đầu ra của hai nhánh rồi đưa qua một nơ-ron sigmoid. "
              "Mô hình kết hợp được tính tuyến tính của MF và khả năng biểu diễn phi tuyến của MLP. Bài báo đề "
              "xuất **pre-training**: train riêng GMF và MLP trước, dùng trọng số của chúng để khởi tạo NeuMF, "
              "với tầng đầu ra h = [α·h_GMF ; (1−α)·h_MLP], α = 0,5.")
    figure(doc, fig_arch, "Hình 2.1. Kiến trúc NeuMF và phần mở rộng đặc trưng phụ (khung vàng)", 16)

    doc.add_heading("2.8. Mở rộng đề xuất: NCF kết hợp đặc trưng số đo", 2)
    para(doc, "Với trang phục, cùng một mẫu có thể rất hợp với khách này nhưng không vừa với khách khác. NCF gốc "
              "chỉ dùng mã định danh, nên không biết gì về vóc dáng khách. Đề tài đưa thêm **đặc trưng phụ** vào "
              "đầu vào của nhánh MLP:")
    equation(doc, "z₀ = [ p'_u ; q'_i ; x_u ; x_i ]", "2.8")
    para(doc, "với x_u = [ e(dáng người) ; e(cỡ cup) ; chiều cao ; cân nặng ; vòng ngực ; tuổi ] là đặc trưng của "
              "khách và x_i = [ e(loại trang phục) ] là đặc trưng của trang phục.", indent=False)
    para(doc, "Trong đó e(·) là embedding 4 chiều của đặc trưng phân loại, còn đặc trưng số được chuẩn hóa "
              "z-score (giá trị thiếu thay bằng trung bình). Phần mở rộng có hai lợi ích: (1) khách thuê ít lần "
              "vẫn được mô hình hiểu một phần nhờ số đo; (2) mô hình học được dạng quan hệ \"khách dáng X, cao Y "
              "thường thuê loại đồ Z\". Các bản mở rộng được ký hiệu **MLP + đặc trưng** và **NeuMF + đặc trưng**.")

    doc.add_heading("2.9. Độ đo đánh giá", 2)
    para(doc, "Với mỗi khách, trang phục thật trong tập test được xếp hạng giữa các ứng viên. Gọi r là hạng "
              "(0 = đứng đầu):")
    equation(doc, "HR@K = (1/|U|) Σ_u 𝟙[r_u < K]", "2.9")
    equation(doc, "NDCG@K = (1/|U|) Σ_u 𝟙[r_u < K] / log₂(r_u + 2)", "2.10")
    para(doc, "HR@10 cho biết tỉ lệ khách có mẫu thật nằm trong top 10. NDCG@10 thưởng nhiều hơn khi mẫu thật "
              "đứng cao. Đề tài dùng hai cách chọn ứng viên:")
    bullets(doc, [
        "**Sampled**: mẫu thật + 99 mẫu âm ngẫu nhiên, như bài báo gốc. Dễ so sánh với các nghiên cứu khác.",
        "**Full-ranking**: mẫu thật được xếp hạng giữa toàn bộ trang phục khách chưa thuê. Krichene & Rendle "
        "(2020) chỉ ra kiểu sampled có thể đảo thứ hạng giữa các mô hình, nên đề tài báo cáo cả hai.",
    ])


def worked_example(doc):
    import math
    p, q, h, b, y, lr = [0.5, -1.0], [1.0, 0.2], [1.0, 1.0], 0.0, 1, 0.1
    pq = [a * c for a, c in zip(p, q)]
    z = sum(a * c for a, c in zip(h, pq)) + b
    yh = 1 / (1 + math.exp(-z))
    loss = -math.log(yh)
    dz = yh - y
    dh = [dz * v for v in pq]
    db = dz
    dp = [dz * hh * qq for hh, qq in zip(h, q)]
    dq = [dz * hh * pp for hh, pp in zip(h, p)]
    h2 = [a - lr * g for a, g in zip(h, dh)]
    b2 = b - lr * db
    p2 = [a - lr * g for a, g in zip(p, dp)]
    q2 = [a - lr * g for a, g in zip(q, dq)]
    z2 = sum(a * c * d for a, c, d in zip(h2, p2, q2)) + b2
    yh2 = 1 / (1 + math.exp(-z2))
    loss2 = -math.log(yh2)
    v = lambda xs: "(" + "; ".join(f"{x:.4f}".replace(".", ",") for x in xs) + ")"
    n = lambda x: f"{x:.4f}".replace(".", ",")

    doc.add_heading("2.10. Ví dụ tính tay: một bước huấn luyện GMF", 2)
    para(doc, "Theo cách làm của môn học (tính tay một lượt rồi mới chạy chương trình), xét GMF với embedding "
              "2 chiều. Khách u đã thuê trang phục i nên nhãn y = 1. Tham số hiện tại: p_u = (0,5; −1), "
              "q_i = (1; 0,2), h = (1; 1), b = 0, tốc độ học η = 0,1.")
    table(doc, ["Bước", "Phép tính", "Kết quả"], [
        ["1. Tích từng phần tử", "p_u ⊙ q_i", v(pq)],
        ["2. Tổng có trọng số", "z = hᵀ(p_u ⊙ q_i) + b", n(z)],
        ["3. Sigmoid", "ŷ = σ(z) = 1 / (1 + e⁻ᶻ)", n(yh)],
        ["4. Loss BCE (y = 1)", "L = −log ŷ", n(loss)],
        ["5. Gradient tại z", "∂L/∂z = ŷ − y", n(dz)],
        ["6. Gradient tầng ra", "∂L/∂h = (ŷ − y)(p_u ⊙ q_i);  ∂L/∂b = ŷ − y", f"{v(dh)};  {n(db)}"],
        ["7. Gradient embedding", "∂L/∂p_u = (ŷ − y) h ⊙ q_i", v(dp)],
        ["", "∂L/∂q_i = (ŷ − y) h ⊙ p_u", v(dq)],
        ["8. Cập nhật θ ← θ − η∇L", "h, b", f"{v(h2)};  {n(b2)}"],
        ["", "p_u, q_i", f"{v(p2)};  {v(q2)}"],
        ["9. Lan truyền thuận lại", "ŷ mới, L mới", f"{n(yh2)};  {n(loss2)}"],
    ], widths=[4.3, 6.7, 5], size=11, caption="Bảng 2.1. Một bước lan truyền thuận, lan truyền ngược và cập nhật GMF")
    para(doc, f"Sau một bước cập nhật, xác suất dự đoán tăng từ {n(yh)} lên {n(yh2)} và loss giảm từ {n(loss)} "
              f"xuống {n(loss2)}: mô hình tin hơn rằng khách u sẽ thuê trang phục i. Gradient ∂L/∂z = ŷ − y là "
              "kết quả quen thuộc của sigmoid kết hợp BCE (Bài 4). Với mẫu âm (y = 0) dấu gradient đảo lại, "
              "đẩy ŷ về 0. Trong thực tế PyTorch tính các gradient này tự động (autograd) cho cả mini-batch "
              "256 mẫu cùng lúc.")


def foldin_theory(doc):
    doc.add_heading("2.11. Gợi ý cho khách mới: fold-in và dáng người", 2)
    para(doc, "NCF chỉ biết những khách có trong dữ liệu huấn luyện, vì mỗi khách cần một vector embedding đã học. "
              "Khách mới vào website chưa có vector này (bài toán khởi động lạnh). Kỹ thuật **fold-in** giải quyết "
              "bằng cách giữ nguyên toàn bộ tham số Θ của mô hình đã train, và chỉ học vector của khách mới "
              "(p_new cho nhánh GMF, p'_new cho nhánh MLP) từ vài mẫu khách cho biết là mình thích:")
    equation(doc, "(p_new, p'_new) = argmin  L_BCE(mẫu thích = 1, mẫu ngẫu nhiên = 0) + λ‖p − p̄‖²", "2.11")
    para(doc, "Trong đó p̄ là vector trung bình của mọi khách (khách \"điển hình\"), dùng làm điểm khởi tạo và "
              "điều chuẩn kéo về. Bài toán tối ưu này dùng đúng hàm mất mát BCE, lan truyền ngược và Adam như khi "
              "huấn luyện (Bài 4), chỉ khác là gradient chỉ cập nhật hai vector của khách mới. Mỗi lần gợi ý chạy "
              "150 bước, mất khoảng 1 giây trên CPU.")
    para(doc, "Số đo cơ thể đi vào nhánh MLP dưới dạng đặc trưng khách. Từ chiều cao, cân nặng và 3 vòng, hệ thống "
              "suy ra ba nhãn dáng người: **vóc dáng** theo chiều cao (nhỏ nhắn < 155 cm ≤ trung bình < 165 cm ≤ "
              "cao), **thể trạng** theo BMI chuẩn châu Á (mảnh mai < 18,5 ≤ cân đối < 23 ≤ đầy đặn) và **dáng 3 "
              "vòng** theo tỉ lệ (quả lê, tam giác ngược, đồng hồ cát, quả táo, chữ nhật). Các số đo gốc được "
              "chuẩn hóa z-score, các nhãn dùng embedding. Nhờ vậy, ngay cả khi khách chưa chọn mẫu nào, gợi ý "
              "vẫn thay đổi theo dáng người.")
    para(doc, "**Phối đồ** dùng lại cùng cơ chế: coi như khách đã chọn món chính, fold-in lại, rồi xếp hạng riêng "
              "nhóm phụ kiện. Phụ kiện được chọn phụ thuộc cả gu của khách lẫn món chính.")


def chapter3(doc, R):
    st = R["stats"] or {}
    after = st.get("sau_khi_loc", {})
    doc.add_heading("CHƯƠNG 3. DỮ LIỆU", 1)
    doc.add_heading("3.1. Bộ dữ liệu Rent the Runway", 2)
    para(doc, "Rent the Runway là dịch vụ cho thuê trang phục tại Mỹ. Bộ dữ liệu do Misra, Wan và McAuley (2018) "
              "thu thập, gồm các lượt thuê có kèm đánh giá. Mỗi bản ghi có các trường chính sau:")
    table(doc, ["Trường", "Ý nghĩa", "Sử dụng"], [
        ["user_id, item_id", "Mã khách, mã trang phục", "Tương tác (khách, trang phục)"],
        ["review_date", "Ngày đánh giá", "Sắp xếp thời gian để chia dữ liệu"],
        ["body type", "Dáng người (hourglass, athletic, petite...)", "Đặc trưng phân loại của khách"],
        ["height, weight", "Chiều cao (ft-in), cân nặng (lbs)", "Đặc trưng số của khách"],
        ["bust size", "Vòng ngực, ví dụ 34d", "Tách thành vòng (số) và cỡ cup (phân loại)"],
        ["age", "Tuổi", "Đặc trưng số (bỏ giá trị ngoài 15–90)"],
        ["category", "Loại trang phục (dress, gown, top...)", "Đặc trưng phân loại của trang phục"],
        ["rating, fit, size", "Điểm, mức vừa, size đã thuê", "Chưa dùng (hướng phát triển)"],
    ], widths=[3.5, 6.5, 6], caption="Bảng 3.1. Các trường dữ liệu Rent the Runway")

    doc.add_heading("3.2. Thống kê và phân tích", 2)
    if st:
        table(doc, ["Chỉ số", "Giá trị"], [
            ["Số lượt tương tác (sau khi bỏ trùng)", f"{st['tuong_tac']:,}".replace(",", ".")],
            ["Số khách", f"{st['khach']:,}".replace(",", ".")],
            ["Số trang phục", f"{st['trang_phuc']:,}".replace(",", ".")],
            ["Độ thưa của ma trận tương tác", f"{st['do_thua']:.4%}".replace(".", ",")],
            ["Trung vị số lượt thuê mỗi khách", f"{st['tuong_tac_moi_khach_trung_vi']:.0f}"],
            ["Tỉ lệ khách có ≥ 2 / ≥ 3 / ≥ 5 / ≥ 10 lượt",
             " / ".join(f"{st[f'ti_le_khach_co_>={k}_luot']:.1%}" for k in (2, 3, 5, 10)).replace(".", ",")],
            ["Tỉ lệ lượt thuê của 10% mẫu phổ biến nhất",
             f"{st['ti_le_luot_thue_cua_10%_trang_phuc_pho_bien_nhat']:.1%}".replace(".", ",")],
        ], widths=[10, 6], caption="Bảng 3.2. Thống kê bộ dữ liệu Rent the Runway")
        figure(doc, os.path.join(R["fig"], "data_stats.png"),
               "Hình 3.1. Phân bố số lượt thuê mỗi khách (trái) và độ phổ biến trang phục (phải)")
        para(doc, f"Hai đặc điểm của dữ liệu ảnh hưởng mạnh tới kết quả. Thứ nhất, dữ liệu **cực kỳ thưa**: "
                  f"trung vị chỉ 1 lượt thuê mỗi khách và chỉ {st['ti_le_khach_co_>=3_luot']:.0%} khách có từ "
                  f"3 lượt trở lên. Thứ hai, độ phổ biến có dạng **đuôi dài**: 10% mẫu phổ biến nhất chiếm "
                  f"{st['ti_le_luot_thue_cua_10%_trang_phuc_pho_bien_nhat']:.0%} số lượt thuê. Điều này khiến "
                  f"baseline \"gợi ý mẫu phổ biến nhất\" trở thành một đối thủ rất mạnh.".replace("%", "%"))
    else:
        para(doc, "[Chạy src/data_stats.py để có thống kê]", italic=True)

    doc.add_heading("3.3. Tiền xử lý", 2)
    bullets(doc, [
        "**Bỏ trùng**: một khách thuê lại cùng một mẫu chỉ tính một tương tác (giữ lần gần nhất).",
        f"**Lọc khách**: chỉ giữ khách có ít nhất {after.get('min_interactions', 3)} tương tác, để mỗi khách có "
        "ít nhất 1 mẫu train, 1 mẫu validation và 1 mẫu test. Sau khi lọc còn "
        f"{after.get('khach', '…')} khách, {after.get('trang_phuc', '…')} trang phục, "
        f"{after.get('train', '…')} tương tác train.",
        "**Chia leave-one-out theo thời gian**: sắp xếp tương tác của mỗi khách theo ngày; tương tác cuối "
        "làm test, kế cuối làm validation, còn lại để train. Cách chia này mô phỏng đúng tình huống thật "
        "(dự đoán lần thuê tiếp theo từ quá khứ) và tránh dùng tương lai để đoán quá khứ.",
        "**Đặc trưng khách**: lấy từ bản ghi **sớm nhất** của khách, không dùng thông tin từ lượt thuê làm "
        "test. Chiều cao chuyển từ dạng 5' 8\" sang inch, cân nặng bỏ đơn vị lbs, vòng ngực 34d tách thành "
        "34 (số) và d (phân loại).",
        "**Chuẩn hóa**: đặc trưng số chuẩn hóa z-score; giá trị thiếu thay bằng trung bình (sau chuẩn hóa là 0). "
        "Đặc trưng phân loại mã hóa thành số nguyên, 0 là \"không rõ\".",
        "**Lấy mẫu âm**: mỗi mẫu dương ghép với 4 mẫu âm (trang phục khách chưa thuê trong train), lấy lại "
        "mỗi epoch.",
    ])

    doc.add_heading("3.4. Dữ liệu demo: sản phẩm CostumeHub và khách mô phỏng", 2)
    para(doc, "Web demo dùng danh sách 80 sản phẩm còn cho thuê của website CostumeHub (66 áo dài và váy tiệc, 14 "
              "phụ kiện) cùng ảnh, đọc một lần bằng lệnh chỉ đọc. Đặc trưng trang phục gồm loại, dịp mặc và log "
              "giá thuê. Website chỉ có 1 khách có lịch sử thuê, không đủ cho lọc cộng tác, nên đề tài sinh 300 "
              "**khách mô phỏng** thuộc 7 nhóm gu (áo dài cưới hỏi, áo dài kỷ yếu, áo dài Tết, áo dài chụp ảnh, "
              "váy dạ tiệc, váy chụp ảnh, váy dự cưới). Mỗi khách có 4–10 lượt thuê (85% đúng gu, 15% ngẫu "
              "nhiên), phụ kiện thuê kèm theo gu. Chiều cao, cân nặng và 3 vòng được sinh theo phân bố riêng của "
              "từng nhóm gu (ví dụ nhóm kỷ yếu mảnh hơn, nhóm dạ tiệc cao hơn, độ lệch chuẩn 5 cm và 6 kg nên các "
              "nhóm chồng lấn nhiều). Đây là **quy luật giả định**: dữ liệu demo dùng để kiểm chứng mô hình học "
              "đúng quy luật khi biết trước đáp án, còn kết luận về chất lượng trên dữ liệu thật lấy từ Rent the "
              "Runway.")

def chapter4(doc, R):
    doc.add_heading("CHƯƠNG 4. THIẾT KẾ VÀ CÀI ĐẶT", 1)
    doc.add_heading("4.1. Kiến trúc tổng thể", 2)
    para(doc, "Dự án là một chương trình Python (PyTorch) độc lập, gồm hai luồng dùng chung phần mô hình:")
    table(doc, ["Luồng", "Các bước"], [
        ["Thực nghiệm", "Rent the Runway → data.py (chia leave-one-out, lấy mẫu âm) → train.py / run_experiments.py "
                        "→ summary.csv → plots.py → báo cáo"],
        ["Demo", "Sản phẩm CostumeHub (chỉ đọc) + khách mô phỏng → train.py --full → web/app.py: khách nhập số đo, "
                 "chọn dịp và vài mẫu thích → foldin.py → gợi ý + phụ kiện phối cùng"],
    ], widths=[3, 13], caption="Bảng 4.1. Hai luồng xử lý của dự án")

    doc.add_heading("4.2. Cấu trúc mã nguồn", 2)
    table(doc, ["File", "Chức năng"], [
        ["src/data.py", "Đọc dữ liệu, trích đặc trưng, chia leave-one-out, lấy mẫu âm vector hóa"],
        ["src/model.py", "GMF, MLP, NeuMF, SideFeatures (đặc trưng phụ), khởi tạo trọng số"],
        ["src/metrics.py", "HR@K, NDCG@K, xếp hạng sampled và full-ranking"],
        ["src/train.py", "Huấn luyện một mô hình: mini-batch, early stopping, đánh giá, lưu checkpoint"],
        ["src/run_experiments.py", "Dò siêu tham số → mô hình chính × 3 seed → ablation"],
        ["src/plots.py, src/data_stats.py", "Biểu đồ kết quả, thống kê dữ liệu"],
        ["src/foldin.py", "Gợi ý cho khách mới bằng fold-in, phối đồ, thí nghiệm đánh giá"],
        ["src/export_costumehub.py", "Đọc sản phẩm và ảnh từ CostumeHub (chỉ đọc)"],
        ["src/simulate_customers.py", "Sinh khách mô phỏng có gu và số đo"],
        ["web/app.py", "Web demo (Flask)"],
        ["tests/smoke_test.py", "Kiểm tra toàn bộ quy trình trên dữ liệu giả"],
        ["report/build_report.py", "Sinh báo cáo này từ kết quả thí nghiệm"],
    ], widths=[5.5, 10.5], caption="Bảng 4.2. Các thành phần mã nguồn")

    doc.add_heading("4.3. Cấu hình mô hình", 2)
    table(doc, ["Thành phần", "Giá trị"], [
        ["Embedding GMF", "16 chiều, khởi tạo N(0; 0,01)"],
        ["Embedding MLP", "32 + 32 chiều (tầng đầu 64), khởi tạo N(0; 0,05)"],
        ["Tầng ẩn MLP", "64 → 32 → 16 → 8, ReLU"],
        ["Đặc trưng phụ", "embedding 4 chiều cho mỗi cột phân loại, cột số chuẩn hóa z-score"],
        ["Tầng đầu ra", "1 nơ-ron, sigmoid (gộp trong BCEWithLogitsLoss)"],
        ["Khởi tạo lớp Linear", "Xavier uniform, bias = 0"],
        ["Hàm mất mát", "Binary cross-entropy"],
        ["Tối ưu", "Adam, mini-batch 256"],
        ["Mẫu âm khi train", "4 mẫu âm / 1 mẫu dương"],
        ["Số epoch tối đa / patience", "30 / 3 (early stopping theo NDCG@10 validation)"],
        ["Pre-training NeuMF", "α = 0,5; learning rate bằng một nửa của NeuMF"],
    ], widths=[6, 10], caption="Bảng 4.3. Cấu hình mặc định")

    doc.add_heading("4.4. Thuật toán huấn luyện", 2)
    bullets(doc, [
        "Khởi tạo tham số θ (Xavier cho lớp Linear, phân phối chuẩn cho embedding).",
        "Lặp qua các epoch. Mỗi epoch: lấy mẫu âm mới cho mọi mẫu dương, xáo trộn, chia mini-batch.",
        "Với mỗi mini-batch: lan truyền thuận tính logit → BCE → lan truyền ngược → Adam cập nhật θ.",
        "Cuối epoch: tính HR@10, NDCG@10 và BCE trên validation; nếu NDCG@10 tăng thì lưu θ tốt nhất.",
        "Dừng khi NDCG@10 không tăng sau 3 epoch, nạp lại θ tốt nhất, đánh giá một lần trên test.",
    ], style="List Number")
    para(doc, "Lấy mẫu âm được vector hóa: sinh cả ma trận chỉ số ngẫu nhiên bằng numpy, kiểm tra trùng với "
              "mẫu dương bằng tìm kiếm nhị phân trên mảng khóa u·|I| + i đã sắp xếp, rồi chỉ lấy lại các ô bị "
              "trùng. Một epoch 265 nghìn mẫu chỉ mất khoảng 0,06 giây cho bước này.")

    doc.add_heading("4.5. Quy trình thực nghiệm", 2)
    para(doc, "Rendle và cộng sự (2020) chỉ ra rằng nhiều công bố về gợi ý bằng mạng nơ-ron so sánh với baseline "
              "chưa được tinh chỉnh, dẫn tới kết luận sai. Đề tài vì vậy theo quy trình ba bước:")
    bullets(doc, [
        "**Dò siêu tham số** riêng cho từng mô hình: learning rate ∈ {0,0005; 0,001; 0,005} × weight decay ∈ "
        "{0; 10⁻⁵}, chọn theo NDCG@10 trên validation.",
        "**Đánh giá mô hình chính** với cấu hình đã chọn, chạy 3 seed (1, 2, 3), báo cáo trung bình ± độ lệch "
        "chuẩn. Cách chia dữ liệu và tập ứng viên đánh giá được giữ cố định; seed chỉ thay đổi khởi tạo trọng "
        "số và mẫu âm khi train.",
        "**Ablation**: thay đổi số tầng ẩn của MLP (0–3), kích thước embedding GMF (8–64) và số mẫu âm (1–8).",
    ], style="List Number")

    doc.add_heading("4.6. Web demo", 2)
    para(doc, "Trang gồm hai cột. Cột trái là thông tin khách, cột phải là kết quả; mỗi lần khách đổi thông tin, "
              "trang gọi lại mô hình (fold-in khoảng 0,5 giây) và cập nhật kết quả ngay, không cần tải lại trang.")
    bullets(doc, [
        "**Số đo**: tên, chiều cao, cân nặng, 3 vòng (không bắt buộc). Hiển thị ngay dáng người suy ra (vóc dáng, "
        "thể trạng, dáng 3 vòng, BMI). Dữ liệu nhập được kiểm tra ở cả trình duyệt và máy chủ: tên chỉ gồm chữ cái; "
        "chiều cao 130–200 cm, cân nặng 30–150 kg, vòng 1 60–150 cm, vòng 2 45–130 cm, vòng 3 60–160 cm; sai thì báo "
        "lỗi ngay dưới ô và không gọi mô hình.",
        "**Dịp mặc**: chọn một hoặc vài dịp (cưới hỏi, kỷ yếu, Tết, dạ tiệc, chụp ảnh); kết quả chỉ lấy trong các dịp này.",
        "**Mẫu thích**: mở hộp chọn (lọc theo dịp), chọn tối đa 5 mẫu; không bắt buộc.",
        "**Kết quả kiểu lookbook**: mẫu có xác suất cao nhất hiện ảnh lớn, kèm điểm phù hợp, lý do lấy từ dữ liệu "
        "(\"x khách thích mẫu bạn chọn cũng thuê mẫu này\") và **bộ phối hoàn chỉnh**: trang phục + 2 phụ kiện do mô "
        "hình chọn (mục 2.11), kèm tổng giá thuê cả set. 8 mẫu tiếp theo xếp bên dưới; bấm vào mẫu nào thì mẫu đó lên vị "
        "trí chính và mô hình tính bộ phối riêng cho nó. Cuối trang có phần thu gọn so sánh với gợi ý phổ biến.",
    ])
    para(doc, "Kiểm tra trên web: hai khách không chọn mẫu nào, chỉ khác số đo, nhận hai danh sách khác nhau. Khách "
              "150 cm, 42 kg nhận chủ yếu áo dài trắng (nhóm kỷ yếu); khách 168 cm, dáng đồng hồ cát nhận chủ yếu "
              "váy maxi, đầm (nhóm váy). Điều này cho thấy nhánh đặc trưng số đo thực sự tác động tới gợi ý.")

    doc.add_heading("4.8. Kiểm thử", 2)
    para(doc, "tests/smoke_test.py sinh dữ liệu giả có quy luật: khách chia thành 6 nhóm sở thích, mỗi nhóm "
              "thuê chủ yếu (85%) một nhóm trang phục. Bài kiểm tra chạy toàn bộ quy trình và yêu cầu: mọi mô "
              "hình phải vượt baseline phổ biến ít nhất 0,2 HR@10; điểm full-ranking không vượt điểm sampled; "
              "--full dùng hết dữ liệu; khách mới chọn 5 mẫu của một gu thì ít nhất 6/10 gợi ý fold-in thuộc gu đó; "
              "quy trình nhiều seed và vẽ biểu đồ chạy hết. Bài kiểm tra này đã phát hiện các lỗi thật mô tả ở "
              "Chương 6.")


def chapter5(doc, R):
    doc.add_heading("CHƯƠNG 5. KẾT QUẢ THỰC NGHIỆM", 1)
    doc.add_heading("5.1. Môi trường thực nghiệm", 2)
    para(doc, "Python 3.12, PyTorch (CPU), numpy, pandas. Máy tính cá nhân chạy Windows 11, không dùng GPU. "
              "Toàn bộ kết quả có thể tái lập bằng lệnh python src/run_experiments.py (xem Phụ lục).")

    tuned, tuning = R["tuned"], R["tuning"]
    doc.add_heading("5.2. Kết quả dò siêu tham số", 2)
    if tuned:
        rows = []
        for m, v in tuned.items():
            a = dict(zip(v["args"][::2], v["args"][1::2]))
            rows.append([NAMES.get(m, m), a.get("--lr", "-"), a.get("--weight-decay", "-"),
                         fmt(v["val_NDCG@10"]), v.get("best_epoch", "-")])
        table(doc, ["Mô hình", "Learning rate", "Weight decay", "NDCG@10 (val)", "Epoch tốt nhất"], rows,
              widths=[4.5, 3, 3, 3, 2.5], caption="Bảng 5.1. Cấu hình tốt nhất của từng mô hình trên validation")
        if tuning is not None:
            spread = tuning.groupby("model")["val_NDCG@10"].agg(["min", "max"])
            worst = spread.assign(r=spread["max"] - spread["min"]).sort_values("r").iloc[-1]
            para(doc, f"Siêu tham số ảnh hưởng đáng kể tới kết quả: với cùng một mô hình, NDCG@10 trên "
                      f"validation chênh nhau tới {worst['max'] - worst['min']:.4f} giữa cấu hình tốt nhất và "
                      f"tệ nhất ({NAMES.get(worst.name, worst.name)}). Điều này khẳng định việc dò riêng cho từng "
                      f"mô hình là cần thiết để so sánh công bằng.")
    else:
        para(doc, "[Chưa có kết quả dò siêu tham số - chạy run_experiments.py rồi sinh lại báo cáo]", italic=True)

    doc.add_heading("5.3. So sánh các mô hình", 2)
    S = R["summary"]
    main = S[S.group == "main"] if S is not None else None
    if main is not None and not main.empty:
        rows, best_i = [], {}
        for col in ("test_HR@10_mean", "test_NDCG@10_mean", "test_full_HR@10_mean", "test_full_NDCG@10_mean"):
            best_i[col] = main[col].idxmax()
        for idx, r in main.iterrows():
            cells = [NAMES.get(r["name"], r["name"])]
            for c in ("test_HR@10", "test_NDCG@10", "test_full_HR@10", "test_full_NDCG@10"):
                s = pm(r[f"{c}_mean"], r[f"{c}_std"])
                cells.append(f"**{s}**" if best_i[f"{c}_mean"] == idx else s)
            rows.append(cells)
        n_seed = int(main["test_HR@10_count"].max())
        table(doc, ["Mô hình", "HR@10", "NDCG@10", "HR@10 (full)", "NDCG@10 (full)"], rows,
              widths=[3.8, 3.1, 3.1, 3.1, 3.1], size=10,
              caption=f"Bảng 5.2. Kết quả trên tập test (trung bình ± độ lệch chuẩn qua {n_seed} seed; "
                      f"in đậm: tốt nhất)")
        figure(doc, os.path.join(R["fig"], "compare_models.png"),
               "Hình 5.1. So sánh các mô hình: đánh giá sampled (trái) và full-ranking (phải)")
        cost_table(doc, R)
        discussion_main(doc, main)
    else:
        para(doc, "[Chưa có kết quả - chạy run_experiments.py rồi sinh lại báo cáo]", italic=True)

    doc.add_heading("5.4. Ví dụ gợi ý cho một khách", 2)
    case_study(doc, R["run"])

    doc.add_heading("5.5. Quá trình huấn luyện", 2)
    figure(doc, os.path.join(R["fig"], "learning_curves.png"),
           "Hình 5.2. Train loss, validation loss và NDCG@10 validation theo epoch (seed 1)")
    para(doc, "Train loss giảm đều ở mọi mô hình, nhưng NDCG@10 trên validation chỉ tăng trong vài epoch đầu rồi "
              "chững lại hoặc giảm, trong khi train loss vẫn tiếp tục giảm. Đây là dấu hiệu điển hình của "
              "**overfitting** (Bài 4, tình huống A): mô hình bắt đầu ghi nhớ các cặp train thay vì học quy luật "
              "chung. Early stopping theo validation giữ lại trọng số ở thời điểm tốt nhất.")

    costumehub_results(doc)

    doc.add_heading("5.7. Ablation study", 2)
    res = R["results"]
    for group, title, label, fig_name, note in (
        ("layers", "Số tầng ẩn của MLP", "Số tầng ẩn", "ablation_layers.png",
         "Không có tầng ẩn (0 tầng), MLP chỉ là một nơ-ron tuyến tính trên vector nối hai embedding. Khi đó "
         "điểm của cặp (u, i) tách được thành tổng một phần của u và một phần của i, nên mô hình không biểu "
         "diễn được sự tương tác giữa khách và trang phục, chỉ học được độ \"dễ thuê\" của từng mẫu. Đây chính "
         "là giới hạn tuyến tính của perceptron đã gặp ở bài toán XOR."),
        ("dim", "Kích thước embedding GMF (NeuMF)", "Số chiều", "ablation_dim.png",
         "Embedding lớn hơn tăng khả năng biểu diễn nhưng cũng tăng số tham số và nguy cơ overfitting trên "
         "dữ liệu thưa."),
        ("neg", "Số mẫu âm mỗi mẫu dương (NeuMF)", "Số mẫu âm", "ablation_neg.png",
         "Nhiều mẫu âm hơn cho mô hình nhiều thông tin về những gì khách không chọn, đổi lại thời gian mỗi "
         "epoch tăng tuyến tính và dữ liệu càng mất cân bằng."),
    ):
        doc.add_heading(f"5.7.{list(('layers', 'dim', 'neg')).index(group) + 1}. {title}", 3)
        g = res[res.group == group] if res is not None else None
        if g is not None and not g.empty:
            rows = [[r["name"].split("_")[-1].lstrip("Ldneg"), fmt(r["test_HR@10"]), fmt(r["test_NDCG@10"]),
                     f"{int(r['params']):,}".replace(",", "."), r["best_epoch"]] for _, r in g.iterrows()]
            table(doc, [label, "HR@10", "NDCG@10", "Số tham số", "Epoch tốt nhất"], rows,
                  widths=[2.8, 3, 3, 3.5, 3], size=11)
            figure(doc, os.path.join(R["fig"], fig_name), f"Hình 5.{3 + ['layers', 'dim', 'neg'].index(group)}. "
                                                          f"Ảnh hưởng của {title.lower()}", 11)
        else:
            para(doc, "[Chưa có kết quả ablation]", italic=True)
        para(doc, note)


def cost_table(doc, R):
    res = R["results"]
    if res is None:
        return
    m = res[res.group == "main"].groupby("name", sort=False)[["params", "seconds", "best_epoch"]].mean()
    rows = [[NAMES.get(n, n), f"{int(r['params']):,}".replace(",", ".") if r["params"] else "0",
             f"{r['best_epoch']:.1f}".replace(".", ","), f"{r['seconds']:.0f}"] for n, r in m.iterrows()]
    table(doc, ["Mô hình", "Số tham số", "Epoch tốt nhất (TB)", "Thời gian train (giây, TB)"], rows,
          widths=[4.5, 3.5, 3.8, 4.2], size=11, caption="Bảng 5.3. Chi phí huấn luyện (CPU, trung bình qua các seed)")
    para(doc, "Phần lớn tham số nằm ở các bảng embedding (tỉ lệ với số khách và số trang phục), các tầng ẩn "
              "MLP chỉ chiếm vài nghìn tham số. Bản mở rộng thêm rất ít tham số (embedding 4 chiều cho mỗi giá "
              "trị phân loại) nhưng mỗi epoch chậm hơn vì phải tra cứu và nối thêm đặc trưng.")


def case_study(doc, run):
    """Ví dụ gợi ý thật cho một khách trong tập test, từ checkpoint NeuMF + đặc trưng (seed 1)."""
    ck = next((os.path.join(run, f) for f in ("neumf_f_s1.pt", "neumf_s1.pt") if os.path.exists(os.path.join(run, f))), None)
    if ck is None:
        para(doc, "[Chưa có checkpoint để minh họa]", italic=True)
        return
    import sys
    import numpy as np
    import torch
    sys.path.insert(0, os.path.join(ROOT, "src"))
    import data as D
    from train import load_checkpoint
    model, ckpt = load_checkpoint(ck)
    model.eval()
    a = ckpt["args"]
    df, um, im = D.load(a["data"], os.path.join(ROOT, a["path"]) if not os.path.isabs(a["path"]) else a["path"])
    ds = D.prepare(df, a["min_interactions"], a["data_seed"], um, im)
    val_item = dict(zip(ds.val[:, 0], ds.val[:, 1]))
    test_item = dict(zip(ds.test[:, 0], ds.test[:, 1]))
    cat = im["category"] if im is not None else None
    with torch.no_grad():
        for u in range(ds.n_users):           # khách đầu tiên có 4–8 lượt train và mẫu test lọt top 10
            if not 4 <= len(ds.train_pos[u]) <= 8:
                continue
            sc = model(torch.full((ds.n_items,), u), torch.arange(ds.n_items)).numpy()
            sc[list(ds.train_pos[u] | {val_item[u]})] = -np.inf
            top = np.argsort(-sc)[:10]
            if test_item[u] in top:
                break
    uid = ds.user_ids[u]
    prof = um.loc[uid] if um is not None else None
    name = "NeuMF + đặc trưng" if "neumf_f" in ck else "NeuMF"
    para(doc, f"Để minh họa, bảng dưới lấy một khách trong tập test (mã {uid}) và danh sách 10 trang phục mà mô "
              f"hình {name} (seed 1) gợi ý, sau khi loại các mẫu khách đã thuê trong train và mẫu validation. "
              "Khách được chọn là khách đầu tiên trong dữ liệu có 4–8 lượt thuê train và có mẫu thuê thật "
              "(test) nằm trong top 10. Đây là ví dụ được chọn để minh họa, không đại diện cho mọi khách; tỉ lệ "
              "chung được báo cáo ở Bảng 5.2.")
    if prof is not None:
        para(doc, f"Hồ sơ khách: dáng người {prof['body_type']}, cao {prof['height_in']:.0f} inch, nặng "
                  f"{prof['weight_lbs']:.0f} lbs, vòng ngực {prof['bust_band']:.0f}{prof['cup'] or ''}, "
                  f"{prof['age']:.0f} tuổi.".replace("nan", "không rõ"), indent=False)
    hist = [ds.item_ids[i] for i in ds.train_pos[u]]
    para(doc, "Đã thuê (train): " + ", ".join(f"{it} ({cat.get(it, '?')})" for it in hist) + ".", indent=False)
    rows = [[k + 1, ds.item_ids[i], cat.get(ds.item_ids[i], "?") if cat is not None else "-",
             f"{1 / (1 + np.exp(-sc[i])):.3f}".replace(".", ","),
             "**← khách thuê thật (test)**" if i == test_item[u] else ""] for k, i in enumerate(top)]
    table(doc, ["Hạng", "Mã trang phục", "Loại", "Xác suất ŷ", "Ghi chú"], rows, widths=[1.5, 3, 3, 3, 5.5],
          size=11, caption="Bảng 5.4. Top 10 gợi ý cho một khách")
    cats = [cat.get(ds.item_ids[i], "?") for i in top] if cat is not None else []
    if cats:
        from collections import Counter
        para(doc, "Các loại trang phục được gợi ý nhiều nhất: " + ", ".join(f"{c} ({k})" for c, k in
             Counter(cats).most_common(3)) + ". So sánh với lịch sử thuê ở trên cho thấy mô hình gợi ý theo "
             "đúng nhóm loại trang phục khách hay thuê, đồng thời đưa ra những mẫu cụ thể khách chưa thuê.")


def costumehub_results(doc):
    path = os.path.join(ROOT, "runs", "costumehub", "foldin_eval.csv")
    doc.add_heading("5.6. Gợi ý cho khách mới: fold-in và số đo", 2)
    if not os.path.exists(path):
        para(doc, "[Chưa có kết quả - chạy python src/foldin.py --eval]", italic=True)
        return
    E = pd.read_csv(path)
    n_users = int(E["so_khach"].max())
    para(doc, f"Thí nghiệm trên dữ liệu demo: giấu hẳn {n_users} khách mô phỏng (30%) khỏi lúc huấn luyện. Với mỗi "
              "khách, mô hình chỉ được biết số đo và k mẫu đầu tiên trong lịch sử (coi như khách chọn trên web), "
              "rồi phải đoán các lượt thuê còn lại. So sánh ba cách: gợi ý phổ biến, NeuMF fold-in không dùng số đo, "
              "và NeuMF fold-in có số đo. Độ đo Recall@10 và NDCG@10 trên toàn bộ 80 mẫu.")
    methods = list(dict.fromkeys(E["phuong_phap"]))
    rows = []
    for k, g in E.groupby("k_chon"):
        g = g.set_index("phuong_phap")
        best = g["Recall@10"].idxmax()
        rows.append([str(k)] + [(f"**{g.loc[m, 'Recall@10']:.3f}**" if m == best else f"{g.loc[m, 'Recall@10']:.3f}")
                                + f" / {g.loc[m, 'NDCG@10']:.3f}" for m in methods])
    table(doc, ["Số mẫu khách chọn (k)"] + methods, rows, widths=[3.4, 4.2, 4.2, 4.2], size=10,
          caption="Bảng 5.5. Gợi ý cho khách mới: Recall@10 / NDCG@10 (in đậm: tốt nhất)")
    g0 = E[E.k_chon == E.k_chon.min()].set_index("phuong_phap")
    gk = E[E.k_chon == E.k_chon.max()].set_index("phuong_phap")
    para(doc, f"Khi khách **chưa chọn mẫu nào** (k = 0), mô hình không có số đo chỉ còn biết khách \"điển hình\" "
              f"nên kém cả baseline phổ biến ({g0.loc[methods[1], 'Recall@10']:.3f} so với "
              f"{g0.loc[methods[0], 'Recall@10']:.3f}); thêm số đo thì đạt {g0.loc[methods[2], 'Recall@10']:.3f}, "
              f"cao nhất. Đây là bằng chứng số đo giúp đúng lúc cần nhất, khi khách mới chưa có thông tin nào khác. "
              f"Khách chọn càng nhiều mẫu, fold-in càng hiểu gu: với k = {int(E.k_chon.max())}, NeuMF có số đo đạt "
              f"{gk.loc[methods[2], 'Recall@10']:.3f}, gấp {gk.loc[methods[2], 'Recall@10'] / gk.loc[methods[0], 'Recall@10']:.1f} "
              f"lần baseline. Khi đã có vài mẫu yêu thích, lợi ích của số đo nhỏ lại vì lịch sử đã chứa phần lớn "
              "thông tin. Lưu ý quy luật số đo - gu trong dữ liệu demo là giả định do đề tài đặt ra, nên kết quả này "
              "chứng minh cơ chế hoạt động đúng; mức độ hữu ích của số đo trên dữ liệu thật được đo ở Rent the Runway "
              "(MLP / NeuMF + đặc trưng, Bảng 5.2).")

def discussion_main(doc, main):
    m = main.set_index("name")
    get = lambda n, c: m.loc[n, f"test_{c}_mean"] if n in m.index else float("nan")
    pop_h, pop_fh = get("pop", "HR@10"), get("pop", "full_HR@10")
    best = m["test_full_NDCG@10_mean"].idxmax()
    best_s = m["test_NDCG@10_mean"].idxmax()
    beat_pop = [NAMES[n] for n in m.index if n != "pop" and get(n, "full_NDCG@10") > get("pop", "full_NDCG@10")]
    lose_pop = [NAMES[n] for n in m.index if n != "pop" and get(n, "full_NDCG@10") <= get("pop", "full_NDCG@10")]

    doc.add_heading("Nhận xét", 3)
    para(doc, f"Mô hình tốt nhất theo NDCG@10 full-ranking là **{NAMES[best]}**; theo NDCG@10 sampled là "
              f"**{NAMES[best_s]}**." + (" Hai kiểu đánh giá cho cùng kết luận về mô hình tốt nhất."
                                         if best == best_s else
                                         " Hai kiểu đánh giá **không** cho cùng kết luận, đúng như cảnh báo của "
                                         "Krichene & Rendle (2020); vì vậy đề tài ưu tiên kết luận theo "
                                         "full-ranking, sát với cách website thực sự xếp hạng trên toàn bộ kho."))
    para(doc, f"Baseline độ phổ biến đạt HR@10 = {pop_h:.4f} (sampled) và {pop_fh:.4f} (full). Đây là mức khá "
              f"cao, phù hợp với phân tích đuôi dài ở Chương 3. "
              + (f"Các mô hình vượt được baseline theo full-ranking: {', '.join(beat_pop)}. " if beat_pop else "")
              + (f"Các mô hình **không** vượt được baseline: {', '.join(lose_pop)}. Trên dữ liệu thưa như thế "
                 f"này, phần lớn khách chỉ có 1–2 lượt thuê để học, nên mô hình chỉ dựa trên mã định danh khó "
                 f"học được sở thích riêng tốt hơn xu hướng chung." if lose_pop else ""))
    f_gain = [(base, ext) for base, ext in (("mlp", "mlp_f"), ("neumf", "neumf_f")) if base in m.index and ext in m.index]
    if f_gain:
        parts = []
        for base, ext in f_gain:
            d = get(ext, "full_NDCG@10") - get(base, "full_NDCG@10")
            rel = d / get(base, "full_NDCG@10") if get(base, "full_NDCG@10") else float("nan")
            parts.append(f"{NAMES[ext]} so với {NAMES[base]}: {d:+.4f} NDCG@10 full ({rel:+.1%})")
        para(doc, "Về phần mở rộng đặc trưng số đo: " + "; ".join(parts) + ". "
                  + ("Thông tin vóc dáng giúp mô hình cải thiện, đặc biệt có ý nghĩa với khách có ít lịch sử."
                     if all(get(e, "full_NDCG@10") > get(b, "full_NDCG@10") for b, e in f_gain) else
                     "Đặc trưng số đo chưa giúp cải thiện rõ rệt trong mọi trường hợp. Một nguyên nhân có thể "
                     "là đặc trưng khách chỉ mô tả vóc dáng, trong khi lựa chọn trang phục còn phụ thuộc nhiều "
                     "vào dịp sử dụng và gu thẩm mỹ."))
    if "neumf_pre" in m.index and "neumf" in m.index:
        d = get("neumf_pre", "full_NDCG@10") - get("neumf", "full_NDCG@10")
        para(doc, f"Pre-training NeuMF từ GMF và MLP {'cải thiện' if d > 0 else 'không cải thiện'} kết quả "
                  f"({d:+.4f} NDCG@10 full) so với NeuMF khởi tạo ngẫu nhiên"
                  + (", phù hợp với nhận định của bài báo gốc." if d > 0 else
                     ". Khác với bài báo gốc (dùng MovieLens, dày hơn nhiều), trên dữ liệu thưa này GMF và MLP "
                     "riêng lẻ overfit sớm nên trọng số khởi tạo không còn nhiều lợi thế."))
    para(doc, "Độ lệch chuẩn giữa các seed cho biết mức tin cậy của các so sánh: nếu chênh lệch giữa hai mô hình "
              "nhỏ hơn độ lệch chuẩn thì chưa thể kết luận mô hình nào tốt hơn.")


def chapter6(doc):
    doc.add_heading("CHƯƠNG 6. CÁC VẤN ĐỀ GẶP PHẢI VÀ CÁCH XỬ LÝ", 1)
    para(doc, "Phần này ghi lại các lỗi thực tế trong quá trình làm đề tài. Nhiều lỗi trùng với các tình huống "
              "đã thảo luận ở Bài 4 của môn học.")
    table(doc, ["Vấn đề", "Nguyên nhân", "Cách xử lý"], [
        ["MLP cho HR@10 = 0, tệ hơn gợi ý ngẫu nhiên",
         "100% nơ-ron ReLU ở tầng ẩn cuối \"chết\" (luôn ra 0), đầu ra là hằng số cho mọi cặp (u, i) "
         "(Bài 4: khi nào ReLU ngừng cập nhật?)",
         "Khởi tạo Xavier/Glorot cho lớp Linear, bias = 0"],
        ["MLP kẹt ở loss ≈ 0,5, early stopping dừng ở epoch 1",
         "Embedding khởi tạo N(0; 0,01) quá nhỏ, tín hiệu qua 3 tầng ẩn gần bằng 0, gradient tới embedding "
         "rất nhỏ (Bài 4, tình huống C: gradient gần 0 ở lớp đầu)",
         "Embedding MLP khởi tạo N(0; 0,05). GMF giữ 0,01 vì thử nghiệm cho thấy GMF tốt nhất ở mức đó"],
        ["GMF overfit từ epoch 4", "Nhiều tham số, dữ liệu thưa (Bài 4, tình huống A)",
         "Early stopping theo validation, dò weight decay"],
        ["Kết quả sơ bộ: GMF thua baseline phổ biến",
         "Dùng chung siêu tham số cho mọi mô hình; dữ liệu đuôi dài",
         "Dò siêu tham số riêng từng mô hình trên validation"],
        ["Kết quả dao động giữa các lần chạy", "Chỉ chạy 1 seed", "3 seed, báo cáo trung bình ± độ lệch chuẩn"],
        ["Đánh giá sampled có thể sai lệch", "99 mẫu âm ngẫu nhiên đa số là mẫu ít phổ biến, dễ xếp hạng",
         "Báo cáo thêm đánh giá full-ranking"],
        ["Mô hình cho web bỏ mất 2 lượt thuê mới nhất", "Leave-one-out giữ lại để đánh giá",
         "Chế độ --full gộp toàn bộ dữ liệu khi train cho web"],
        ["Khách mới không có embedding", "NCF chỉ biết khách có trong dữ liệu huấn luyện",
         "Fold-in: giữ nguyên mô hình, chỉ học vector khách mới bằng BCE"],
        ["Fold-in báo lỗi \"không có gradient\"", "Bọc cả bước tối ưu trong torch.no_grad()",
         "Chỉ tắt gradient ở bước chấm điểm cuối"],
        ["Mẫu chưa ai thuê không bao giờ được gợi ý", "Mô hình chỉ biết các mẫu đã có tương tác",
         "Đưa mọi mẫu vào mô hình, chấm điểm qua đặc trưng trang phục"],
        ["Website chỉ có 1 khách có lịch sử", "Website đang ở giai đoạn demo",
         "Khách mô phỏng có gu và số đo, sinh trong dự án, không ghi vào website"],
    ], widths=[4.2, 6.3, 5.5], size=10, caption="Bảng 6.1. Các vấn đề và cách xử lý")


def chapter7(doc):
    doc.add_heading("CHƯƠNG 7. KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN", 1)
    doc.add_heading("7.1. Kết quả đạt được", 2)
    bullets(doc, [
        "Trình bày cơ sở lý thuyết của NCF và chỉ ra mối liên hệ trực tiếp với kiến thức môn học: embedding là "
        "lớp tuyến tính, GMF tương ứng perceptron đơn, MLP cần tầng ẩn vì cùng lý do với bài toán XOR, huấn "
        "luyện bằng BCE, lan truyền ngược, mini-batch, early stopping.",
        "Cài đặt đầy đủ GMF, MLP, NeuMF, pre-training và bản mở rộng dùng đặc trưng số đo khách hàng.",
        "Xây dựng quy trình đánh giá công bằng và tái lập được: chia theo thời gian, dò siêu tham số riêng, "
        "nhiều seed, hai kiểu đánh giá, ablation, kiểm thử tự động.",
        "Giải quyết khách mới bằng fold-in kết hợp số đo, gợi ý phụ kiện phối cùng, và xây dựng web demo; thí "
        "nghiệm cho thấy số đo giúp rõ nhất khi khách chưa chọn mẫu nào.",
    ])
    doc.add_heading("7.2. Hạn chế", 2)
    bullets(doc, [
        "Khách mới được xử lý bằng fold-in, nhưng **mẫu mới** thêm vào kho sau lần train phải train lại mới "
        "có embedding.",
        "Quy luật số đo - gu trong dữ liệu demo là giả định; web demo chưa được đánh giá trên khách thật.",
        "Chưa dùng phản hồi vừa size (fit), văn bản đánh giá và hình ảnh trang phục.",
        "Mô hình phải train lại thủ công khi có dữ liệu mới.",
    ])
    doc.add_heading("7.3. Hướng phát triển", 2)
    bullets(doc, [
        "Dùng đặc trưng trang phục để tính embedding cho mẫu mới (fold-in phía trang phục).",
        "Dùng trường fit (vừa / chật / rộng) để gợi ý cả **size** phù hợp, không chỉ mẫu.",
        "Thêm đặc trưng ảnh trang phục (CNN) và văn bản đánh giá.",
        "Thử các mô hình mới hơn như LightGCN, mô hình tuần tự (SASRec).",
        "Đặt lịch train lại hằng đêm và đo hiệu quả trên website bằng A/B testing (tỉ lệ nhấp, tỉ lệ thuê).",
    ])


def references(doc):
    doc.add_heading("TÀI LIỆU THAM KHẢO", 1)
    refs = [
        "He, X., Liao, L., Zhang, H., Nie, L., Hu, X., & Chua, T.-S. (2017). Neural Collaborative Filtering. "
        "Proceedings of the 26th International Conference on World Wide Web (WWW), 173–182.",
        "Rendle, S., Krichene, W., Zhang, L., & Anderson, J. (2020). Neural Collaborative Filtering vs. Matrix "
        "Factorization Revisited. Proceedings of the 14th ACM Conference on Recommender Systems (RecSys), 240–248.",
        "Krichene, W., & Rendle, S. (2020). On Sampled Metrics for Item Recommendation. Proceedings of the 26th "
        "ACM SIGKDD Conference on Knowledge Discovery & Data Mining, 1748–1757.",
        "Misra, R., Wan, M., & McAuley, J. (2018). Decomposing Fit Semantics for Product Size Recommendation in "
        "Metric Spaces. Proceedings of the 12th ACM Conference on Recommender Systems (RecSys), 422–426.",
        "Koren, Y., Bell, R., & Volinsky, C. (2009). Matrix Factorization Techniques for Recommender Systems. "
        "Computer, 42(8), 30–37.",
        "Glorot, X., & Bengio, Y. (2010). Understanding the Difficulty of Training Deep Feedforward Neural "
        "Networks. Proceedings of AISTATS, 249–256.",
        "Kingma, D. P., & Ba, J. (2015). Adam: A Method for Stochastic Optimization. ICLR.",
        "Goodfellow, I., Bengio, Y., & Courville, A. (2016). Deep Learning. MIT Press.",
        "Tài liệu môn Học máy nâng cao: Bài 1 (Tổng quan học máy và học sâu), Bài 2 (Mô hình nơ-ron và thuật "
        "toán perceptron), Bài 3 (Perceptron với AND, OR, NOT và XOR), Bài 4 (MLP và lan truyền ngược).",
    ]
    for i, r in enumerate(refs, 1):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.left_indent = Cm(0.8)
        p.paragraph_format.first_line_indent = Cm(-0.8)
        add_rich(p, f"[{i}]  {r}")


def appendix(doc):
    doc.add_heading("PHỤ LỤC. HƯỚNG DẪN CÀI ĐẶT VÀ CHẠY", 1)
    para(doc, "Mã nguồn đầy đủ nằm trong thư mục dự án; README.md mô tả chi tiết. Các lệnh chính:")
    for title, lines in (
        ("Cài đặt", ["python -m venv .venv", ".venv\\Scripts\\activate",
                     "pip install torch --index-url https://download.pytorch.org/whl/cpu",
                     "pip install -r requirements.txt", "python tests/smoke_test.py"]),
        ("Thực nghiệm (đặt renttherunway_final_data.json.gz vào data/)",
         ["python src/data_stats.py --data rtr --path data/renttherunway_final_data.json.gz --out runs/rtr",
          "python src/run_experiments.py --data rtr --path data/renttherunway_final_data.json.gz",
          "python src/plots.py --run runs/rtr", "python report/build_report.py"]),
        ("Web demo",
         ["python src/export_costumehub.py", "python src/simulate_customers.py",
          "python src/train.py --data costumehub --path data/costumehub_sim.csv --model neumf_f "
          "--min-interactions 2 --full --epochs 10 --lr 0.005 --weight-decay 1e-5 --save runs/web.pt",
          "python src/foldin.py --eval", "python web/app.py   (mở http://127.0.0.1:5000)"]),
    ):
        p = doc.add_paragraph()
        set_font(p.add_run(title), 13, bold=True)
        for ln in lines:
            q = doc.add_paragraph()
            q.paragraph_format.left_indent = Cm(0.8)
            q.paragraph_format.space_after = Pt(0)
            r = q.add_run(ln)
            r.font.name = "Consolas"
            r.font.size = Pt(10)


def footer_page_numbers(doc):
    for s in doc.sections:
        p = s.footer.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        field(p, "PAGE", "1")


# ====================================================================== main

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--run", default=os.path.join(ROOT, "runs", "rtr"))
    p.add_argument("--out", default=os.path.join(ROOT, "report", "BaoCao_HocMayNangCao_NCF.docx"))
    a = p.parse_args()

    R = load_results(a.run)
    fig_dir = os.path.join(ROOT, "report", "figures")
    os.makedirs(fig_dir, exist_ok=True)
    fig_arch = os.path.join(fig_dir, "neumf_architecture.png")
    draw_architecture(fig_arch)

    doc = Document()
    setup(doc)
    cover(doc)
    toc(doc)
    abbreviations(doc)
    chapter1(doc)
    chapter2(doc, fig_arch)
    worked_example(doc)
    foldin_theory(doc)
    chapter3(doc, R)
    chapter4(doc, R)
    chapter5(doc, R)
    chapter6(doc)
    chapter7(doc)
    references(doc)
    appendix(doc)
    footer_page_numbers(doc)
    doc.save(a.out)
    missing = [k for k in ("stats", "tuned", "summary", "results") if R[k] is None]
    print("Đã ghi", a.out)
    if missing:
        print("Chưa có kết quả:", ", ".join(missing), "- báo cáo có chỗ trống, chạy lại sau khi có số liệu.")


if __name__ == "__main__":
    main()
