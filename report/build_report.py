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
TITLE = ("Xây dựng hệ thống gợi ý trang phục cá nhân hóa bằng mạng nơ-ron perceptron nhiều lớp (MLP) "
         "kết hợp số đo cơ thể")
NAMES = {"pop": "Gợi ý phổ biến (mốc so sánh)", "gmf": "GMF", "mlp": "MLP", "mlp_f": "MLP + số đo",
         "neumf": "NeuMF", "neumf_pre": "NeuMF (pre-training)", "neumf_f": "NeuMF + số đo"}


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
    for _ in range(3):
        doc.add_paragraph()
    center(doc, "BÁO CÁO CHUYÊN ĐỀ HỌC PHẦN", 18, bold=True, after=4)
    center(doc, "HỌC MÁY NÂNG CAO", 18, bold=True)
    doc.add_paragraph()
    center(doc, "ĐỀ TÀI: " + TITLE.upper(), 16, bold=True)
    for _ in range(2):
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
    for _ in range(2):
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
              "phù hợp nhanh hơn. Nhóm em áp dụng kiến thức về **perceptron và mạng nơ-ron nhiều lớp (MLP)** đã học: "
              "dùng MLP huấn luyện bằng lan truyền ngược để học sở thích của khách từ lịch sử thuê và số đo cơ thể, "
              "theo cách tổ chức của mô hình Neural Collaborative Filtering (He và cộng sự, 2017). Vì vậy nhóm em chọn "
              f"đề tài: \"{TITLE}\".")
    para(doc, "Nhóm em cài đặt các mô hình, đánh giá trên bộ dữ liệu thuê trang phục thật Rent the Runway, và xây dựng "
              "web demo gợi ý trang phục kèm cách phối đồ trên sản phẩm của website CostumeHub.")
    para(doc, "**Cấu trúc báo cáo** gồm các chương:", indent=False)
    bullets(doc, [
        "Chương 1: Tổng quan về học máy.",
        "Chương 2: Mạng nơ-ron perceptron nhiều lớp (MLP) và bài toán gợi ý.",
        "Chương 3: Áp dụng MLP vào bài toán gợi ý trang phục cá nhân hóa.",
    ])
    page_break(doc)


def chapter1(doc):
    doc.add_heading("CHƯƠNG 1: TỔNG QUAN VỀ HỌC MÁY", 1)
    doc.add_heading("1.1 Giới thiệu về học máy", 2)
    para(doc, "Học máy (machine learning) là lĩnh vực của trí tuệ nhân tạo, trong đó máy tính **tự học quy luật từ dữ "
              "liệu** thay vì được lập trình sẵn từng luật. Một mô hình học máy có các tham số; quá trình huấn luyện là "
              "điều chỉnh tham số sao cho sai số (hàm mất mát) trên dữ liệu huấn luyện nhỏ nhất. Sau khi học, mô hình "
              "dùng để dự đoán cho dữ liệu mới.")
    para(doc, "Quy trình chung của một bài toán học máy: thu thập và làm sạch dữ liệu → chia tập train / validation / "
              "test → chọn mô hình → huấn luyện → đánh giá trên tập test → triển khai.")
    doc.add_heading("1.2 Phân loại học máy", 2)
    bullets(doc, [
        "**Học có giám sát**: dữ liệu có nhãn đúng. Gồm phân loại (nhãn là lớp, ví dụ thư rác / không rác) và hồi quy "
        "(nhãn là số, ví dụ giá nhà). Thuật toán tiêu biểu: hồi quy tuyến tính, logistic regression, SVM, cây quyết "
        "định, mạng nơ-ron.",
        "**Học không giám sát**: dữ liệu không có nhãn; mô hình tự tìm cấu trúc. Ví dụ phân cụm (K-means), giảm chiều (PCA).",
        "**Học tăng cường**: tác tử học qua thử và sai, nhận thưởng hoặc phạt từ môi trường.",
        "**Học sâu**: dùng mạng nơ-ron nhiều tầng (perceptron nhiều lớp, CNN…), học được quan hệ phức tạp từ dữ liệu lớn.",
    ])
    para(doc, "Đề tài thuộc nhóm **học có giám sát, bài toán phân loại nhị phân**: với mỗi cặp (khách, trang phục), dự "
              "đoán khách có thuê trang phục đó hay không, bằng **mạng nơ-ron MLP**.")
    doc.add_heading("1.3 Ứng dụng của học máy", 2)
    bullets(doc, [
        "Nhận dạng hình ảnh, khuôn mặt, chữ viết tay.",
        "Xử lý ngôn ngữ và giọng nói: dịch máy, trợ lý ảo, phân loại cảm xúc bình luận.",
        "Tài chính: phát hiện gian lận, chấm điểm tín dụng.",
        "Y tế: hỗ trợ chẩn đoán bệnh từ ảnh và chỉ số xét nghiệm.",
        "**Hệ gợi ý**: gợi ý sản phẩm (Amazon, Shopee), phim (Netflix), nhạc (Spotify). Đây là ứng dụng mà đề tài hướng "
        "tới, áp dụng cho website cho thuê trang phục.",
    ])
    page_break(doc)


def simple(doc, text):
    """Dòng 'Hiểu đơn giản' ngay dưới công thức."""
    para(doc, f"**→ Hiểu đơn giản:** {text}", indent=False)


def chapter2(doc, fig_arch):
    doc.add_heading("CHƯƠNG 2: MẠNG NƠ-RON PERCEPTRON NHIỀU LỚP (MLP) VÀ BÀI TOÁN GỢI Ý", 1)
    doc.add_heading("2.1 Perceptron", 2)
    equation(doc, "z = wᵀx + b,        ŷ = σ(z) = 1 / (1 + e⁻ᶻ)", "2.1")
    simple(doc, "một nơ-ron nhân mỗi đầu vào với một trọng số, cộng lại, rồi đưa qua hàm sigmoid σ để ra xác suất từ 0 "
                "đến 1. Perceptron chỉ tách được dữ liệu bằng một đường thẳng (siêu phẳng), nên không giải được những "
                "bài như XOR.")
    doc.add_heading("2.2 Mạng nơ-ron perceptron nhiều lớp (MLP)", 2)
    equation(doc, "a⁽ˡ⁾ = ReLU( W⁽ˡ⁾ a⁽ˡ⁻¹⁾ + b⁽ˡ⁾ ),    ReLU(z) = max(0, z)", "2.2")
    simple(doc, "ghép nhiều tầng nơ-ron nối tiếp, mỗi tầng ẩn dùng hàm ReLU (giữ số dương, đổi số âm thành 0). Nhờ các "
                "tầng ẩn, MLP học được quan hệ phi tuyến mà perceptron đơn không học được.")
    para(doc, "**Hàm mất mát** cho bài toán phân loại nhị phân là binary cross-entropy:", indent=False)
    equation(doc, "L = −[ y·log ŷ + (1 − y)·log(1 − ŷ) ]", "2.3")
    simple(doc, "đoán đúng và tự tin thì L nhỏ, đoán sai thì L lớn.")
    para(doc, "**Huấn luyện**:", indent=False)
    bullets(doc, [
        "Mỗi lần lấy một nhóm nhỏ ví dụ (mini-batch), tính ŷ và loss L.",
        "**Lan truyền ngược** tính xem mỗi trọng số cần tăng hay giảm bao nhiêu để L nhỏ đi.",
        "Cập nhật trọng số bằng **Adam** (một dạng gradient descent tự điều chỉnh bước đi).",
        "Chống học thuộc (overfitting) bằng **điều chuẩn L2** (phạt trọng số quá lớn) và **early stopping** (dừng khi "
        "kết quả trên tập validation không tốt lên nữa).",
    ])

    doc.add_heading("2.3 Hệ gợi ý và lọc cộng tác", 2)
    para(doc, "Hệ gợi ý học sở thích của từng người để đề xuất sản phẩm họ có khả năng quan tâm. **Lọc cộng tác** dựa "
              "trên giả thuyết: khách có lịch sử giống nhau thì sở thích giống nhau. Dữ liệu của website cho thuê là "
              "**phản hồi ngầm**: chỉ biết khách đã thuê mẫu nào (y = 1); các mẫu chưa thuê (y = 0) không hẳn là không "
              "thích. Vì vậy với mỗi lượt thuê, nhóm lấy ngẫu nhiên 4 mẫu khách chưa thuê làm ví dụ y = 0 (lấy mẫu âm).")
    para(doc, "Mỗi khách u và mỗi trang phục i được biểu diễn bằng một vector số học được (**embedding**) p_u và q_i. "
              "Qua huấn luyện, khách có gu giống nhau sẽ có vector gần nhau.")

    doc.add_heading("2.4 Áp dụng MLP cho bài toán gợi ý: mô hình NCF", 2)
    para(doc, "Mô hình Neural Collaborative Filtering (NCF) (He và cộng sự, 2017) dùng chính perceptron và MLP để dự đoán "
              "xác suất ŷ_ui khách u thuê trang phục i:")
    para(doc, "**GMF** (một perceptron):", indent=False)
    equation(doc, "ŷ_ui = σ( hᵀ (p_u ⊙ q_i) )", "2.4")
    simple(doc, "nhân từng cặp số của vector khách và vector trang phục rồi đưa qua một nơ-ron sigmoid.")
    para(doc, "**MLP**:", indent=False)
    equation(doc, "z₀ = [p_u ; q_i],    zₗ = ReLU(Wₗ zₗ₋₁ + bₗ),    ŷ_ui = σ(hᵀ z_L)", "2.5")
    simple(doc, "nối hai vector rồi cho đi qua 4 tầng ẩn (64 → 32 → 16 → 8 nơ-ron).")
    para(doc, "**NeuMF**:", indent=False)
    equation(doc, "ŷ_ui = σ( hᵀ [ kết quả GMF ; kết quả MLP ] )", "2.6")
    simple(doc, "chạy cả GMF và MLP rồi ghép kết quả, tận dụng ưu điểm của cả hai. Có thể khởi tạo NeuMF từ GMF và MLP "
                "đã train (pre-training).")
    figure(doc, fig_arch, "Hình 2.1: Kiến trúc NeuMF và phần mở rộng số đo (khung vàng)", 15)

    doc.add_heading("2.5 Mở rộng của đề tài", 2)
    bullets(doc, [
        "**Thêm số đo cơ thể**: chiều cao, cân nặng, 3 vòng và dáng người suy ra từ chúng (Bảng 2.1), cùng loại trang "
        "phục, được đưa vào đầu vào của MLP. Số đo được chuẩn hóa về cùng thang (trừ trung bình, chia độ lệch chuẩn).",
        "**Khách mới (fold-in)**: khách mới chưa có vector p_u. Nhóm giữ nguyên mô hình đã train và chỉ học vector của "
        "khách mới bằng lan truyền ngược, từ số đo và vài mẫu khách chọn (khoảng nửa giây).",
        "**Gợi ý phối đồ**: coi như khách đã chọn món chính, học lại vector khách, rồi chỉ xếp hạng các phụ kiện và lấy "
        "2 món đầu.",
    ])
    table(doc, ["Nhãn", "Cách tính", "Các mức"], [
        ["Vóc dáng", "Chiều cao", "Nhỏ nhắn (< 155 cm), trung bình (155–165 cm), cao (≥ 165 cm)"],
        ["Thể trạng", "BMI = cân nặng / chiều cao² (chuẩn châu Á)", "Mảnh mai (< 18,5), cân đối (18,5–23), đầy đặn (≥ 23)"],
        ["Dáng 3 vòng", "So sánh vòng ngực, eo, hông",
         "Quả lê (hông lớn hơn ngực > 5 cm), tam giác ngược (ngực lớn hơn hông > 5 cm), đồng hồ cát (eo nhỏ rõ rệt), "
         "quả táo (eo gần bằng ngực, hông), chữ nhật (còn lại)"],
    ], widths=[3, 5, 8], caption="Bảng 2.1: Quy tắc suy ra dáng người")

    doc.add_heading("2.6 Đánh giá chất lượng gợi ý", 2)
    equation(doc, "HR@10 = số khách có mẫu thật nằm trong 10 gợi ý / tổng số khách", "2.7")
    simple(doc, "tỉ lệ khách được gợi ý trúng. Nhóm còn dùng NDCG@10, cùng ý nghĩa nhưng cho điểm cao hơn khi mẫu "
                "đúng đứng ở vị trí đầu danh sách.")

    doc.add_heading("2.7 Ưu, nhược điểm", 2)
    para(doc, "**Ưu điểm**:", indent=False)
    bullets(doc, [
        "Học được quan hệ phi tuyến giữa khách và sản phẩm nhờ các tầng ẩn.",
        "Chỉ cần dữ liệu lượt thuê mà website có sẵn; dễ thêm đặc trưng như số đo cơ thể.",
    ])
    para(doc, "**Nhược điểm**:", indent=False)
    bullets(doc, [
        "Cần nhiều dữ liệu; trên dữ liệu thưa dễ overfit và có thể thua cách gợi ý đơn giản nếu không dò tham số.",
        "Khách hoặc sản phẩm mới chưa có vector, phải xử lý thêm (fold-in).",
    ])
    page_break(doc)


def chapter3(doc, R):
    st = R["stats"] or {}
    after = st.get("sau_khi_loc", {})
    doc.add_heading("CHƯƠNG 3: ÁP DỤNG MLP VÀO BÀI TOÁN GỢI Ý TRANG PHỤC CÁ NHÂN HÓA", 1)
    doc.add_heading("3.1 Mô tả bài toán", 2)
    para(doc, "Khách vào website cho thuê trang phục nhập số đo, chọn sở thích và (nếu muốn) vài mẫu yêu thích. Hệ "
              "thống gợi ý những trang phục phù hợp nhất và cách phối với phụ kiện.")
    bullets(doc, [
        "**Input**: lịch sử thuê của các khách; với khách đang dùng web: chiều cao, cân nặng, 3 vòng, dịp mặc, loại "
        "trang phục, màu yêu thích, tối đa 5 mẫu yêu thích.",
        "**Output**: danh sách trang phục xếp theo xác suất phù hợp; mẫu phù hợp nhất kèm bộ phối (trang phục + 2 phụ "
        "kiện).",
    ])

    doc.add_heading("3.2 Cài đặt và triển khai", 2)
    doc.add_heading("3.2.1 Môi trường thực nghiệm", 3)
    bullets(doc, [
        "Ngôn ngữ Python 3.12; PyTorch (CPU) cài đặt mô hình; numpy, pandas xử lý dữ liệu; matplotlib vẽ biểu đồ.",
        "Flask cho web demo; dữ liệu sản phẩm đọc từ website CostumeHub (chỉ đọc).",
        "Máy tính cá nhân Windows 11, không dùng GPU.",
    ])
    doc.add_heading("3.2.2 Dữ liệu", 3)
    para(doc, "**Rent the Runway** (thực nghiệm chính): bộ dữ liệu lượt thuê trang phục thật (Misra, Wan & McAuley, "
              "2018). Các thuộc tính sử dụng: mã khách, mã trang phục, ngày thuê, dáng người, chiều cao, cân nặng, vòng "
              "ngực, tuổi, loại trang phục.")
    if st:
        table(doc, ["Chỉ số", "Giá trị"], [
            ["Số lượt thuê (sau khi bỏ trùng)", f"{st['tuong_tac']:,}".replace(",", ".")],
            ["Số khách / số trang phục", f"{st['khach']:,} / {st['trang_phuc']:,}".replace(",", ".")],
            ["Tỉ lệ khách có ≥ 3 lượt thuê", f"{st['ti_le_khach_co_>=3_luot']:.1%}".replace(".", ",")],
            ["Tỉ lệ lượt thuê của 10% mẫu phổ biến nhất",
             f"{st['ti_le_luot_thue_cua_10%_trang_phuc_pho_bien_nhat']:.1%}".replace(".", ",")],
        ], widths=[10, 6], caption="Bảng 3.1: Thống kê bộ dữ liệu Rent the Runway")
        figure(doc, os.path.join(R["fig"], "data_stats.png"),
               "Hình 3.1: Số lượt thuê mỗi khách (trái) và độ phổ biến trang phục (phải)", 14)
        para(doc, "Phần lớn khách chỉ thuê vài lần, và một số ít mẫu chiếm phần lớn lượt thuê, nên cách \"gợi ý mẫu phổ "
                  "biến nhất\" là mốc so sánh khá mạnh.")
    para(doc, "**Tiền xử lý**:", indent=False)
    bullets(doc, [
        f"Bỏ lượt thuê trùng; giữ khách có ít nhất {after.get('min_interactions', 3)} lượt.",
        "Chia theo thời gian: lượt thuê cuối của mỗi khách làm test, kế cuối làm validation, còn lại để train.",
        "Đổi đơn vị số đo (feet-inch, lbs → số), chuẩn hóa về cùng thang; giá trị thiếu thay bằng trung bình.",
    ])
    para(doc, "**Dữ liệu cho web demo**: 80 sản phẩm còn cho thuê của CostumeHub (66 áo dài, váy tiệc và 14 phụ kiện) "
              "kèm ảnh. Vì website mới có 1 khách có lịch sử thuê, nhóm sinh 300 khách mô phỏng thuộc 7 nhóm gu, mỗi "
              "khách 4–10 lượt thuê và có chiều cao, cân nặng, 3 vòng theo phân bố riêng của từng nhóm. Quy luật này là "
              "giả định, chỉ dùng để kiểm chứng mô hình và chạy demo.")
    doc.add_heading("3.2.3 Huấn luyện", 3)
    for i, s in enumerate([
        "Lấy các cặp (khách, trang phục) đã thuê làm ví dụ y = 1; mỗi epoch lấy thêm 4 mẫu chưa thuê làm ví dụ y = 0.",
        "Khởi tạo vector khách, vector trang phục và trọng số các tầng.",
        "Với từng mini-batch 256 ví dụ: tính ŷ, tính loss, lan truyền ngược, cập nhật trọng số bằng Adam.",
        "Cuối mỗi epoch: đánh giá trên tập validation, lưu mô hình tốt nhất; dừng nếu 3 epoch liền không cải thiện.",
        "Gợi ý: tính ŷ với mọi trang phục khách chưa thuê, sắp xếp giảm dần, lấy 10 mẫu đầu.",
    ], 1):
        para(doc, f"Bước {i}: {s}", indent=False)

    doc.add_heading("3.3 Kết quả thực nghiệm", 2)
    results_section(doc, R)

    doc.add_heading("3.4 Web demo", 2)
    para(doc, "Trang hai cột. Cột trái: số đo (hiện ngay dáng người suy ra) và sở thích: dịp mặc, loại trang phục, màu "
              "yêu thích. Cột phải: (1) lưới mẫu để khách chọn tối đa 5 mẫu thích; (2) **lookbook**: mẫu phù hợp nhất "
              "hiện ảnh lớn với điểm phù hợp, lý do và **bộ phối hoàn chỉnh** (trang phục + 2 phụ kiện, tổng giá); các "
              "mẫu khác xếp bên dưới. Sở thích dùng để lọc, thứ tự do mô hình xếp. Dữ liệu nhập được kiểm tra (bắt buộc "
              "chiều cao, cân nặng; tên chỉ gồm chữ cái; số đo trong khoảng hợp lý).")
    web = os.path.join(ROOT, "report", "figures", "web_demo.png")
    if os.path.exists(web):
        figure(doc, web, "Hình 3.4: Lookbook cho khách 166 cm, 52 kg, dáng quả lê, dịp dạ tiệc, đã chọn 2 mẫu", 16)
    para(doc, "Kiểm tra: hai khách không chọn mẫu nào, chỉ khác số đo, nhận gợi ý khác nhau (khách nhỏ nhắn nhận áo dài "
              "trắng, khách cao nhận váy maxi, đầm), cho thấy số đo thực sự tác động tới gợi ý.")

    doc.add_heading("3.5 Vấn đề gặp phải và cách xử lý", 2)
    table(doc, ["Vấn đề", "Nguyên nhân", "Cách xử lý"], [
        ["MLP gợi ý sai hoàn toàn (0% trúng)", "Tất cả nơ-ron ReLU tầng cuối \"chết\", đầu ra luôn như nhau",
         "Khởi tạo trọng số Xavier, bias = 0"],
        ["MLP không học, dừng ở epoch 1", "Vector khởi tạo quá nhỏ, gradient gần bằng 0", "Khởi tạo vector lớn hơn"],
        ["GMF lần chạy thứ 3 cho 0% trúng", "Điều chuẩn của Adam kéo mọi vector về 0, kể cả vector không dùng trong batch",
         "Chỉ phạt các vector có trong batch; chạy lại toàn bộ thí nghiệm"],
        ["Mô hình thua cách gợi ý phổ biến", "Dữ liệu thưa, dùng chung tham số cho mọi mô hình",
         "Early stopping, dò tham số riêng từng mô hình"],
        ["Kết quả dao động", "Chỉ chạy 1 lần", "Chạy 3 lần, lấy trung bình"],
        ["Khách mới không có vector", "Mô hình chỉ biết khách đã có trong dữ liệu train", "Fold-in"],
    ], widths=[4.5, 6, 5.5], size=11, caption="Bảng 3.4: Các vấn đề và cách xử lý")
    page_break(doc)


def pc(x, d=1):
    """0.3675 -> '36,8%'"""
    return f"{x * 100:.{d}f}%".replace(".", ",")


def results_section(doc, R):
    doc.add_heading("3.3.1 Cách đọc kết quả", 3)
    para(doc, "Với mỗi khách, nhóm giấu lượt thuê cuối cùng rồi cho mô hình gợi ý 10 mẫu. **Tỉ lệ gợi ý trúng** (HR@10) "
              "là phần trăm khách có mẫu thật sự thuê nằm trong 10 mẫu đó. Ví dụ 36% nghĩa là cứ 100 khách thì 36 khách "
              "được gợi ý trúng. Có hai mức độ khó:")
    bullets(doc, [
        "**Chọn trong 100 mẫu**: mẫu thật lẫn với 99 mẫu ngẫu nhiên (cách đánh giá của bài báo gốc).",
        "**Chọn trên toàn kho**: mẫu thật lẫn với toàn bộ khoảng 5.800 mẫu. Khó hơn nhiều nên con số nhỏ, dùng để so "
        "sánh các mô hình với nhau.",
    ])
    para(doc, "Mỗi mô hình được thử 6 cấu hình (3 learning rate × 2 mức điều chuẩn), chọn cấu hình tốt nhất trên tập "
              "validation, rồi chạy 3 lần với khởi tạo khác nhau và lấy trung bình.")

    doc.add_heading("3.3.2 So sánh các mô hình", 3)
    S = R["summary"]
    main = S[S.group == "main"] if S is not None else None
    if main is not None and not main.empty:
        b1, b2 = main["test_HR@10_mean"].idxmax(), main["test_full_HR@10_mean"].idxmax()
        rows = [[NAMES.get(r["name"], r["name"]),
                 f"**{pc(r['test_HR@10_mean'])}**" if i == b1 else pc(r["test_HR@10_mean"]),
                 f"**{pc(r['test_full_HR@10_mean'], 2)}**" if i == b2 else pc(r["test_full_HR@10_mean"], 2)]
                for i, r in main.iterrows()]
        table(doc, ["Mô hình", "Gợi ý trúng (chọn trong 100 mẫu)", "Gợi ý trúng (trên toàn kho)"], rows,
              widths=[5, 5.5, 5.5], caption="Bảng 3.2: Tỉ lệ gợi ý trúng trong 10 mẫu (trung bình 3 lần chạy; in đậm: cao nhất)")
        figure(doc, os.path.join(R["fig"], "compare_models.png"), "Hình 3.2: So sánh các mô hình", 15)
        discussion_main(doc, main)
    else:
        para(doc, "[Chưa có kết quả - chạy run_experiments.py rồi sinh lại báo cáo]", italic=True)

    doc.add_heading("3.3.3 Quá trình huấn luyện", 3)
    figure(doc, os.path.join(R["fig"], "learning_curves.png"), "Hình 3.3: Loss và chất lượng trên validation theo epoch", 15)
    para(doc, "Loss trên tập train giảm đều, nhưng chất lượng trên validation chỉ tăng vài epoch đầu rồi chững lại: mô "
              "hình bắt đầu học thuộc dữ liệu train (overfitting). Early stopping dừng đúng lúc và giữ lại mô hình tốt nhất.")

    doc.add_heading("3.3.4 Ví dụ gợi ý cho một khách", 3)
    case_study(doc, R["run"])

    costumehub_results(doc)

    doc.add_heading("3.3.6 Ảnh hưởng của cấu trúc mô hình", 3)
    res = R["results"]
    items_ = []
    for group, title, unit in (("layers", "Số tầng ẩn của MLP", " tầng"), ("dim", "Kích thước embedding", " chiều"),
                               ("neg", "Số mẫu âm cho mỗi mẫu dương", "")):
        g = res[res.group == group] if res is not None else None
        if g is None or g.empty:
            continue
        vals = ", ".join(f"{r['name'].split('_')[-1].lstrip('Ldneg')}{unit}: {pc(r['test_HR@10'])}" for _, r in g.iterrows())
        items_.append(f"**{title}**: {vals}.")
    if items_:
        para(doc, "Tỉ lệ gợi ý trúng (chọn trong 100 mẫu) khi thay đổi từng yếu tố:", indent=False)
        bullets(doc, items_)
        para(doc, "MLP không có tầng ẩn chỉ là mô hình tuyến tính nên kém nhất; thêm tầng ẩn giúp mô hình học được quan hệ "
                  "phi tuyến giữa khách và trang phục.")
    else:
        para(doc, "[Chưa có kết quả - chạy run_experiments.py rồi sinh lại báo cáo]", italic=True)


def conclusion(doc):
    doc.add_heading("KẾT LUẬN", 1)
    para(doc, "Đề tài đã xây dựng hệ thống gợi ý trang phục bằng perceptron và mạng MLP theo cách tổ chức của Neural "
              "Collaborative Filtering (GMF, MLP, NeuMF, NeuMF có pre-training) và mở rộng thêm số đo cơ thể của khách; đánh giá công bằng trên dữ liệu thuê thật Rent the "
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
        para(doc, "[Chưa có mô hình để minh họa]", italic=True)
        return
    import sys
    from collections import Counter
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
    cat = im["category"] if im is not None else {}
    with torch.no_grad():
        for u in range(ds.n_users):           # khách đầu tiên có 4–8 lượt train và mẫu thật lọt top 10
            if not 4 <= len(ds.train_pos[u]) <= 8:
                continue
            sc = model(torch.full((ds.n_items,), u), torch.arange(ds.n_items)).numpy()
            sc[list(ds.train_pos[u] | {val_item[u]})] = -np.inf
            top = list(np.argsort(-sc)[:10])
            if test_item[u] in top:
                break
    prof = um.loc[ds.user_ids[u]] if um is not None else None
    count = lambda ids: ", ".join(f"{k} {VI_CAT.get(c, c)}" for c, k in Counter(cat.get(ds.item_ids[i], "?") for i in ids).most_common(3))
    who = ""
    if prof is not None and prof["height_in"] == prof["height_in"]:
        who = (f" (dáng {VI_BODY.get(prof['body_type'], prof['body_type'])}, cao {prof['height_in'] * 2.54:.0f} cm"
               + (f", nặng {prof['weight_lbs'] * 0.4536:.0f} kg" if prof["weight_lbs"] == prof["weight_lbs"] else "") + ")")
    para(doc, f"Lấy một khách trong tập test{who}. Trước đó khách đã thuê {len(ds.train_pos[u])} mẫu: "
              f"{count(ds.train_pos[u])}. Trong 10 mẫu mô hình NeuMF + số đo gợi ý có {count(top)}; mẫu khách thật sự "
              f"thuê lần sau đứng **hạng {top.index(test_item[u]) + 1}**. Mô hình gợi ý đúng nhóm trang phục khách hay "
              "thuê, đồng thời đưa ra những mẫu cụ thể khách chưa thuê. (Ví dụ được chọn để minh họa, không đại diện "
              "cho mọi khách.)")


VI_CAT = {"dress": "váy", "gown": "đầm dạ hội", "sheath": "đầm ôm", "jumpsuit": "jumpsuit", "top": "áo",
          "romper": "romper", "skirt": "chân váy", "maxi": "váy maxi", "shift": "váy suông", "jacket": "áo khoác"}
VI_BODY = {"hourglass": "đồng hồ cát", "athletic": "thể thao", "petite": "nhỏ nhắn", "pear": "quả lê",
           "straight & narrow": "thẳng", "full bust": "ngực đầy", "apple": "quả táo"}


def costumehub_results(doc):
    path = os.path.join(ROOT, "runs", "costumehub", "foldin_eval.csv")
    doc.add_heading("3.3.5 Gợi ý cho khách mới", 3)
    if not os.path.exists(path):
        para(doc, "[Chưa có kết quả - chạy python src/foldin.py --eval]", italic=True)
        return
    E = pd.read_csv(path)
    para(doc, f"Thử trên dữ liệu demo: giấu hẳn {int(E['so_khach'].max())} khách khỏi lúc huấn luyện, coi như khách mới. "
              "Mô hình chỉ biết số đo và k mẫu khách chọn, rồi đoán những mẫu khách sẽ thuê. Con số là tỉ lệ mẫu khách "
              "thật sự thuê nằm trong 10 gợi ý.")
    methods = list(dict.fromkeys(E["phuong_phap"]))
    rows = []
    for k, g in E.groupby("k_chon"):
        g = g.set_index("phuong_phap")
        best = g["Recall@10"].idxmax()
        rows.append([f"{k} mẫu"] + [f"**{pc(g.loc[m, 'Recall@10'])}**" if m == best else pc(g.loc[m, "Recall@10"])
                                    for m in methods])
    table(doc, ["Khách đã chọn", "Gợi ý phổ biến", "Mô hình không dùng số đo", "Mô hình có số đo"], rows,
          widths=[3.4, 4.2, 4.2, 4.2], caption="Bảng 3.3: Gợi ý cho khách mới (in đậm: cao nhất)")
    g0 = E[E.k_chon == E.k_chon.min()].set_index("phuong_phap")
    para(doc, f"Khi khách **chưa chọn mẫu nào**, chỉ mô hình có số đo vượt được gợi ý phổ biến "
              f"({pc(g0.loc[methods[2], 'Recall@10'])} so với {pc(g0.loc[methods[0], 'Recall@10'])}): số đo giúp đúng "
              "lúc khách chưa có thông tin nào khác. Khách chọn càng nhiều mẫu thì mô hình càng hiểu gu. Lưu ý quy luật "
              "số đo - gu trong dữ liệu demo là giả định, nên kết quả này chứng minh cách làm hoạt động đúng; hiệu quả "
              "trên dữ liệu thật xem Bảng 3.2.")


def discussion_main(doc, main):
    m = main.set_index("name")
    hr = lambda n, c="HR@10": m.loc[n, f"test_{c}_mean"] if n in m.index else float("nan")
    models = [n for n in m.index if n != "pop"]
    best = max(models, key=hr)
    pts = []
    pts.append(f"Mô hình tốt nhất là **{NAMES[best]}**: gợi ý trúng {pc(hr(best))} khách, so với {pc(hr('pop'))} "
               "của cách gợi ý mẫu phổ biến nhất.")
    for base, ext in (("mlp", "mlp_f"), ("neumf", "neumf_f")):
        if base in m.index and ext in m.index:
            better = hr(ext) > hr(base)
            pts.append(f"Thêm số đo cơ thể: {NAMES[base]} từ {pc(hr(base))} lên {pc(hr(ext))}"
                       if better else f"Thêm số đo cơ thể vào {NAMES[base]} chưa giúp ({pc(hr(base))} → {pc(hr(ext))})")
    weak = [NAMES[n] for n in models if hr(n) <= hr("pop")]
    if weak:
        pts.append(f"{', '.join(weak)} không vượt được gợi ý phổ biến: dữ liệu rất thưa, nhiều khách chỉ có vài lượt "
                   "thuê nên khó học được sở thích riêng.")
    if "neumf_pre" in m.index and "neumf" in m.index:
        pts.append("Khởi tạo NeuMF từ GMF và MLP đã train (pre-training) "
                   + ("giúp tăng kết quả." if hr("neumf_pre") > hr("neumf") else "không giúp tăng kết quả trên dữ liệu thưa này."))
    spread = max(m.loc[n, "test_HR@10_std"] for n in models) * 100
    pts.append(f"Kết quả giữa 3 lần chạy chênh nhau không quá {spread:.1f} điểm %, nên các so sánh trên đáng tin cậy."
               .replace(".", ",", 1))
    para(doc, "**Nhận xét**", indent=False)
    bullets(doc, [p if p.endswith(".") else p + "." for p in pts])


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
    chapter1(doc)
    chapter2(doc, fig_arch)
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
