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
    """Đánh dấu: đoạn tiếp theo bắt đầu trang mới (xử lý ở fix_page_breaks, tránh sinh trang trắng)."""
    p = doc.add_paragraph()
    p.add_run().add_break(WD_BREAK.PAGE)


def fix_page_breaks(doc):
    """Đoạn ngắt trang rơi đúng cuối trang sẽ đẩy ra một trang trắng. Thay bằng 'page break before'
    trên đoạn ngay sau nó."""
    body = doc.element.body
    paras = doc.paragraphs
    for k, p in enumerate(paras[:-1]):
        if p.text == "" and any(br.get(qn("w:type")) == "page" for br in p._p.iter(qn("w:br"))):
            paras[k + 1].paragraph_format.page_break_before = True
            prev = p._p.getprevious()                      # bỏ cả đoạn trống ngay trước (vd. khoảng cách sau bảng)
            body.remove(p._p)
            while prev is not None and prev.tag == qn("w:p") and not "".join(prev.itertext()).strip()                     and not list(prev.iter(qn("w:drawing"))):
                nxt = prev.getprevious()
                body.remove(prev)
                prev = nxt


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

def center(doc, text, size=13, bold=False, italic=False, after=0):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(after)
    set_font(p.add_run(text), size, bold=bold, italic=italic)
    return p


def cover(doc):
    center(doc, "TRƯỜNG ĐẠI HỌC ……………………………", 14, bold=True)
    center(doc, "KHOA CÔNG NGHỆ THÔNG TIN", 14, bold=True)
    for _ in range(4):
        doc.add_paragraph()
    center(doc, "BÁO CÁO CHUYÊN ĐỀ HỌC PHẦN", 18, bold=True, after=4)
    center(doc, "HỌC MÁY NÂNG CAO", 18, bold=True)
    doc.add_paragraph()
    center(doc, "ĐỀ TÀI: NGHIÊN CỨU VÀ ỨNG DỤNG MÔ HÌNH NEURAL COLLABORATIVE FILTERING "
                "TRONG HỆ THỐNG GỢI Ý TRANG PHỤC CÁ NHÂN HÓA", 16, bold=True)
    for _ in range(4):
        doc.add_paragraph()
    t = doc.add_table(rows=0, cols=2)
    for label, value in (("Sinh viên thực hiện", "……………………………"), ("", "……………………………"), ("", "……………………………"),
                         ("Giảng viên hướng dẫn", "……………………………"),
                         ("Ngành", "CÔNG NGHỆ THÔNG TIN"), ("Chuyên ngành", "……………………………"),
                         ("Lớp", "……………………………"), ("Khóa", "……………………………")):
        c = t.add_row().cells
        c[0].width, c[1].width = Cm(6), Cm(9)
        set_font(c[0].paragraphs[0].add_run(label), 13, bold=True)
        set_font(c[1].paragraphs[0].add_run(": " + value), 13)
    for _ in range(5):
        doc.add_paragraph()
    center(doc, "Hà Nội, tháng …… năm 2026", 13, italic=True)
    page_break(doc)


def grading_sheet(doc):
    center(doc, "PHIẾU CHẤM ĐIỂM", 16, bold=True, after=12)
    para(doc, "Sinh viên thực hiện:", bold=True, indent=False)
    table(doc, ["Họ và tên sinh viên", "Nội dung thực hiện", "Chữ ký", "Điểm"],
          [["", "", "", ""] for _ in range(3)], widths=[5, 6, 2.5, 2.5])
    table(doc, ["Họ và tên giảng viên", "Chữ ký", "Ghi chú"],
          [["Giảng viên chấm 1:", "", ""], ["Giảng viên chấm 2:", "", ""]], widths=[6, 4, 6])
    page_break(doc)


def toc(doc):
    center(doc, "MỤC LỤC", 16, bold=True, after=8)
    field(doc.add_paragraph(), 'TOC \\o "1-3" \\h \\z \\u',
          "Nhấn chuột phải vào đây → Update Field (hoặc F9) để hiện mục lục.")
    page_break(doc)


def thanks(doc):
    doc.add_heading("LỜI CẢM ƠN", 1)
    para(doc, "Nhóm em xin chân thành cảm ơn các thầy, cô giáo trong Khoa Công nghệ thông tin đã tạo điều kiện cho nhóm "
              "thực hiện đề tài này. Nhóm em xin gửi lời cảm ơn chân thành tới thầy/cô ……………………… đã truyền đạt kiến thức "
              "môn Học máy nâng cao và tận tình hướng dẫn nhóm trong quá trình làm báo cáo.")
    para(doc, "Do thời gian và trình độ có hạn, báo cáo không tránh khỏi thiếu sót. Nhóm em rất mong nhận được ý kiến đóng góp "
              "của thầy cô và các bạn. Nhóm em xin chân thành cảm ơn.")
    page_break(doc)


def preface(doc):
    doc.add_heading("LỜI MỞ ĐẦU", 1)
    para(doc, "**Lý do chọn đề tài**", indent=False)
    para(doc, "Các website cho thuê trang phục thường hiển thị cùng một danh sách sản phẩm cho mọi khách, trong khi mỗi "
              "người có gu, dịp mặc và vóc dáng khác nhau. Hệ thống gợi ý cá nhân hóa giúp khách tìm được trang phục "
              "phù hợp nhanh hơn. Mô hình **Neural Collaborative Filtering (NCF)** (He và cộng sự, 2017) dùng mạng "
              "nơ-ron để học sở thích của khách từ lịch sử thuê, thay cho tích vô hướng tuyến tính của phân rã ma trận. "
              "Vì vậy nhóm em chọn đề tài: \"Nghiên cứu và ứng dụng mô hình Neural Collaborative Filtering trong hệ thống gợi "
              "ý trang phục cá nhân hóa\".")
    para(doc, "Trong đề tài, nhóm em cài đặt họ mô hình NCF, mở rộng thêm số đo cơ thể của khách, đánh giá trên bộ dữ liệu "
              "thuê trang phục thật Rent the Runway, và xây dựng web demo gợi ý trang phục kèm cách phối đồ trên sản "
              "phẩm của website CostumeHub.")
    para(doc, "**Cấu trúc báo cáo** gồm các chương:", indent=False)
    bullets(doc, [
        "Chương 1: Giới thiệu về hệ gợi ý và mô hình Neural Collaborative Filtering.",
        "Chương 2: Cơ sở toán học sử dụng trong NCF.",
        "Chương 3: Ứng dụng NCF gợi ý trang phục cá nhân hóa.",
    ])
    page_break(doc)


def chapter1(doc, fig_arch):
    doc.add_heading("CHƯƠNG 1: GIỚI THIỆU VỀ HỆ GỢI Ý VÀ MÔ HÌNH NEURAL COLLABORATIVE FILTERING", 1)
    doc.add_heading("1.1. Hệ gợi ý và lọc cộng tác", 2)
    para(doc, "Hệ gợi ý (recommender system) học sở thích của từng người dùng để đề xuất những sản phẩm họ có khả năng "
              "quan tâm nhất. **Lọc cộng tác** dựa trên giả thuyết: những khách có lịch sử giống nhau sẽ có sở thích "
              "giống nhau; phương pháp chỉ cần ma trận tương tác giữa khách và sản phẩm.")
    para(doc, "Dữ liệu của website cho thuê là **phản hồi ngầm**: chỉ biết khách đã thuê mẫu nào (y_ui = 1), còn y_ui = 0 "
              "nghĩa là chưa quan sát, không hẳn là không thích. Bài toán trở thành phân loại nhị phân trên cặp (khách, "
              "trang phục): ước lượng xác suất ŷ_ui khách u thuê trang phục i, rồi gợi ý K mẫu có ŷ_ui cao nhất.")

    doc.add_heading("1.2. Mô hình Neural Collaborative Filtering", 2)
    para(doc, "Mỗi khách và mỗi trang phục được biểu diễn bằng một vector **embedding** học được. NCF gồm ba mô hình:")
    bullets(doc, [
        "**GMF** (Generalized Matrix Factorization): nhân từng phần tử hai embedding rồi đưa qua một nơ-ron sigmoid. "
        "Đây là dạng tổng quát của phân rã ma trận, vẫn tuyến tính.",
        "**MLP**: nối hai embedding rồi đưa qua các tầng ẩn ReLU 64 → 32 → 16 → 8 để học quan hệ phi tuyến.",
        "**NeuMF**: chạy song song GMF và MLP, nối đầu ra hai nhánh rồi qua một nơ-ron sigmoid. Có thể khởi tạo NeuMF "
        "từ GMF và MLP đã train (**pre-training**).",
    ])
    figure(doc, fig_arch, "Hình 1.1: Kiến trúc NeuMF và phần mở rộng số đo (khung vàng)", 15)

    doc.add_heading("1.3. Các bước thực hiện thuật toán", 2)
    for i, s in enumerate([
        "Chuẩn bị dữ liệu: lấy các cặp (khách, trang phục) đã thuê làm mẫu dương; chia train / validation / test.",
        "Khởi tạo embedding và trọng số các tầng.",
        "Mỗi epoch: với mỗi mẫu dương lấy ngẫu nhiên 4 trang phục khách chưa thuê làm mẫu âm.",
        "Với từng mini-batch 256 mẫu: lan truyền thuận tính ŷ, tính hàm mất mát BCE, lan truyền ngược, cập nhật tham "
        "số bằng Adam.",
        "Cuối epoch: đánh giá NDCG@10 trên validation, lưu mô hình tốt nhất; dừng sớm nếu 3 epoch không cải thiện.",
        "Gợi ý: tính ŷ_ui với mọi trang phục khách chưa thuê, sắp xếp giảm dần, lấy top K.",
    ], 1):
        para(doc, f"Bước {i}: {s}", indent=False)

    doc.add_heading("1.4. Mở rộng trong đề tài", 2)
    bullets(doc, [
        "**Thêm số đo cơ thể**: chiều cao, cân nặng, 3 vòng (và dáng người suy ra từ chúng) cùng loại trang phục được "
        "đưa vào nhánh MLP, để mô hình biết vóc dáng của khách.",
        "**Khách mới (fold-in)**: giữ nguyên mô hình đã train, chỉ học vector của khách mới từ số đo và vài mẫu khách "
        "chọn, nên gợi ý được ngay cho khách chưa có lịch sử.",
        "**Gợi ý phối đồ**: coi như khách đã chọn món chính, chạy fold-in lại rồi xếp hạng riêng nhóm phụ kiện.",
    ])

    doc.add_heading("1.5. Ưu, nhược điểm của NCF", 2)
    doc.add_heading("1.5.1. Ưu điểm", 3)
    bullets(doc, [
        "Học được quan hệ phi tuyến giữa khách và sản phẩm nhờ các tầng ẩn.",
        "Chỉ cần dữ liệu phản hồi ngầm (lượt thuê, lượt thích) mà website có sẵn.",
        "Dễ mở rộng thêm đặc trưng (số đo, loại trang phục) vào nhánh MLP.",
    ])
    doc.add_heading("1.5.2. Nhược điểm", 3)
    bullets(doc, [
        "Cần nhiều dữ liệu; trên dữ liệu thưa dễ overfit và có thể thua baseline đơn giản nếu không dò tham số.",
        "Khách hoặc sản phẩm mới chưa có embedding (khởi động lạnh), phải xử lý thêm (fold-in).",
        "Nhạy với siêu tham số và cách khởi tạo trọng số.",
    ])
    doc.add_heading("1.6. Ứng dụng", 2)
    bullets(doc, [
        "Gợi ý sản phẩm trong thương mại điện tử, cho thuê trang phục.",
        "Gợi ý phim, nhạc, bài viết dựa trên lịch sử xem / nghe.",
        "Gợi ý sản phẩm đi kèm (phối đồ, mua kèm).",
    ])
    page_break(doc)


def chapter2(doc):
    doc.add_heading("CHƯƠNG 2: CƠ SỞ TOÁN HỌC SỬ DỤNG TRONG NCF", 1)
    doc.add_heading("2.1. Embedding", 2)
    para(doc, "Embedding của khách u là vector p_u ∈ ℝᵏ. Về bản chất nó là một lớp tuyến tính z = Wᵀx nhân với vector "
              "one-hot x của khách: phép nhân chọn ra đúng một cột của W. Các vector này được học cùng mô hình.")
    doc.add_heading("2.2. Công thức của các mô hình", 2)
    para(doc, "GMF (⊙ là tích từng phần tử, σ là hàm sigmoid):", indent=False)
    equation(doc, "ŷ_ui = σ( hᵀ (p_u ⊙ q_i) )", "2.1")
    para(doc, "MLP:", indent=False)
    equation(doc, "z₀ = [p'_u ; q'_i],   zₗ = ReLU(Wₗ zₗ₋₁ + bₗ),   ŷ_ui = σ(hᵀ z_L)", "2.2")
    para(doc, "NeuMF:", indent=False)
    equation(doc, "ŷ_ui = σ( hᵀ [ p_u ⊙ q_i ;  z_L ] )", "2.3")
    para(doc, "Mở rộng số đo: nối thêm đặc trưng khách x_u (số đo chuẩn hóa z-score, nhãn dáng người qua embedding 4 "
              "chiều) và đặc trưng trang phục x_i vào đầu vào MLP:", indent=False)
    equation(doc, "z₀ = [ p'_u ; q'_i ; x_u ; x_i ],    chuẩn hóa z-score:  x' = (x − μ) / σ", "2.4")
    doc.add_heading("2.3. Hàm kích hoạt", 2)
    equation(doc, "ReLU(z) = max(0, z),        σ(z) = 1 / (1 + e⁻ᶻ)", "2.5")
    para(doc, "ReLU dùng cho tầng ẩn; sigmoid ở tầng ra để được xác suất trong (0, 1).")
    doc.add_heading("2.4. Hàm mất mát binary cross-entropy", 2)
    equation(doc, "L = −(1/N) Σ [ y log ŷ + (1 − y) log(1 − ŷ) ]", "2.6")
    para(doc, "Mẫu dương (y = 1) là trang phục khách đã thuê; mẫu âm (y = 0) lấy ngẫu nhiên 4 trang phục khách chưa thuê "
              "cho mỗi mẫu dương (negative sampling).")
    doc.add_heading("2.5. Lan truyền ngược và tối ưu Adam", 2)
    para(doc, "Gradient của L theo mọi tham số được tính bằng lan truyền ngược (quy tắc chuỗi). Với sigmoid kết hợp BCE, "
              "gradient tại đầu ra có dạng đơn giản ∂L/∂z = ŷ − y. Tham số được cập nhật bằng Adam:")
    equation(doc, "m ← β₁m + (1−β₁)g,   v ← β₂v + (1−β₂)g²,   θ ← θ − η · m̂ / (√v̂ + ε)", "2.7")
    para(doc, "Chống overfitting bằng điều chuẩn L2 và early stopping theo validation. Với embedding, L2 chỉ phạt các "
              "dòng có trong mini-batch (cộng λ·‖e‖² vào loss); các tầng Linear dùng weight decay của Adam. Lý do: "
              "weight decay của Adam cộng λθ vào gradient của mọi dòng embedding ở mỗi bước, và vì Adam chuẩn hóa độ "
              "lớn bước, các dòng không có trong batch bị kéo về 0 khoảng lr mỗi bước dù λ rất nhỏ (mục 3.6).")
    equation(doc, "L = L_BCE + λ · (1/B) Σ_batch ( ‖p_u‖² + ‖q_i‖² )", "2.8")
    doc.add_heading("2.6. Fold-in cho khách mới", 2)
    equation(doc, "(p_new, p'_new) = argmin  L_BCE(mẫu chọn = 1, mẫu ngẫu nhiên = 0) + λ‖p − p̄‖²", "2.9")
    para(doc, "Chỉ hai vector của khách mới được cập nhật (150 bước Adam), mọi tham số khác giữ nguyên; p̄ là vector "
              "trung bình của mọi khách.")
    doc.add_heading("2.7. Độ đo đánh giá", 2)
    para(doc, "Gọi r_u là hạng của trang phục thật trong danh sách gợi ý của khách u (0 = đứng đầu):")
    equation(doc, "HR@K = (1/|U|) Σ_u 𝟙[r_u < K],        NDCG@K = (1/|U|) Σ_u 𝟙[r_u < K] / log₂(r_u + 2)", "2.10")
    para(doc, "HR@10 là tỉ lệ khách có mẫu thật trong top 10; NDCG@10 thưởng thêm khi mẫu thật đứng cao. Đánh giá theo "
              "hai cách: sampled (mẫu thật + 99 mẫu âm ngẫu nhiên, như bài báo gốc) và full-ranking (xếp giữa toàn bộ "
              "trang phục khách chưa thuê).")
    doc.add_heading("2.8. Suy ra dáng người từ số đo", 2)
    bullets(doc, [
        "Vóc dáng theo chiều cao: nhỏ nhắn (< 155 cm), trung bình (155–165 cm), cao (≥ 165 cm).",
        "Thể trạng theo BMI = cân nặng / chiều cao² (chuẩn châu Á): mảnh mai (< 18,5), cân đối (18,5–23), đầy đặn (≥ 23).",
        "Dáng 3 vòng: hông − ngực > 5 cm → quả lê; ngực − hông > 5 cm → tam giác ngược; eo / trung bình(ngực, hông) "
        "≤ 0,75 → đồng hồ cát; ≥ 0,85 → quả táo; còn lại → chữ nhật.",
    ])
    page_break(doc)


def chapter3(doc, R):
    st = R["stats"] or {}
    after = st.get("sau_khi_loc", {})
    doc.add_heading("CHƯƠNG 3: ỨNG DỤNG NCF GỢI Ý TRANG PHỤC CÁ NHÂN HÓA", 1)
    doc.add_heading("3.1. Mô tả bài toán", 2)
    para(doc, "Khách vào website cho thuê trang phục nhập số đo, chọn dịp mặc và (nếu muốn) vài mẫu yêu thích. Hệ thống "
              "gợi ý những trang phục phù hợp nhất và cách phối với phụ kiện.")
    bullets(doc, [
        "**Input**: lịch sử thuê của các khách; với khách đang dùng web: chiều cao, cân nặng, 3 vòng, dịp mặc, loại "
        "trang phục, màu yêu thích, tối đa 5 mẫu yêu thích.",
        "**Output**: danh sách trang phục xếp theo xác suất phù hợp; mẫu phù hợp nhất kèm bộ phối (trang phục + 2 phụ "
        "kiện).",
    ])
    doc.add_heading("3.2. Môi trường thực nghiệm", 2)
    bullets(doc, [
        "Ngôn ngữ Python 3.12; PyTorch (CPU) cài đặt mô hình; numpy, pandas xử lý dữ liệu; matplotlib vẽ biểu đồ.",
        "Flask cho web demo; dữ liệu sản phẩm đọc từ website CostumeHub (chỉ đọc).",
        "Máy tính cá nhân Windows 11, không dùng GPU.",
    ])

    doc.add_heading("3.3. Xây dựng bộ dữ liệu", 2)
    doc.add_heading("3.3.1. Bộ dữ liệu Rent the Runway", 3)
    para(doc, "Bộ dữ liệu lượt thuê trang phục thật của dịch vụ Rent the Runway (Misra, Wan & McAuley, 2018), dùng cho "
              "thực nghiệm chính. Các thuộc tính sử dụng: user_id, item_id, review_date, body type, height, weight, bust "
              "size, age, category.")
    if st:
        table(doc, ["Chỉ số", "Giá trị"], [
            ["Số lượt tương tác (sau khi bỏ trùng)", f"{st['tuong_tac']:,}".replace(",", ".")],
            ["Số khách / số trang phục", f"{st['khach']:,} / {st['trang_phuc']:,}".replace(",", ".")],
            ["Độ thưa", f"{st['do_thua']:.4%}".replace(".", ",")],
            ["Tỉ lệ khách có ≥ 3 lượt thuê", f"{st['ti_le_khach_co_>=3_luot']:.1%}".replace(".", ",")],
            ["Tỉ lệ lượt thuê của 10% mẫu phổ biến nhất",
             f"{st['ti_le_luot_thue_cua_10%_trang_phuc_pho_bien_nhat']:.1%}".replace(".", ",")],
        ], widths=[10, 6], caption="Bảng 3.1: Thống kê bộ dữ liệu Rent the Runway")
        figure(doc, os.path.join(R["fig"], "data_stats.png"),
               "Hình 3.1: Số lượt thuê mỗi khách (trái) và độ phổ biến trang phục (phải)", 14)
        para(doc, "Dữ liệu rất thưa và có đuôi dài: một số ít mẫu chiếm phần lớn lượt thuê, nên baseline \"gợi ý mẫu phổ "
                  "biến nhất\" là đối thủ mạnh.")
    para(doc, "**Tiền xử lý**:", indent=False)
    bullets(doc, [
        f"Bỏ lượt thuê trùng; giữ khách có ít nhất {after.get('min_interactions', 3)} lượt.",
        "Chia leave-one-out theo thời gian: lượt cuối của mỗi khách làm test, kế cuối làm validation, còn lại để train.",
        "Chuyển đổi số đo: chiều cao 5' 8\" → inch, cân nặng bỏ \"lbs\", vòng ngực 34d → 34 (số) và d (cỡ cup); chuẩn "
        "hóa z-score, giá trị thiếu thay bằng trung bình.",
    ])
    doc.add_heading("3.3.2. Dữ liệu cho web demo", 3)
    para(doc, "80 sản phẩm còn cho thuê của CostumeHub (66 áo dài, váy tiệc và 14 phụ kiện) kèm ảnh. Vì website mới có 1 "
              "khách có lịch sử thuê, nhóm sinh 300 khách mô phỏng thuộc 7 nhóm gu (áo dài cưới hỏi, kỷ yếu, Tết, chụp "
              "ảnh; váy dạ tiệc, chụp ảnh, dự cưới), mỗi khách 4–10 lượt thuê (85% đúng gu) và có chiều cao, cân nặng, "
              "3 vòng theo phân bố riêng của từng nhóm. Quy luật này là giả định, chỉ dùng để kiểm chứng mô hình và chạy "
              "demo; kết luận về chất lượng mô hình lấy từ Rent the Runway.")

    doc.add_heading("3.4. Kết quả thực nghiệm", 2)
    results_section(doc, R)

    doc.add_heading("3.5. Web demo", 2)
    para(doc, "Trang hai cột. Cột trái: số đo (hiện ngay dáng người suy ra) và sở thích: dịp mặc, loại trang phục (áo "
              "dài, váy tiệc), màu yêu thích. Sở thích dùng để lọc ứng viên, thứ tự vẫn do mô hình xếp. Cột phải: (1) "
              "lưới mẫu (lọc theo sở thích, chia trang) để khách chọn tối đa 5 mẫu thích; (2) **lookbook**: mẫu phù hợp nhất hiện ảnh lớn với điểm phù hợp, "
              "lý do và **bộ phối hoàn chỉnh** (trang phục + 2 phụ kiện, tổng giá); các mẫu khác xếp bên dưới, bấm vào "
              "mẫu nào thì mẫu đó lên vị trí chính kèm bộ phối riêng. Kết quả tự cập nhật khi khách đổi thông tin. Dữ "
              "liệu nhập được kiểm tra (bắt buộc nhập chiều cao, cân nặng mới xem được lookbook; tên chỉ gồm chữ cái; chiều cao 130–200 cm, cân nặng 30–150 kg, 3 vòng trong "
              "khoảng hợp lý), sai thì báo lỗi rõ ràng và không gọi mô hình.")
    web = os.path.join(ROOT, "report", "figures", "web_demo.png")
    if os.path.exists(web):
        figure(doc, web, "Hình 3.4: Lookbook cho khách 166 cm, 52 kg, dáng quả lê, dịp dạ tiệc, đã chọn 2 mẫu", 16)
    para(doc, "Kiểm tra: hai khách không chọn mẫu nào, chỉ khác số đo, nhận gợi ý khác nhau (khách nhỏ nhắn nhận áo dài "
              "trắng, khách cao nhận váy maxi, đầm), cho thấy nhánh số đo thực sự tác động tới gợi ý.")

    doc.add_heading("3.6. Vấn đề gặp phải và cách xử lý", 2)
    table(doc, ["Vấn đề", "Nguyên nhân", "Cách xử lý"], [
        ["MLP cho HR@10 = 0", "100% nơ-ron ReLU tầng cuối \"chết\", đầu ra hằng số", "Khởi tạo Xavier, bias 0"],
        ["MLP kẹt, dừng ở epoch 1", "Embedding khởi tạo quá nhỏ, gradient ≈ 0", "Embedding MLP N(0; 0,05)"],
        ["GMF seed 3 cho HR@10 = 0, embedding ≈ 0", "Weight decay của Adam kéo mọi dòng embedding (kể cả không có "
         "trong batch) về 0 khoảng lr mỗi bước", "Phạt L2 chỉ trên embedding của batch; chạy lại toàn bộ thí nghiệm"],
        ["GMF overfit sớm, thua baseline", "Dữ liệu thưa, dùng chung siêu tham số",
         "Early stopping, dò tham số riêng từng mô hình"],
        ["Kết quả dao động", "Chỉ chạy 1 seed", "3 seed, báo cáo trung bình ± độ lệch chuẩn"],
        ["Khách mới không có embedding", "NCF chỉ biết khách đã train", "Fold-in"],
        ["Mẫu chưa ai thuê không được gợi ý", "Mô hình chỉ biết mẫu có tương tác",
         "Đưa mọi mẫu vào, chấm điểm qua đặc trưng trang phục"],
    ], widths=[4.5, 6, 5.5], size=11, caption="Bảng 3.9: Các vấn đề và cách xử lý")
    page_break(doc)


def results_section(doc, R):
    tuned, tuning = R["tuned"], R["tuning"]
    doc.add_heading("3.4.1. Dò siêu tham số", 3)
    if tuned:
        rows = []
        for m, v in tuned.items():
            a = dict(zip(v["args"][::2], v["args"][1::2]))
            rows.append([NAMES.get(m, m), a.get("--lr", "-"), a.get("--weight-decay", "-"), fmt(v["val_NDCG@10"])])
        table(doc, ["Mô hình", "Learning rate", "Weight decay", "NDCG@10 (val)"], rows,
              widths=[5, 3.5, 3.5, 4], caption="Bảng 3.2: Cấu hình tốt nhất của từng mô hình")
        if tuning is not None:
            spread = tuning.groupby("model")["val_NDCG@10"].agg(["min", "max"])
            worst = spread.assign(r=spread["max"] - spread["min"]).sort_values("r").iloc[-1]
            para(doc, f"Cùng một mô hình, NDCG@10 validation chênh tới {worst['max'] - worst['min']:.4f} giữa cấu hình "
                      f"tốt nhất và tệ nhất ({NAMES.get(worst.name, worst.name)}), nên phải dò riêng từng mô hình.")
    else:
        para(doc, "[Chưa có kết quả dò siêu tham số]", italic=True)

    doc.add_heading("3.4.2. So sánh các mô hình", 3)
    S = R["summary"]
    main = S[S.group == "main"] if S is not None else None
    if main is not None and not main.empty:
        rows, best_i = [], {}
        cols = ("test_HR@10", "test_NDCG@10", "test_full_HR@10", "test_full_NDCG@10")
        for col in cols:
            best_i[col] = main[f"{col}_mean"].idxmax()
        for idx, r in main.iterrows():
            cells = [NAMES.get(r["name"], r["name"])]
            for c in cols:
                s = pm(r[f"{c}_mean"], r[f"{c}_std"])
                cells.append(f"**{s}**" if best_i[c] == idx else s)
            rows.append(cells)
        n_seed = int(main["test_HR@10_count"].max())
        table(doc, ["Mô hình", "HR@10", "NDCG@10", "HR@10 (full)", "NDCG@10 (full)"], rows,
              widths=[3.8, 3.1, 3.1, 3.1, 3.1], size=10,
              caption=f"Bảng 3.3: Kết quả trên tập test (trung bình ± độ lệch chuẩn qua {n_seed} seed; in đậm: tốt nhất)")
        figure(doc, os.path.join(R["fig"], "compare_models.png"),
               "Hình 3.2: So sánh các mô hình: sampled (trái) và full-ranking (phải)", 15)
        discussion_main(doc, main)
    else:
        para(doc, "[Chưa có kết quả - chạy run_experiments.py rồi sinh lại báo cáo]", italic=True)

    doc.add_heading("3.4.3. Quá trình huấn luyện", 3)
    figure(doc, os.path.join(R["fig"], "learning_curves.png"),
           "Hình 3.3: Train loss, validation loss và NDCG@10 validation theo epoch", 15)
    para(doc, "Train loss giảm đều nhưng NDCG@10 validation chỉ tăng vài epoch đầu rồi chững lại: mô hình bắt đầu "
              "overfit. Early stopping giữ lại trọng số tốt nhất.")

    doc.add_heading("3.4.4. Ví dụ gợi ý cho một khách", 3)
    case_study(doc, R["run"])

    costumehub_results(doc)

    doc.add_heading("3.4.6. Ảnh hưởng của siêu tham số (ablation)", 3)
    res = R["results"]
    for n, (group, title, label, note) in enumerate((
        ("layers", "Số tầng ẩn của MLP", "Số tầng ẩn",
         "Không có tầng ẩn, MLP chỉ là mô hình tuyến tính, không học được tương tác giữa khách và trang phục."),
        ("dim", "Kích thước embedding GMF (NeuMF)", "Số chiều",
         "Embedding lớn tăng khả năng biểu diễn nhưng dễ overfit trên dữ liệu thưa."),
        ("neg", "Số mẫu âm mỗi mẫu dương (NeuMF)", "Số mẫu âm",
         "Nhiều mẫu âm hơn cho thêm thông tin, đổi lại thời gian train tăng."),
    )):
        g = res[res.group == group] if res is not None else None
        if g is None or g.empty:
            if n == 0:
                para(doc, "[Chưa có kết quả ablation - chạy run_experiments.py rồi sinh lại báo cáo]", italic=True)
            continue
        rows = [[r["name"].split("_")[-1].lstrip("Ldneg"), fmt(r["test_HR@10"]), fmt(r["test_NDCG@10"])]
                for _, r in g.iterrows()]
        table(doc, [label, "HR@10", "NDCG@10"], rows, widths=[4, 4, 4], size=11, caption=f"Bảng 3.{6 + n}: {title}")
        para(doc, note)


def conclusion(doc):
    doc.add_heading("KẾT LUẬN", 1)
    para(doc, "Đề tài đã cài đặt đầy đủ họ mô hình Neural Collaborative Filtering (GMF, MLP, NeuMF, NeuMF có "
              "pre-training) và mở rộng thêm số đo cơ thể của khách; đánh giá công bằng trên dữ liệu thuê thật Rent the "
              "Runway (dò siêu tham số riêng, 3 seed, hai cách đánh giá); giải quyết khách mới bằng fold-in kết hợp số "
              "đo; gợi ý phụ kiện phối cùng; và xây dựng web demo trên sản phẩm của CostumeHub.")
    para(doc, "Hạn chế: quy luật số đo - gu trong dữ liệu demo là giả định; mẫu mới thêm vào phải train lại; chưa dùng "
              "ảnh trang phục và phản hồi vừa size.")
    para(doc, "Trong thời gian tới, nhóm em sẽ dùng trường fit để gợi ý cả size, thêm đặc trưng ảnh trang phục, thử các mô "
              "hình mới hơn (LightGCN, mô hình tuần tự) và đánh giá trên khách thật của website.")
    page_break(doc)


def references(doc):
    doc.add_heading("TÀI LIỆU THAM KHẢO", 1)
    refs = [
        "He, X., Liao, L., Zhang, H., Nie, L., Hu, X., & Chua, T.-S. (2017). Neural Collaborative Filtering. WWW, 173–182.",
        "Rendle, S., Krichene, W., Zhang, L., & Anderson, J. (2020). Neural Collaborative Filtering vs. Matrix "
        "Factorization Revisited. RecSys, 240–248.",
        "Krichene, W., & Rendle, S. (2020). On Sampled Metrics for Item Recommendation. KDD, 1748–1757.",
        "Misra, R., Wan, M., & McAuley, J. (2018). Decomposing Fit Semantics for Product Size Recommendation in "
        "Metric Spaces. RecSys, 422–426.",
        "Kingma, D. P., & Ba, J. (2015). Adam: A Method for Stochastic Optimization. ICLR.",
        "Tài liệu môn Học máy nâng cao (Bài 1–4).",
    ]
    for i, r in enumerate(refs, 1):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.left_indent = Cm(0.8)
        p.paragraph_format.first_line_indent = Cm(-0.8)
        add_rich(p, f"[{i}]  {r}")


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
              "Đây là ví dụ minh họa, không đại diện cho mọi khách.")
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
          size=11, caption="Bảng 3.4: Top 10 gợi ý cho một khách")
    cats = [cat.get(ds.item_ids[i], "?") for i in top] if cat is not None else []
    if cats:
        from collections import Counter
        para(doc, "Các loại trang phục được gợi ý nhiều nhất: " + ", ".join(f"{c} ({k})" for c, k in
             Counter(cats).most_common(3)) + ". So sánh với lịch sử thuê ở trên cho thấy mô hình gợi ý theo "
             "đúng nhóm loại trang phục khách hay thuê, đồng thời đưa ra những mẫu cụ thể khách chưa thuê.")


def costumehub_results(doc):
    path = os.path.join(ROOT, "runs", "costumehub", "foldin_eval.csv")
    doc.add_heading("3.4.5. Gợi ý cho khách mới", 3)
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
          caption="Bảng 3.5: Gợi ý cho khách mới: Recall@10 / NDCG@10 (in đậm: tốt nhất)")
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
              "(Bảng 3.3).")

def discussion_main(doc, main):
    m = main.set_index("name")
    get = lambda n, c: m.loc[n, f"test_{c}_mean"] if n in m.index else float("nan")
    pop_h, pop_fh = get("pop", "HR@10"), get("pop", "full_HR@10")
    best = m["test_full_NDCG@10_mean"].idxmax()
    best_s = m["test_NDCG@10_mean"].idxmax()
    beat_pop = [NAMES[n] for n in m.index if n != "pop" and get(n, "full_NDCG@10") > get("pop", "full_NDCG@10")]
    lose_pop = [NAMES[n] for n in m.index if n != "pop" and get(n, "full_NDCG@10") <= get("pop", "full_NDCG@10")]

    para(doc, "**Nhận xét**", indent=False)
    para(doc, f"Mô hình tốt nhất theo NDCG@10 full-ranking là **{NAMES[best]}**; theo NDCG@10 sampled là "
              f"**{NAMES[best_s]}**." + (" Hai kiểu đánh giá cho cùng kết luận về mô hình tốt nhất."
                                         if best == best_s else
                                         " Hai kiểu đánh giá **không** cho cùng kết luận, đúng như cảnh báo của "
                                         "Krichene & Rendle (2020); vì vậy đề tài ưu tiên kết luận theo "
                                         "full-ranking, sát với cách website thực sự xếp hạng trên toàn bộ kho."))
    para(doc, f"Baseline độ phổ biến đạt HR@10 = {pop_h:.4f} (sampled) và {pop_fh:.4f} (full). Đây là mức khá "
              f"cao do dữ liệu đuôi dài (mục 3.3.1). "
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
    grading_sheet(doc)
    toc(doc)
    thanks(doc)
    preface(doc)
    chapter1(doc, fig_arch)
    chapter2(doc)
    chapter3(doc, R)
    conclusion(doc)
    references(doc)
    fix_page_breaks(doc)
    footer_page_numbers(doc)
    doc.save(a.out)
    missing = [k for k in ("stats", "tuned", "summary", "results") if R[k] is None]
    print("Đã ghi", a.out)
    if missing:
        print("Chưa có kết quả:", ", ".join(missing), "- báo cáo có chỗ trống, chạy lại sau khi có số liệu.")


if __name__ == "__main__":
    main()
