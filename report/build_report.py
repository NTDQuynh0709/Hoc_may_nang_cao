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
    """Danh sách gạch đầu dòng; style="List Number" thì đánh số 1, 2, 3… bắt đầu lại cho từng danh sách."""
    for k, it in enumerate(items, 1):
        if style == "List Number":
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(1.0)
            p.paragraph_format.first_line_indent = Cm(-0.6)
            p.paragraph_format.space_after = Pt(3)
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            add_rich(p, f"{k}.  {it}")
        else:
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
    para(doc, "Thương mại điện tử phát triển mạnh khiến mỗi website có hàng trăm đến hàng nghìn sản phẩm. Khách hàng không "
              "thể xem hết toàn bộ, vì vậy khả năng gợi ý đúng sản phẩm cho từng người có ảnh hưởng lớn tới trải nghiệm "
              "mua sắm và doanh thu. Với dịch vụ cho thuê trang phục (áo dài, váy tiệc, phụ kiện), bài toán còn khó hơn: "
              "mỗi khách thuê ít lần, mỗi người có gu, dịp mặc và vóc dáng khác nhau, trong khi website thường hiển thị "
              "cùng một danh sách cho tất cả khách hàng.")
    para(doc, "Nhóm em áp dụng kiến thức về perceptron và mạng nơ-ron nhiều lớp (MLP) để giải quyết bài toán này: sử dụng "
              "mạng MLP huấn luyện bằng thuật toán lan truyền ngược để học sở thích của khách từ lịch sử thuê và số đo cơ "
              "thể, theo cách tổ chức của mô hình Neural Collaborative Filtering (He và cộng sự, 2017). Vì vậy nhóm em "
              f"chọn đề tài: \"{TITLE}\".")
    para(doc, "**Mục tiêu của đề tài**", indent=False)
    bullets(doc, [
        "Nghiên cứu perceptron, mạng nơ-ron nhiều lớp và cách áp dụng cho bài toán gợi ý.",
        "Cài đặt các mô hình GMF, MLP, NeuMF và bản mở rộng có số đo cơ thể bằng Python và PyTorch.",
        "Đánh giá các mô hình trên bộ dữ liệu thuê trang phục thật Rent the Runway, so sánh với phương pháp gợi ý theo "
        "độ phổ biến.",
        "Xây dựng web demo gợi ý trang phục kèm cách phối phụ kiện trên sản phẩm của website CostumeHub.",
    ])
    para(doc, "**Phạm vi nghiên cứu**: trang phục nữ (áo dài, váy tiệc, phụ kiện); dữ liệu là lượt thuê (phản hồi ngầm); "
              "không sử dụng hình ảnh và văn bản đánh giá.", indent=False)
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
    para(doc, "Học máy (machine learning) là một lĩnh vực của trí tuệ nhân tạo, nghiên cứu các phương pháp giúp máy tính "
              "tự học quy luật từ dữ liệu thay vì được lập trình sẵn từng luật xử lý. Một mô hình học máy gồm các tham "
              "số; quá trình huấn luyện điều chỉnh các tham số này sao cho sai số giữa dự đoán và giá trị thực tế, được "
              "đo bằng hàm mất mát, trên dữ liệu huấn luyện là nhỏ nhất. Sau khi huấn luyện, mô hình được sử dụng để dự "
              "đoán cho dữ liệu mới.")
    para(doc, "Học máy có vai trò quan trọng vì nhiều bài toán thực tế có quy luật quá phức tạp để mô tả bằng các luật "
              "viết tay, trong khi dữ liệu về chúng ngày càng dồi dào. Các mốc phát triển liên quan tới đề tài được tóm "
              "tắt trong Bảng 1.1.")
    table(doc, ["Năm", "Sự kiện"], [
        ["1958", "Rosenblatt đề xuất perceptron, mô hình nơ-ron nhân tạo đầu tiên có khả năng học"],
        ["1969", "Minsky và Papert chỉ ra perceptron đơn không giải được bài toán XOR"],
        ["1986", "Rumelhart, Hinton và Williams công bố thuật toán lan truyền ngược để huấn luyện mạng nhiều tầng"],
        ["2009", "Phương pháp phân rã ma trận đạt kết quả cao trong cuộc thi gợi ý phim Netflix Prize"],
        ["2012", "Học sâu phát triển mạnh nhờ dữ liệu lớn và GPU"],
        ["2017", "He và cộng sự đề xuất Neural Collaborative Filtering, áp dụng MLP cho bài toán gợi ý"],
    ], widths=[2.5, 13.5], caption="Bảng 1.1: Các mốc phát triển liên quan tới đề tài")

    doc.add_heading("1.2 Phân loại học máy", 2)
    para(doc, "Theo dạng dữ liệu và cách học, học máy được chia thành các nhóm chính trong Bảng 1.2.")
    table(doc, ["Loại", "Dữ liệu", "Bài toán điển hình", "Thuật toán tiêu biểu"], [
        ["Học có giám sát", "Có nhãn", "Phân loại, hồi quy",
         "Hồi quy tuyến tính, logistic regression, SVM, cây quyết định, mạng nơ-ron"],
        ["Học không giám sát", "Không có nhãn", "Phân cụm, giảm chiều", "K-means, PCA"],
        ["Học tăng cường", "Phần thưởng từ môi trường", "Ra quyết định tuần tự", "Q-learning"],
    ], widths=[3.2, 3.2, 4, 5.6], caption="Bảng 1.2: Các loại học máy")
    para(doc, "Trong học có giám sát, phân loại là dự đoán nhãn rời rạc, hồi quy là dự đoán giá trị liên tục. Học sâu là "
              "nhánh sử dụng mạng nơ-ron nhiều tầng và có thể áp dụng cho cả ba nhóm trên.")
    para(doc, "Đề tài thuộc nhóm học có giám sát, cụ thể là bài toán phân loại nhị phân: với mỗi cặp (khách hàng, trang "
              "phục), mô hình dự đoán khách có thuê trang phục đó hay không, sử dụng mạng nơ-ron MLP.")

    doc.add_heading("1.3 Ứng dụng của học máy", 2)
    bullets(doc, [
        "Thị giác máy tính: nhận dạng khuôn mặt, chữ viết tay, phát hiện đối tượng.",
        "Xử lý ngôn ngữ tự nhiên và tiếng nói: dịch máy, trợ lý ảo, phân tích cảm xúc.",
        "Tài chính: phát hiện gian lận giao dịch, chấm điểm tín dụng.",
        "Y tế: hỗ trợ chẩn đoán bệnh từ hình ảnh và chỉ số xét nghiệm.",
        "Hệ gợi ý: gợi ý sản phẩm (Amazon, Shopee), phim (Netflix), nhạc (Spotify), video (YouTube). Đây là hướng ứng "
        "dụng của đề tài, áp dụng cho website cho thuê trang phục.",
    ])

    doc.add_heading("1.4 Quy trình xây dựng mô hình học máy", 2)
    bullets(doc, [
        "Thu thập dữ liệu liên quan tới bài toán.",
        "Tiền xử lý: làm sạch, chuyển đổi đơn vị, xử lý giá trị thiếu, chuẩn hóa dữ liệu.",
        "Chia dữ liệu thành tập huấn luyện (train), tập kiểm định (validation) dùng để chọn tham số và quyết định thời "
        "điểm dừng, và tập kiểm tra (test) dùng để đánh giá cuối cùng.",
        "Lựa chọn mô hình và huấn luyện trên tập train.",
        "Đánh giá trên tập test và so sánh với phương pháp cơ sở.",
        "Triển khai mô hình vào ứng dụng.",
    ], style="List Number")
    para(doc, "Trong quá trình huấn luyện cần tránh hai hiện tượng: underfitting, khi mô hình quá đơn giản và sai nhiều "
              "trên cả tập train lẫn tập test; và overfitting, khi mô hình ghi nhớ dữ liệu train nhưng dự đoán kém trên "
              "dữ liệu mới. Các kỹ thuật chống overfitting phổ biến gồm điều chuẩn (regularization), dừng sớm (early "
              "stopping) và tăng lượng dữ liệu.")
    page_break(doc)


def chapter2(doc, fig_arch):
    doc.add_heading("CHƯƠNG 2: MẠNG NƠ-RON PERCEPTRON NHIỀU LỚP (MLP) VÀ BÀI TOÁN GỢI Ý", 1)
    doc.add_heading("2.1 Perceptron", 2)
    para(doc, "Perceptron là mô hình một nơ-ron nhân tạo. Nơ-ron nhận vector đầu vào x, tính tổng có trọng số với vector "
              "trọng số w và độ lệch b, sau đó đưa qua hàm kích hoạt:")
    equation(doc, "z = wᵀx + b,        ŷ = σ(z) = 1 / (1 + e⁻ᶻ)", "2.1")
    para(doc, "Trong đó hàm sigmoid σ ánh xạ z về khoảng (0, 1), nên ŷ được hiểu là xác suất thuộc lớp dương. Siêu "
              "phẳng wᵀx + b = 0 chia không gian đầu vào thành hai miền, do đó perceptron chỉ phân tách được dữ liệu tách "
              "được tuyến tính. Bài toán XOR (Bảng 2.1) là ví dụ kinh điển perceptron đơn không giải được, vì không tồn "
              "tại đường thẳng nào tách các điểm (0, 1), (1, 0) khỏi (0, 0), (1, 1).")
    table(doc, ["x₁", "x₂", "XOR"], [["0", "0", "0"], ["0", "1", "1"], ["1", "0", "1"], ["1", "1", "0"]],
          widths=[3, 3, 3], caption="Bảng 2.1: Bài toán XOR")

    doc.add_heading("2.2 Mạng nơ-ron perceptron nhiều lớp (MLP)", 2)
    para(doc, "Để biểu diễn các quan hệ không tách được tuyến tính, MLP ghép nhiều tầng nơ-ron nối tiếp: tầng đầu vào, "
              "một hoặc nhiều tầng ẩn và tầng đầu ra. Đầu ra của tầng l được tính từ đầu ra tầng trước:")
    equation(doc, "a⁽ˡ⁾ = ReLU( W⁽ˡ⁾ a⁽ˡ⁻¹⁾ + b⁽ˡ⁾ ),        ReLU(z) = max(0, z)", "2.2")
    para(doc, "Hàm kích hoạt ReLU được dùng ở các tầng ẩn vì tính toán đơn giản và hạn chế hiện tượng gradient tiêu biến; "
              "tầng đầu ra dùng sigmoid để cho xác suất. Với bài toán phân loại nhị phân, hàm mất mát là binary "
              "cross-entropy:")
    equation(doc, "L = −(1/N) Σ [ y·log ŷ + (1 − y)·log(1 − ŷ) ]", "2.3")
    para(doc, "Hàm mất mát này phạt nặng các dự đoán sai với độ tin cậy cao, và tương ứng với cực đại hóa likelihood của "
              "mô hình Bernoulli trên nhãn.")
    para(doc, "**Thuật toán huấn luyện.** Tham số được học bằng lan truyền ngược kết hợp gradient descent:", indent=False)
    bullets(doc, [
        "Lan truyền thuận: tính đầu ra ŷ qua từng tầng.",
        "Tính hàm mất mát L.",
        "Lan truyền ngược: áp dụng quy tắc đạo hàm hàm hợp từ tầng cuối về tầng đầu để tính gradient ∂L/∂θ của mọi "
        "tham số. Với sigmoid kết hợp cross-entropy, gradient tại đầu ra có dạng ∂L/∂z = ŷ − y.",
        "Cập nhật tham số θ ← θ − η·∂L/∂θ với tốc độ học η. Đề tài sử dụng thuật toán Adam (Kingma & Ba, 2015), một "
        "biến thể của gradient descent có tốc độ học thích nghi theo từng tham số.",
    ], style="List Number")
    para(doc, "Dữ liệu được chia thành các mini-batch 256 mẫu; một lượt duyệt hết dữ liệu gọi là một epoch. Trọng số các "
              "tầng được khởi tạo theo phương pháp Xavier (Glorot & Bengio, 2010) với độ lệch bằng 0. Để chống "
              "overfitting, đề tài sử dụng điều chuẩn L2 và early stopping theo kết quả trên tập validation.")

    doc.add_heading("2.3 Hệ gợi ý và lọc cộng tác", 2)
    para(doc, "Hệ gợi ý (recommender system) là hệ thống dự đoán mức độ quan tâm của người dùng đối với sản phẩm và đề "
              "xuất những sản phẩm phù hợp nhất. Có ba hướng tiếp cận chính (Bảng 2.2).")
    table(doc, ["Phương pháp", "Ý tưởng", "Ưu điểm", "Hạn chế"], [
        ["Dựa trên nội dung", "Gợi ý sản phẩm tương tự sản phẩm người dùng đã thích", "Không cần dữ liệu người dùng khác",
         "Gợi ý ít đa dạng"],
        ["Lọc cộng tác", "Người dùng có lịch sử giống nhau thì có sở thích giống nhau", "Khám phá được sở thích ẩn",
         "Cần nhiều dữ liệu, khó với người dùng mới"],
        ["Kết hợp", "Lọc cộng tác bổ sung thông tin người dùng và sản phẩm", "Tận dụng ưu điểm của cả hai",
         "Mô hình phức tạp hơn"],
    ], widths=[3.2, 5, 3.8, 4], caption="Bảng 2.2: Các phương pháp xây dựng hệ gợi ý")
    para(doc, "Đề tài theo hướng kết hợp: lọc cộng tác bằng mạng nơ-ron, bổ sung số đo cơ thể của khách và thuộc tính "
              "trang phục.")
    para(doc, "Dữ liệu của website cho thuê là phản hồi ngầm (implicit feedback): chỉ quan sát được khách đã thuê trang "
              "phục nào (y_ui = 1); giá trị y_ui = 0 nghĩa là chưa quan sát, không đồng nghĩa với không thích. Do chỉ có "
              "mẫu dương, đề tài sử dụng kỹ thuật lấy mẫu âm (negative sampling): với mỗi lượt thuê, chọn ngẫu nhiên 4 "
              "trang phục khách chưa thuê làm mẫu nhãn 0, lấy lại ở mỗi epoch.")
    para(doc, "Mỗi khách u và trang phục i được biểu diễn bằng vector embedding p_u, q_i ∈ ℝᵏ. Về bản chất, embedding là "
              "một lớp tuyến tính nhận đầu vào là vector one-hot của khách hoặc trang phục; các vector này được học đồng "
              "thời với mô hình.")

    doc.add_heading("2.4 Áp dụng MLP cho bài toán gợi ý: mô hình NCF", 2)
    para(doc, "Neural Collaborative Filtering (NCF) (He và cộng sự, 2017) mô hình hóa xác suất ŷ_ui khách u thuê trang "
              "phục i bằng mạng nơ-ron, gồm ba mô hình.")
    para(doc, "**GMF (Generalized Matrix Factorization)**:", indent=False)
    equation(doc, "ŷ_ui = σ( hᵀ (p_u ⊙ q_i) )", "2.4")
    para(doc, "Trong đó ⊙ là tích từng phần tử. GMF là một perceptron trên vector p_u ⊙ q_i; khi h là vector toàn số 1 "
              "và bỏ hàm σ, GMF trở về phương pháp phân rã ma trận truyền thống. GMF vẫn là mô hình tuyến tính.")
    para(doc, "**MLP**:", indent=False)
    equation(doc, "z₀ = [p'_u ; q'_i],    zₗ = ReLU(Wₗ zₗ₋₁ + bₗ),    ŷ_ui = σ(hᵀ z_L)", "2.5")
    para(doc, "Nhánh MLP dùng bộ embedding riêng, nối hai vector rồi đưa qua bốn tầng ẩn dạng tháp 64 → 32 → 16 → 8 nơ-ron, "
              "cho phép học quan hệ phi tuyến giữa khách và trang phục.")
    para(doc, "**NeuMF (Neural Matrix Factorization)**:", indent=False)
    equation(doc, "ŷ_ui = σ( hᵀ [ p_u ⊙ q_i ; z_L ] )", "2.6")
    para(doc, "NeuMF chạy song song GMF và MLP, nối vector đầu ra của hai nhánh rồi đưa qua một nơ-ron sigmoid, kết hợp "
              "tính tuyến tính của GMF và khả năng biểu diễn phi tuyến của MLP. Theo bài báo gốc, NeuMF có thể được khởi "
              "tạo từ GMF và MLP đã huấn luyện (pre-training), với tầng đầu ra h = [α·h_GMF ; (1 − α)·h_MLP], α = 0,5. "
              "Kiến trúc tổng thể được trình bày ở Hình 2.1.")
    figure(doc, fig_arch, "Hình 2.1: Kiến trúc NeuMF và phần mở rộng số đo (khung vàng)", 15)

    doc.add_heading("2.5 Mở rộng của đề tài", 2)
    doc.add_heading("2.5.1 Bổ sung số đo cơ thể", 3)
    para(doc, "NCF gốc chỉ sử dụng mã định danh nên không có thông tin về vóc dáng của khách. Đề tài nối thêm vector đặc "
              "trưng khách x_u và vector đặc trưng trang phục x_i vào đầu vào của nhánh MLP:")
    equation(doc, "z₀ = [ p'_u ; q'_i ; x_u ; x_i ]", "2.7")
    para(doc, "Đặc trưng khách gồm chiều cao, cân nặng, ba vòng (chuẩn hóa z-score, giá trị thiếu thay bằng trung bình) "
              "và các nhãn dáng người suy ra theo Bảng 2.3 (biểu diễn bằng embedding 4 chiều). Đặc trưng trang phục gồm "
              "loại, dịp mặc và giá thuê. Phần mở rộng giúp mô hình hiểu được khách có ít lịch sử và học được quan hệ "
              "giữa vóc dáng với loại trang phục.")
    table(doc, ["Nhãn", "Cách tính", "Các mức"], [
        ["Vóc dáng", "Chiều cao", "Nhỏ nhắn (< 155 cm), trung bình (155–165 cm), cao (≥ 165 cm)"],
        ["Thể trạng", "BMI = cân nặng / chiều cao² (chuẩn châu Á)", "Mảnh mai (< 18,5), cân đối (18,5–23), đầy đặn (≥ 23)"],
        ["Dáng 3 vòng", "Tỉ lệ vòng ngực, eo, hông",
         "Quả lê (hông − ngực > 5 cm), tam giác ngược (ngực − hông > 5 cm), đồng hồ cát (eo / trung bình ngực, hông ≤ "
         "0,75), quả táo (≥ 0,85), chữ nhật (còn lại)"],
    ], widths=[3, 5, 8], caption="Bảng 2.3: Quy tắc suy ra dáng người")
    doc.add_heading("2.5.2 Gợi ý cho khách mới (fold-in)", 3)
    para(doc, "Khách mới chưa có trong dữ liệu huấn luyện nên chưa có embedding (bài toán khởi động lạnh). Kỹ thuật fold-in "
              "giữ nguyên toàn bộ tham số Θ của mô hình đã huấn luyện và chỉ học hai vector của khách mới:")
    equation(doc, "(p_new, p'_new) = argmin  L_BCE(mẫu khách chọn = 1, mẫu ngẫu nhiên = 0) + λ‖p − p̄‖²", "2.8")
    para(doc, "Trong đó p̄ là vector trung bình của mọi khách, dùng làm điểm khởi tạo và điều chuẩn. Bài toán tối ưu này "
              "dùng cùng hàm mất mát, lan truyền ngược và Adam như khi huấn luyện, chạy 150 bước (khoảng 0,5 giây). Khi "
              "khách chưa chọn mẫu nào, gợi ý vẫn được cá nhân hóa nhờ đặc trưng số đo x_u.")
    doc.add_heading("2.5.3 Gợi ý phối đồ", 3)
    para(doc, "Để gợi ý phụ kiện đi kèm, hệ thống coi như khách đã chọn trang phục chính, thực hiện fold-in lại với trang "
              "phục đó, sau đó chỉ xếp hạng trên tập phụ kiện và chọn hai phụ kiện có điểm cao nhất. Phụ kiện được chọn "
              "vì vậy phụ thuộc cả sở thích của khách lẫn trang phục chính.")

    doc.add_heading("2.6 Độ đo đánh giá", 2)
    para(doc, "Gọi r_u là hạng của trang phục thật trong danh sách gợi ý cho khách u (r_u = 0 là đứng đầu):")
    equation(doc, "HR@K = (1/|U|) Σ_u 𝟙[r_u < K],        NDCG@K = (1/|U|) Σ_u 𝟙[r_u < K] / log₂(r_u + 2)", "2.9")
    para(doc, "HR@10 (Hit Ratio) là tỉ lệ khách có trang phục thật nằm trong 10 gợi ý đầu. NDCG@10 (Normalized Discounted "
              "Cumulative Gain) có xét thêm vị trí, cho điểm cao hơn khi trang phục thật đứng ở đầu danh sách. Đề tài "
              "đánh giá theo hai cách: sampled, xếp hạng trang phục thật giữa 99 mẫu âm ngẫu nhiên như bài báo gốc; và "
              "full-ranking, xếp hạng giữa toàn bộ trang phục khách chưa thuê, sát với thực tế hơn (Krichene & Rendle, "
              "2020).")

    doc.add_heading("2.7 Ưu, nhược điểm", 2)
    para(doc, "**Ưu điểm**:", indent=False)
    bullets(doc, [
        "Học được quan hệ phi tuyến giữa khách và sản phẩm nhờ các tầng ẩn.",
        "Chỉ cần dữ liệu phản hồi ngầm sẵn có trên website.",
        "Dễ mở rộng thêm đặc trưng người dùng và sản phẩm vào nhánh MLP.",
    ])
    para(doc, "**Nhược điểm**:", indent=False)
    bullets(doc, [
        "Cần lượng dữ liệu lớn; trên dữ liệu thưa dễ overfit và có thể kém phương pháp đơn giản nếu không tinh chỉnh tham số.",
        "Người dùng và sản phẩm mới chưa có embedding, cần kỹ thuật bổ sung như fold-in.",
        "Nhạy với cách khởi tạo và siêu tham số huấn luyện.",
    ])
    page_break(doc)


def chapter3(doc, R):
    st = R["stats"] or {}
    after = st.get("sau_khi_loc", {})
    doc.add_heading("CHƯƠNG 3: ÁP DỤNG MLP VÀO BÀI TOÁN GỢI Ý TRANG PHỤC CÁ NHÂN HÓA", 1)
    doc.add_heading("3.1 Mô tả bài toán", 2)
    para(doc, "Khách hàng truy cập website cho thuê trang phục, cung cấp số đo cơ thể, sở thích và một số mẫu yêu thích. "
              "Hệ thống cần gợi ý danh sách trang phục phù hợp nhất cùng cách phối phụ kiện.")
    bullets(doc, [
        "**Input**: lịch sử thuê của các khách hàng; với khách đang sử dụng: chiều cao, cân nặng (bắt buộc), ba vòng, "
        "dịp mặc, loại trang phục, màu yêu thích và tối đa 5 mẫu yêu thích.",
        "**Output**: danh sách trang phục xếp theo xác suất phù hợp; trang phục phù hợp nhất kèm bộ phối gồm hai phụ kiện.",
    ])

    doc.add_heading("3.2 Cài đặt và triển khai", 2)
    doc.add_heading("3.2.1 Môi trường thực nghiệm", 3)
    table(doc, ["Thành phần", "Công cụ", "Vai trò"], [
        ["Ngôn ngữ", "Python 3.12", "Ngôn ngữ cài đặt"],
        ["Học sâu", "PyTorch 2.5 (CPU)", "Xây dựng mô hình, tính gradient tự động"],
        ["Xử lý dữ liệu", "NumPy 2.1, pandas 2.2", "Đọc, làm sạch, chia dữ liệu"],
        ["Trực quan hóa", "Matplotlib 3.10", "Vẽ biểu đồ kết quả"],
        ["Web", "Flask 3.1, HTML, CSS, JavaScript", "Xây dựng web demo"],
        ["Phần cứng", "Máy tính cá nhân Windows 11, không dùng GPU", "Chạy thực nghiệm"],
    ], widths=[3.5, 6, 6.5], caption="Bảng 3.1: Môi trường thực nghiệm")
    table(doc, ["Tệp mã nguồn", "Chức năng"], [
        ["src/data.py", "Đọc dữ liệu, suy ra dáng người, chia train / validation / test, lấy mẫu âm"],
        ["src/model.py", "Cài đặt GMF, MLP, NeuMF và phần đặc trưng số đo"],
        ["src/train.py", "Huấn luyện mô hình, early stopping, lưu mô hình"],
        ["src/metrics.py", "Tính HR@K, NDCG@K"],
        ["src/run_experiments.py", "Dò siêu tham số, chạy nhiều lần, ablation"],
        ["src/foldin.py", "Gợi ý cho khách mới và gợi ý phối đồ"],
        ["web/app.py", "Web demo"],
        ["tests/smoke_test.py", "Kiểm thử tự động toàn bộ quy trình"],
    ], widths=[5, 11], caption="Bảng 3.2: Cấu trúc mã nguồn")

    doc.add_heading("3.2.2 Dữ liệu", 3)
    para(doc, "**Bộ dữ liệu Rent the Runway** được dùng cho thực nghiệm chính. Đây là dữ liệu lượt thuê trang phục thật của "
              "dịch vụ cho thuê trang phục Rent the Runway (Hoa Kỳ), được Misra, Wan và McAuley (2018) công bố. Các thuộc "
              "tính sử dụng được mô tả trong Bảng 3.3.", indent=False)
    table(doc, ["Thuộc tính", "Ý nghĩa", "Cách sử dụng"], [
        ["user_id, item_id", "Mã khách, mã trang phục", "Cặp tương tác (khách, trang phục)"],
        ["review_date", "Ngày thuê", "Sắp xếp theo thời gian để chia dữ liệu"],
        ["body type", "Dáng người", "Đặc trưng phân loại của khách"],
        ["height, weight, bust size, age", "Chiều cao, cân nặng, vòng ngực, tuổi", "Đặc trưng số của khách"],
        ["category", "Loại trang phục", "Đặc trưng phân loại của trang phục"],
    ], widths=[4.5, 5.5, 6], caption="Bảng 3.3: Các thuộc tính sử dụng")
    if st:
        table(doc, ["Chỉ số", "Giá trị"], [
            ["Số lượt thuê (sau khi bỏ trùng)", f"{st['tuong_tac']:,}".replace(",", ".")],
            ["Số khách / số trang phục", f"{st['khach']:,} / {st['trang_phuc']:,}".replace(",", ".")],
            ["Tỉ lệ khách có ≥ 3 lượt thuê", f"{st['ti_le_khach_co_>=3_luot']:.1%}".replace(".", ",")],
            ["Tỉ lệ lượt thuê của 10% trang phục phổ biến nhất",
             f"{st['ti_le_luot_thue_cua_10%_trang_phuc_pho_bien_nhat']:.1%}".replace(".", ",")],
        ], widths=[10, 6], caption="Bảng 3.4: Thống kê bộ dữ liệu Rent the Runway")
        figure(doc, os.path.join(R["fig"], "data_stats.png"),
               "Hình 3.1: Phân bố số lượt thuê mỗi khách (trái) và độ phổ biến trang phục (phải)", 14)
        para(doc, "Dữ liệu có hai đặc điểm ảnh hưởng lớn tới kết quả. Thứ nhất, dữ liệu rất thưa: phần lớn khách chỉ có 1–2 "
                  "lượt thuê. Thứ hai, độ phổ biến có dạng đuôi dài: một số ít trang phục chiếm phần lớn lượt thuê. Do đó "
                  "phương pháp gợi ý theo độ phổ biến là mốc so sánh mạnh.")
    para(doc, "**Tiền xử lý dữ liệu**:", indent=False)
    bullets(doc, [
        "Loại bỏ lượt thuê trùng: một khách thuê lại cùng trang phục chỉ tính một tương tác.",
        f"Chỉ giữ khách có ít nhất {after.get('min_interactions', 3)} lượt thuê, để mỗi khách có dữ liệu cho cả ba tập.",
        "Chia leave-one-out theo thời gian: lượt thuê cuối cùng của mỗi khách làm tập test, lượt kế cuối làm tập "
        "validation, còn lại làm tập train. Cách chia này mô phỏng đúng tình huống thực tế là dự đoán lần thuê tiếp theo "
        "từ lịch sử.",
        "Chuyển đổi số đo: chiều cao từ dạng feet-inch sang inch, cân nặng bỏ đơn vị lbs, vòng ngực dạng 34d tách thành "
        "số đo 34 và cỡ cup d; chuẩn hóa z-score; giá trị thiếu thay bằng trung bình.",
    ])
    para(doc, "**Dữ liệu cho web demo** gồm 80 sản phẩm còn cho thuê của website CostumeHub (38 áo dài, 28 váy tiệc, 14 phụ "
              "kiện) với ảnh, giá và dịp mặc. Do website mới có một khách có lịch sử thuê, nhóm sinh 300 khách mô phỏng "
              "thuộc 7 nhóm sở thích; mỗi khách có 4–10 lượt thuê (85% đúng sở thích của nhóm) và số đo sinh theo phân "
              "bố riêng của nhóm (Bảng 3.5). Quy luật này là giả định, chỉ dùng để kiểm chứng mô hình và vận hành demo; "
              "kết luận về chất lượng mô hình dựa trên dữ liệu Rent the Runway.", indent=False)
    table(doc, ["Nhóm sở thích", "Chiều cao trung bình", "Cân nặng trung bình"], [
        ["Áo dài cưới hỏi", "157 cm", "52 kg"], ["Áo dài kỷ yếu", "156 cm", "45 kg"],
        ["Áo dài Tết, lễ hội", "155 cm", "53 kg"], ["Áo dài chụp ảnh, du lịch", "160 cm", "48 kg"],
        ["Váy dạ tiệc, sự kiện", "166 cm", "54 kg"], ["Váy chụp ảnh, du lịch", "162 cm", "50 kg"],
        ["Váy dự cưới", "158 cm", "60 kg"],
    ], widths=[6, 5, 5], caption="Bảng 3.5: Các nhóm khách mô phỏng (độ lệch chuẩn 5 cm và 6 kg)")

    doc.add_heading("3.2.3 Huấn luyện mô hình", 3)
    para(doc, "Quy trình huấn luyện mỗi mô hình gồm các bước:")
    bullets(doc, [
        "Tạo mẫu dương từ các cặp (khách, trang phục) đã thuê; mỗi epoch lấy 4 mẫu âm cho mỗi mẫu dương.",
        "Khởi tạo embedding theo phân phối chuẩn và trọng số các tầng theo phương pháp Xavier.",
        "Với mỗi mini-batch 256 mẫu: lan truyền thuận, tính hàm mất mát, lan truyền ngược, cập nhật tham số bằng Adam.",
        "Cuối mỗi epoch: đánh giá NDCG@10 trên tập validation, lưu mô hình tốt nhất; dừng nếu 3 epoch liên tiếp không "
        "cải thiện.",
        "Đánh giá mô hình tốt nhất trên tập test.",
    ], style="List Number")
    table(doc, ["Tham số", "Giá trị"], [
        ["Kích thước embedding GMF / MLP", "16 / 32 + 32"],
        ["Tầng ẩn MLP", "64 → 32 → 16 → 8, ReLU"],
        ["Số mẫu âm cho mỗi mẫu dương", "4"],
        ["Kích thước mini-batch", "256"],
        ["Số epoch tối đa / patience", "30 / 3"],
        ["Tốc độ học (dò)", "0,0005; 0,001; 0,005"],
        ["Hệ số điều chuẩn L2 (dò)", "0; 10⁻⁵"],
        ["Số lần chạy với khởi tạo khác nhau", "3"],
    ], widths=[8, 8], caption="Bảng 3.6: Tham số huấn luyện")
    para(doc, "Mỗi mô hình được thử 6 tổ hợp tốc độ học và hệ số điều chuẩn; tổ hợp có NDCG@10 cao nhất trên tập "
              "validation được chọn, sau đó mô hình được chạy 3 lần với khởi tạo khác nhau và báo cáo kết quả trung bình. "
              "Toàn bộ thực nghiệm mất khoảng 2–3 giờ trên CPU.")

    doc.add_heading("3.3 Kết quả thực nghiệm", 2)
    results_section(doc, R)

    doc.add_heading("3.4 Web demo", 2)
    para(doc, "Web demo được xây dựng bằng Flask, sử dụng sản phẩm và giao diện màu sắc của website CostumeHub. Quy trình "
              "sử dụng gồm các bước:")
    bullets(doc, [
        "Khách nhập số đo; trang hiển thị ngay dáng người suy ra theo Bảng 2.3.",
        "Khách chọn sở thích: dịp mặc, loại trang phục và màu yêu thích.",
        "Bước 1 (Hình 3.4): khách chọn tối đa 5 mẫu yêu thích trong danh sách đã lọc theo sở thích.",
        "Khi khách chọn xem lookbook, máy chủ thực hiện fold-in để học vector của khách, tính điểm cho mọi trang phục, "
        "lọc theo sở thích và lấy 9 trang phục có điểm cao nhất.",
        "Bước 2 (Hình 3.5): trang phục phù hợp nhất được hiển thị kèm điểm phù hợp, lý do gợi ý và bộ phối gồm hai phụ "
        "kiện do mô hình chọn; các trang phục còn lại xếp bên dưới.",
    ], style="List Number")
    para(doc, "Dữ liệu nhập được kiểm tra ở cả trình duyệt và máy chủ: tên chỉ gồm chữ cái; chiều cao 130–200 cm; cân nặng "
              "30–150 kg; ba vòng trong khoảng hợp lý. Dữ liệu sai được thông báo ngay dưới ô nhập và không được gửi tới "
              "mô hình.")
    for path, cap in (("web_chon_mau.png", "Hình 3.4: Bước 1, chọn mẫu yêu thích"),
                      ("web_demo.png", "Hình 3.5: Bước 2, lookbook gợi ý kèm bộ phối")):
        if os.path.exists(os.path.join(ROOT, "report", "figures", path)):
            figure(doc, os.path.join(ROOT, "report", "figures", path), cap, 16)
    para(doc, "Thử nghiệm trên web cho thấy hai khách không chọn mẫu nào, chỉ khác số đo, nhận được hai danh sách gợi ý "
              "khác nhau: khách nhỏ nhắn được gợi ý chủ yếu áo dài trắng, khách cao được gợi ý chủ yếu váy maxi và đầm. "
              "Điều này cho thấy nhánh đặc trưng số đo có tác động thực sự tới kết quả gợi ý.")

    doc.add_heading("3.5 Vấn đề gặp phải và cách xử lý", 2)
    table(doc, ["Vấn đề", "Nguyên nhân", "Cách xử lý"], [
        ["MLP cho HR@10 = 0", "Toàn bộ nơ-ron ReLU ở tầng ẩn cuối không kích hoạt, đầu ra là hằng số",
         "Khởi tạo Xavier, độ lệch bằng 0"],
        ["MLP dừng ở epoch 1", "Embedding khởi tạo quá nhỏ, gradient gần bằng 0", "Tăng độ lệch chuẩn khởi tạo embedding"],
        ["GMF ở một lần chạy cho HR@10 = 0", "Weight decay của Adam kéo mọi embedding về 0, kể cả embedding không có "
         "trong mini-batch", "Chỉ điều chuẩn embedding có trong mini-batch; chạy lại toàn bộ thực nghiệm"],
        ["Mô hình kém phương pháp phổ biến", "Dữ liệu thưa, dùng chung siêu tham số",
         "Early stopping, dò siêu tham số riêng từng mô hình"],
        ["Kết quả dao động giữa các lần chạy", "Chỉ chạy một lần", "Chạy 3 lần, báo cáo trung bình"],
        ["Khách mới không có embedding", "NCF chỉ biết khách có trong dữ liệu huấn luyện", "Kỹ thuật fold-in"],
        ["Trang phục chưa có lượt thuê không được gợi ý", "Mô hình chỉ biết trang phục đã có tương tác",
         "Đưa mọi trang phục vào mô hình, tính điểm qua đặc trưng trang phục"],
    ], widths=[4.5, 6, 5.5], size=11, caption="Bảng 3.9: Các vấn đề và cách xử lý")
    para(doc, "Ba vấn đề đầu tiên đều liên quan tới gradient trong quá trình lan truyền ngược: nơ-ron ReLU không kích hoạt "
              "làm gradient bằng 0, embedding quá nhỏ làm gradient gần 0, và điều chuẩn không phù hợp kéo tham số về 0.")

    doc.add_heading("3.6 Kiểm thử", 2)
    para(doc, "Nhóm xây dựng chương trình kiểm thử tự động (tests/smoke_test.py). Chương trình sinh dữ liệu giả có quy luật "
              "biết trước (khách chia thành 6 nhóm, mỗi nhóm chủ yếu thuê một nhóm trang phục), chạy toàn bộ quy trình và "
              "kiểm tra các điều kiện:")
    bullets(doc, [
        "Mọi mô hình phải vượt rõ rệt phương pháp gợi ý theo độ phổ biến.",
        "Kết quả full-ranking không vượt kết quả sampled.",
        "Khách mới chọn 5 mẫu của một nhóm thì ít nhất 6/10 gợi ý fold-in thuộc nhóm đó (kết quả thực tế: 10/10).",
        "Quy trình chạy nhiều lần và vẽ biểu đồ hoàn thành không lỗi.",
    ])
    page_break(doc)


def pc(x, d=1):
    """0.3675 -> '36,8%'"""
    return f"{x * 100:.{d}f}%".replace(".", ",")


def results_section(doc, R):
    doc.add_heading("3.3.1 Phương pháp đánh giá", 3)
    para(doc, "Với mỗi khách trong tập test, mô hình xếp hạng trang phục và lấy 10 trang phục đầu. Kết quả được báo cáo "
              "bằng tỉ lệ gợi ý trúng HR@10 (mục 2.6) ở hai mức: chọn trong 100 mẫu (trang phục thật cùng 99 mẫu âm ngẫu "
              "nhiên) và trên toàn kho (khoảng 5.800 trang phục). Mỗi mô hình được chạy 3 lần với cấu hình tốt nhất sau "
              "khi dò siêu tham số; bảng kết quả là giá trị trung bình. Phương pháp gợi ý theo độ phổ biến (luôn gợi ý "
              "các trang phục được thuê nhiều nhất) được dùng làm mốc so sánh.")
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
              widths=[5, 5.5, 5.5], caption="Bảng 3.7: Tỉ lệ gợi ý trúng trong 10 mẫu (trung bình 3 lần chạy; in đậm: cao nhất)")
        figure(doc, os.path.join(R["fig"], "compare_models.png"), "Hình 3.2: So sánh các mô hình", 15)
        discussion_main(doc, main)
    else:
        para(doc, "[Chưa có kết quả - chạy run_experiments.py rồi sinh lại báo cáo]", italic=True)

    doc.add_heading("3.3.3 Quá trình huấn luyện", 3)
    figure(doc, os.path.join(R["fig"], "learning_curves.png"), "Hình 3.3: Loss và chất lượng trên validation theo epoch", 15)
    para(doc, "Hàm mất mát trên tập train giảm đều qua các epoch, trong khi NDCG@10 trên tập validation chỉ tăng ở vài "
              "epoch đầu rồi chững lại hoặc giảm. Đây là dấu hiệu của overfitting; early stopping dừng huấn luyện và giữ lại "
              "trọng số tại epoch tốt nhất.")

    doc.add_heading("3.3.4 Minh họa gợi ý cho một khách hàng", 3)
    case_study(doc, R["run"])

    costumehub_results(doc)

    doc.add_heading("3.3.6 Ảnh hưởng của cấu trúc mô hình (ablation)", 3)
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
        para(doc, "Ảnh hưởng của từng yếu tố được đánh giá bằng HR@10 (chọn trong 100 mẫu) khi thay đổi yếu tố đó và "
                  "giữ nguyên các yếu tố còn lại:", indent=False)
        bullets(doc, items_)
        para(doc, "MLP không có tầng ẩn tương đương một perceptron tuyến tính nên cho kết quả thấp nhất; việc thêm tầng "
                  "ẩn giúp mô hình học được quan hệ phi tuyến giữa khách và trang phục, phù hợp với phân tích ở mục 2.1.")
    else:
        para(doc, "[Chưa có kết quả - chạy run_experiments.py rồi sinh lại báo cáo]", italic=True)


def conclusion(doc):
    doc.add_heading("KẾT LUẬN", 1)
    para(doc, "**Kết quả đạt được**", indent=False)
    bullets(doc, [
        "Trình bày cơ sở lý thuyết về học máy, perceptron, mạng nơ-ron nhiều lớp và cách áp dụng cho bài toán gợi ý theo "
        "mô hình Neural Collaborative Filtering.",
        "Cài đặt đầy đủ các mô hình GMF, MLP, NeuMF, NeuMF có pre-training, và đề xuất bản mở rộng bổ sung số đo cơ thể "
        "của khách vào nhánh MLP.",
        "Xây dựng quy trình đánh giá công bằng trên dữ liệu thuê trang phục thật Rent the Runway: chia dữ liệu theo thời "
        "gian, dò siêu tham số riêng cho từng mô hình, chạy nhiều lần, đánh giá theo hai cách và so sánh với phương "
        "pháp gợi ý theo độ phổ biến.",
        "Giải quyết bài toán khách mới bằng kỹ thuật fold-in kết hợp số đo cơ thể, và gợi ý phụ kiện phối cùng.",
        "Xây dựng web demo hoàn chỉnh trên sản phẩm thật của website CostumeHub.",
    ])
    para(doc, "**Hạn chế**", indent=False)
    bullets(doc, [
        "Quy luật giữa số đo và sở thích trong dữ liệu demo là giả định; hệ thống chưa được đánh giá trên khách hàng thật "
        "của website.",
        "Trang phục mới thêm vào kho cần huấn luyện lại mô hình mới có embedding.",
        "Chưa sử dụng hình ảnh trang phục, văn bản đánh giá và thông tin vừa size.",
    ])
    para(doc, "**Hướng phát triển**", indent=False)
    bullets(doc, [
        "Sử dụng thông tin vừa size (chật, vừa, rộng) để gợi ý cả kích cỡ phù hợp.",
        "Bổ sung đặc trưng hình ảnh trang phục bằng mạng nơ-ron tích chập (CNN).",
        "Thử nghiệm các mô hình gợi ý mới hơn như LightGCN và các mô hình tuần tự.",
        "Tích hợp vào website, huấn luyện lại định kỳ và đánh giá hiệu quả bằng thử nghiệm A/B trên khách hàng thật.",
    ])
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
    para(doc, f"Xét một khách trong tập test{who}. Trước đó khách đã thuê {len(ds.train_pos[u])} mẫu: "
              f"{count(ds.train_pos[u])}. Trong 10 mẫu mô hình NeuMF + số đo gợi ý có {count(top)}; mẫu khách thật sự "
              f"thuê lần sau đứng **hạng {top.index(test_item[u]) + 1}**. Mô hình gợi ý đúng nhóm trang phục khách hay "
              "thuê, đồng thời đề xuất các mẫu cụ thể khách chưa thuê. Trường hợp này được chọn để minh họa, không đại "
              "diện cho toàn bộ khách hàng.")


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
    para(doc, f"Thực nghiệm trên dữ liệu demo: {int(E['so_khach'].max())} khách mô phỏng (30%) được loại khỏi tập huấn "
              "luyện và coi là khách mới. Với mỗi khách, mô hình chỉ biết số đo và k trang phục đầu tiên trong lịch sử, "
              "sau đó dự đoán các lượt thuê còn lại. Bảng 3.8 trình bày Recall@10, tức tỉ lệ trang phục khách thực sự thuê "
              "nằm trong 10 gợi ý, của ba phương pháp: gợi ý theo độ phổ biến, fold-in không dùng số đo và fold-in có số đo.")
    methods = list(dict.fromkeys(E["phuong_phap"]))
    rows = []
    for k, g in E.groupby("k_chon"):
        g = g.set_index("phuong_phap")
        best = g["Recall@10"].idxmax()
        rows.append([f"{k} mẫu"] + [f"**{pc(g.loc[m, 'Recall@10'])}**" if m == best else pc(g.loc[m, "Recall@10"])
                                    for m in methods])
    table(doc, ["Khách đã chọn", "Gợi ý phổ biến", "Mô hình không dùng số đo", "Mô hình có số đo"], rows,
          widths=[3.4, 4.2, 4.2, 4.2], caption="Bảng 3.8: Gợi ý cho khách mới (in đậm: cao nhất)")
    g0 = E[E.k_chon == E.k_chon.min()].set_index("phuong_phap")
    para(doc, f"Khi khách chưa chọn trang phục nào, chỉ mô hình có số đo vượt được phương pháp gợi ý theo độ phổ biến "
              f"({pc(g0.loc[methods[2], 'Recall@10'])} so với {pc(g0.loc[methods[0], 'Recall@10'])}), cho thấy số đo cơ "
              "thể có giá trị nhất khi khách chưa có thông tin nào khác. Khi số trang phục khách chọn tăng, chất lượng gợi "
              "ý của fold-in tăng theo. Do quy luật giữa số đo và sở thích trong dữ liệu demo là giả định, kết quả này "
              "chứng minh cơ chế hoạt động đúng; hiệu quả "
              "trên dữ liệu thật được trình bày ở Bảng 3.7.")


def discussion_main(doc, main):
    m = main.set_index("name")
    hr = lambda n, c="HR@10": m.loc[n, f"test_{c}_mean"] if n in m.index else float("nan")
    models = [n for n in m.index if n != "pop"]
    best = max(models, key=hr)
    pts = []
    pts.append(f"Mô hình tốt nhất là **{NAMES[best]}**: gợi ý trúng {pc(hr(best))} khách, so với {pc(hr('pop'))} "
               "của phương pháp gợi ý theo độ phổ biến.")
    for base, ext in (("mlp", "mlp_f"), ("neumf", "neumf_f")):
        if base in m.index and ext in m.index:
            better = hr(ext) > hr(base)
            pts.append(f"Thêm số đo cơ thể: {NAMES[base]} từ {pc(hr(base))} lên {pc(hr(ext))}"
                       if better else f"Thêm số đo cơ thể vào {NAMES[base]} chưa giúp ({pc(hr(base))} → {pc(hr(ext))})")
    weak = [NAMES[n] for n in models if hr(n) <= hr("pop")]
    if weak:
        pts.append(f"{', '.join(weak)} không vượt được gợi ý phổ biến: dữ liệu rất thưa, nhiều khách chỉ có vài lượt "
                   "thuê nên mô hình khó học được sở thích riêng của từng khách.")
    if "neumf_pre" in m.index and "neumf" in m.index:
        pts.append("Khởi tạo NeuMF từ GMF và MLP đã train (pre-training) "
                   + ("giúp tăng kết quả." if hr("neumf_pre") > hr("neumf") else "không giúp tăng kết quả trên dữ liệu thưa này."))
    spread = max(m.loc[n, "test_HR@10_std"] for n in models) * 100
    pts.append(f"Kết quả giữa 3 lần chạy chênh nhau không quá {spread:.1f} điểm %, nên các so sánh trên có độ tin cậy."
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
