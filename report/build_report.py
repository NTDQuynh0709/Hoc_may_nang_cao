"""Sinh báo cáo Word (.docx) môn Học máy nâng cao từ dữ liệu và kết quả chạy thật.

  python report/build_report.py         # ghi report/BaoCao_HocMayNangCao_MLP.docx

Mọi số liệu đọc từ data/, runs/web_content.pt, runs/experiments_summary.csv và runs/figures/*.png
(chạy src/experiments.py trước). Mở file trong Word, nếu được hỏi cập nhật mục lục thì chọn Yes.
"""
import argparse
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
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
    elif align == "right":
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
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


# ====================================================================== số liệu thật từ dữ liệu + kết quả chạy

def vn(x, d=3):
    return "–" if x is None or pd.isna(x) else f"{x:.{d}f}".replace(".", ",")


def th(n):
    """Số nguyên có dấu chấm ngăn nghìn: 2984 -> '2.984'."""
    return f"{int(n):,}".replace(",", ".")


def pmv(m, s, d=3):
    return f"{vn(m, d)} ± {vn(s, d)}"


def load_numbers():
    sys.path.insert(0, os.path.join(ROOT, "src"))
    import data as D
    import simulate as S
    import torch
    from model import load_model
    from train import rank_items, score_items
    rents, users, items = D.load()
    ck_path = os.path.join(ROOT, "runs", "web_content.pt")
    model, ck = load_model(ck_path)
    summ = pd.read_csv(os.path.join(ROOT, "runs", "experiments_summary.csv"))
    item_X = D.item_matrix(items)
    pop = np.array(ck["item_pop"])

    def top(h, w, b=None, wa=None, hp=None, k=5):
        prof = D.body_profile(h, w, b, wa, hp)
        prob = score_items(model, D.user_vector(prof, ck["scaler"]), item_X)
        rows = []
        for i in rank_items(prob, pop)[:k]:
            r = items.loc[i]
            rows.append([r["name"], ", ".join(str(r[c]) for c, _, _ in D.ITEM_ATTRS), f"{round(prob[i] * 100)}%"])
        labels = [prof[x] for x in ("voc_dang", "the_trang", "dang_3_vong") if prof[x]]
        return labels, rows

    return {"D": D, "S": S, "rents": rents, "users": users, "items": items, "ck": ck, "summ": summ,
            "examples": [((150, 44, 80, 62, 89), top(150, 44, 80, 62, 89)), ((172, 56, 86, 64, 88), top(172, 56, 86, 64, 88))]}


# ====================================================================== hình kiến trúc MLP

def draw_architecture(path, sizes):
    fig, ax = plt.subplots(figsize=(10, 4.2))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 4.2)
    ax.axis("off")
    n_h = len(sizes) - 2
    names = ["Đầu vào"] + (["Tầng ẩn"] if n_h == 1 else [f"Tầng ẩn {k + 1}" for k in range(n_h)]) + ["Đầu ra"]
    subs = ["17 số dáng người\n+ 10 số kiểu dáng"] + ["Linear + ReLU"] * n_h + ["Linear + sigmoid\n→ điểm phù hợp"]
    colors = ["white"] * len(sizes)
    xs = np.linspace(0.4, 10 - 0.4 - 1.7, len(sizes))
    for k, (x, n) in enumerate(zip(xs, sizes)):
        ax.add_patch(plt.Rectangle((x, 1.0), 1.7, 2.2, fc=colors[k], ec="#333", lw=1.2))
        ax.text(x + 0.85, 2.85, names[k], ha="center", va="center", fontsize=10)
        ax.text(x + 0.85, 2.2, str(n), ha="center", va="center", fontsize=20, fontweight="bold")
        ax.text(x + 0.85, 1.45, subs[k], ha="center", va="center", fontsize=8.5)
        if k:
            ax.annotate("", xy=(x, 2.1), xytext=(xs[k - 1] + 1.7, 2.1), arrowprops=dict(arrowstyle="->", color="#333", lw=1.2))
            ax.text(x + 0.85, 0.75, f"{sizes[k - 1] * n + n} tham số", ha="center", fontsize=8.5, color="#333")
    fig.tight_layout()
    fig.savefig(path, dpi=170)
    plt.close(fig)


def draw_flow(path):
    """Hình quy trình gợi ý cho một khách."""
    fig, ax = plt.subplots(figsize=(11, 3.6))
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 3.6)
    ax.axis("off")

    def box(x, y, w, h, text, fc):
        ax.add_patch(plt.Rectangle((x, y), w, h, fc=fc, ec="#333", lw=1.1))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=9.5)

    def arrow(x1, y1, x2, y2):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="->", color="#333", lw=1.2))

    box(0.1, 2.2, 2.0, 1.1, "Số đo khách\n(chiều cao, cân nặng,\nba vòng)", "white")
    box(2.6, 2.2, 1.9, 1.1, "Dáng người\n→ 17 số", "white")
    box(0.1, 0.3, 2.0, 1.1, "66 trang phục\n(kiểu dáng)", "white")
    box(2.6, 0.3, 1.9, 1.1, "Kiểu dáng\n→ 10 số / mẫu", "white")
    box(5.0, 1.0, 1.6, 1.6, "Mạng MLP\n27 → 16 → 1", "white")
    box(7.1, 1.25, 1.6, 1.1, "Điểm phù hợp\ncủa từng mẫu", "white")
    box(9.2, 1.25, 1.7, 1.1, "Lọc dịp, loại\n→ top 9\n+ size gợi ý", "white")
    arrow(2.1, 2.75, 2.6, 2.75)
    arrow(2.1, 0.85, 2.6, 0.85)
    arrow(4.5, 2.75, 5.0, 2.2)
    arrow(4.5, 0.85, 5.0, 1.4)
    arrow(6.6, 1.8, 7.1, 1.8)
    arrow(8.7, 1.8, 9.2, 1.8)
    fig.tight_layout()
    fig.savefig(path, dpi=170)
    plt.close(fig)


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
                         ("Ngành", "CÔNG NGHỆ THÔNG TIN"), ("Lớp", "……………………………"), ("Khóa", "……………………………")):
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
    para(doc, "Trang", align="right", indent=False)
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
    para(doc, "Khi thuê trang phục cho một dịp quan trọng như đám cưới, kỷ yếu hay dạ tiệc, khách hàng thường phải tự xem "
              "hàng chục mẫu và tự phán đoán mẫu nào hợp với vóc dáng của mình. Cùng một chiếc đầm dạ hội dáng dài, người "
              "cao và mảnh mặc rất tôn dáng nhưng người nhỏ nhắn có thể trông thấp hơn; váy xòe chữ A giúp người dáng quả lê "
              "che phần hông nhưng không phải lựa chọn tốt nhất với người dáng đồng hồ cát. Trong khi đó, các website cho "
              "thuê thường hiển thị cùng một danh sách cho mọi khách hàng.")
    para(doc, "Nhóm em áp dụng mạng nơ-ron perceptron nhiều lớp (MLP) để học quan hệ giữa dáng người (suy ra từ số đo cơ "
              "thể) và kiểu dáng trang phục (phom, độ dài, phần vai, chất liệu) từ lịch sử thuê, từ đó gợi ý cho mỗi khách "
              "những mẫu hợp với dáng người của họ. Vì vậy nhóm em chọn đề tài: "
              f"\"{TITLE}\".")
    para(doc, "**Mục tiêu của đề tài**", indent=False)
    bullets(doc, [
        "Nghiên cứu perceptron, mạng nơ-ron nhiều lớp, thuật toán lan truyền ngược và các kỹ thuật chống overfitting.",
        "Xây dựng biểu diễn đặc trưng cho dáng người và kiểu dáng trang phục; cài đặt mạng MLP bằng Python và PyTorch.",
        "Đánh giá mô hình trên khách hàng chưa từng thấy, chọn kiến trúc bằng tập validation, so sánh với mô hình tuyến tính "
        "và phương pháp gợi ý theo độ phổ biến.",
        "Xây dựng web demo gợi ý trang phục trên sản phẩm của website cho thuê trang phục CostumeHub.",
    ])
    para(doc, "**Phạm vi nghiên cứu**: trang phục nữ (áo dài, váy tiệc); dữ liệu khách hàng và lượt thuê là dữ liệu mô "
              "phỏng; không sử dụng hình ảnh sản phẩm.", indent=False)
    para(doc, "**Cấu trúc báo cáo** gồm các chương:", indent=False)
    bullets(doc, [
        "Chương 1: Tổng quan về học máy.",
        "Chương 2: Bài toán gợi ý trang phục theo số đo cơ thể (giới thiệu bài toán, mạng MLP và các thuật toán, "
        "thư viện, quy trình).",
        "Chương 3: Xây dựng và đánh giá hệ thống (dữ liệu, đặc trưng, huấn luyện, thực nghiệm, web demo).",
    ])
    page_break(doc)


def chapter1(doc):
    doc.add_heading("CHƯƠNG 1: TỔNG QUAN VỀ HỌC MÁY", 1)
    doc.add_heading("1.1 Học máy là gì?", 2)
    para(doc, "Học máy (machine learning) là một lĩnh vực của trí tuệ nhân tạo, nghiên cứu các phương pháp giúp máy tính "
              "tự học quy luật từ dữ liệu thay vì được lập trình sẵn từng luật xử lý. Một mô hình học máy gồm các tham "
              "số; quá trình huấn luyện điều chỉnh các tham số này sao cho sai số giữa dự đoán và giá trị thực tế, được "
              "đo bằng hàm mất mát, trên dữ liệu huấn luyện là nhỏ nhất. Sau khi huấn luyện, mô hình được dùng để dự "
              "đoán cho dữ liệu mới mà nó chưa từng thấy.")
    para(doc, "Học máy có vai trò quan trọng vì nhiều bài toán thực tế có quy luật quá phức tạp để mô tả bằng các luật "
              "viết tay, trong khi dữ liệu về chúng ngày càng dồi dào. Các mốc phát triển liên quan tới đề tài được tóm "
              "tắt trong Bảng 1.1.")
    table(doc, ["Năm", "Sự kiện"], [
        ["1958", "Rosenblatt đề xuất perceptron, mô hình nơ-ron nhân tạo đầu tiên có khả năng học"],
        ["1969", "Minsky và Papert chỉ ra perceptron một lớp không giải được bài toán XOR"],
        ["1986", "Rumelhart, Hinton và Williams công bố thuật toán lan truyền ngược để huấn luyện mạng nhiều tầng"],
        ["1989", "Cybenko chứng minh định lý xấp xỉ vạn năng cho mạng nơ-ron một tầng ẩn"],
        ["2015", "Kingma và Ba đề xuất thuật toán tối ưu Adam"],
        ["2016–2017", "Các mô hình gợi ý dùng mạng nơ-ron (Wide & Deep của Google, Neural Collaborative Filtering) "
                      "được áp dụng rộng rãi"],
    ], widths=[2.5, 13.5], caption="Bảng 1.1: Các mốc phát triển liên quan tới đề tài")
    para(doc, "Quy trình xây dựng một mô hình học máy gồm các bước:")
    bullets(doc, [
        "Thu thập dữ liệu liên quan tới bài toán.",
        "Tiền xử lý và trích chọn đặc trưng: làm sạch, xử lý giá trị thiếu, mã hóa biến phân loại, chuẩn hóa dữ liệu số.",
        "Chia dữ liệu thành tập huấn luyện (train) để cập nhật tham số, tập kiểm định (validation) để chọn mô hình và "
        "thời điểm dừng, và tập kiểm tra (test) chỉ dùng một lần để đánh giá cuối cùng.",
        "Lựa chọn mô hình và huấn luyện trên tập train.",
        "Đánh giá trên tập test và so sánh với phương pháp cơ sở.",
        "Triển khai mô hình vào ứng dụng.",
    ], style="List Number")
    para(doc, "Trong quá trình huấn luyện cần tránh hai hiện tượng: underfitting, khi mô hình quá đơn giản và sai nhiều "
              "trên cả tập train lẫn tập test; và overfitting, khi mô hình ghi nhớ dữ liệu train nhưng dự đoán kém trên "
              "dữ liệu mới. Tập test không được dùng vào bất kỳ lựa chọn nào trong quá trình xây dựng mô hình; nếu dùng, "
              "kết quả đánh giá sẽ lạc quan hơn thực tế (rò rỉ dữ liệu).")

    doc.add_heading("1.2 Các phương pháp học máy", 2)
    para(doc, "Theo dạng dữ liệu và cách học, học máy được chia thành ba nhóm chính (Bảng 1.2).")
    table(doc, ["Phương pháp", "Dữ liệu", "Bài toán điển hình", "Thuật toán tiêu biểu"], [
        ["Học có giám sát", "Có nhãn", "Phân loại, hồi quy",
         "Hồi quy tuyến tính, hồi quy logistic, SVM, cây quyết định, mạng nơ-ron"],
        ["Học không giám sát", "Không có nhãn", "Phân cụm, giảm chiều", "K-means, PCA"],
        ["Học củng cố", "Phần thưởng từ môi trường", "Ra quyết định tuần tự", "Q-learning"],
    ], widths=[3.2, 3.2, 4, 5.6], caption="Bảng 1.2: Các phương pháp học máy")
    doc.add_heading("1.2.1 Học có giám sát", 3)
    para(doc, "Trong học có giám sát (supervised learning), mỗi mẫu dữ liệu huấn luyện gồm đầu vào x và nhãn đúng y. Mô "
              "hình học một hàm f sao cho f(x) gần với y nhất, rồi dùng hàm này dự đoán nhãn cho dữ liệu mới. Khi nhãn là "
              "giá trị rời rạc, bài toán gọi là phân loại (ví dụ: thư rác hay không); khi nhãn là giá trị liên tục, bài toán "
              "gọi là hồi quy (ví dụ: dự đoán giá nhà). Đề tài thuộc nhóm này, cụ thể là phân loại nhị phân: với mỗi cặp "
              "(khách hàng, trang phục), mô hình dự đoán khách có thuê trang phục đó hay không.")
    doc.add_heading("1.2.2 Học không giám sát", 3)
    para(doc, "Trong học không giám sát (unsupervised learning), dữ liệu không có nhãn. Mô hình tự tìm cấu trúc ẩn trong dữ "
              "liệu, chẳng hạn gom các khách hàng có hành vi giống nhau thành nhóm (phân cụm bằng K-means) hoặc giảm số "
              "chiều dữ liệu mà vẫn giữ lại nhiều thông tin nhất (PCA).")
    doc.add_heading("1.2.3 Học củng cố", 3)
    para(doc, "Trong học củng cố (reinforcement learning), một tác tử tương tác với môi trường: tại mỗi bước nó chọn một "
              "hành động và nhận về phần thưởng. Mục tiêu là học chiến lược chọn hành động để tổng phần thưởng về lâu dài "
              "là lớn nhất. Học củng cố được dùng trong điều khiển robot, chơi cờ và trò chơi điện tử.")

    doc.add_heading("1.3 Ứng dụng của học máy", 2)
    doc.add_heading("1.3.1 Nhận dạng hình ảnh", 3)
    para(doc, "Học máy, đặc biệt là mạng nơ-ron tích chập, được dùng để nhận dạng khuôn mặt, đọc chữ viết tay, phát hiện "
              "đối tượng trong ảnh và video, hỗ trợ chẩn đoán bệnh từ ảnh X-quang. Các hệ thống này học trực tiếp từ hàng "
              "triệu ảnh đã gán nhãn.")
    doc.add_heading("1.3.2 Nhận dạng giọng nói", 3)
    para(doc, "Các trợ lý ảo như Google Assistant, Siri dùng học máy để chuyển giọng nói thành văn bản và hiểu yêu cầu của "
              "người dùng. Mô hình học quan hệ giữa tín hiệu âm thanh và các từ từ một lượng lớn bản ghi có lời thoại.")
    doc.add_heading("1.3.3 Hệ thống gợi ý", 3)
    para(doc, "Hệ gợi ý (recommender system) dự đoán mức độ quan tâm của người dùng đối với sản phẩm và đề xuất những sản "
              "phẩm phù hợp nhất, ví dụ gợi ý sản phẩm trên Amazon, Shopee, phim trên Netflix, video trên YouTube. Đây là "
              "hướng ứng dụng của đề tài. Có ba cách tiếp cận chính (Bảng 1.3).")
    table(doc, ["Phương pháp", "Ý tưởng", "Ưu điểm", "Hạn chế"], [
        ["Dựa trên nội dung", "Dùng đặc trưng của người dùng và sản phẩm", "Gợi ý được cho người dùng mới",
         "Phụ thuộc chất lượng đặc trưng"],
        ["Lọc cộng tác", "Người dùng có lịch sử giống nhau thì có sở thích giống nhau", "Khám phá được sở thích ẩn",
         "Không gợi ý được cho người dùng mới chưa có lịch sử"],
        ["Kết hợp", "Học từ lịch sử nhưng biểu diễn người dùng, sản phẩm bằng đặc trưng", "Tận dụng ưu điểm của cả hai",
         "Mô hình phức tạp hơn"],
    ], widths=[3.2, 5, 3.8, 4], caption="Bảng 1.3: Các cách tiếp cận xây dựng hệ gợi ý")

    doc.add_heading("1.4 Tương lai của học máy là gì?", 2)
    para(doc, "Học máy đang phát triển theo nhiều hướng. Các mô hình nền tảng lớn được huấn luyện trên dữ liệu khổng lồ và "
              "dùng lại cho nhiều bài toán khác nhau. Học máy ngày càng được đưa vào thiết bị nhỏ như điện thoại, camera "
              "để xử lý ngay tại chỗ. Bên cạnh độ chính xác, các yêu cầu về khả năng giải thích, tính công bằng và bảo vệ "
              "dữ liệu cá nhân ngày càng được chú trọng.")
    para(doc, "Trong thương mại điện tử và thời trang, xu hướng là cá nhân hóa sâu hơn: gợi ý không chỉ dựa trên lịch sử "
              "mua mà còn dựa trên đặc điểm của chính khách hàng như vóc dáng, số đo, phong cách. Đề tài là một bước nhỏ "
              "theo hướng này.")
    page_break(doc)


def chapter2(doc, N, figs):
    D, items, ck = N["D"], N["items"], N["ck"]
    doc.add_heading("CHƯƠNG 2: BÀI TOÁN GỢI Ý TRANG PHỤC THEO SỐ ĐO CƠ THỂ", 1)
    doc.add_heading("2.1 Giới thiệu về bài toán", 2)
    para(doc, "Khi thuê trang phục cho một dịp quan trọng như đám cưới, kỷ yếu hay dạ tiệc, khách hàng thường phải tự xem "
              "hàng chục mẫu và tự phán đoán mẫu nào hợp với vóc dáng của mình. Bài toán đặt ra: khách nhập số đo cơ thể "
              "(chiều cao, cân nặng, ba vòng) và chọn dịp mặc, loại trang phục mong muốn; hệ thống trả về danh sách trang "
              "phục xếp theo mức độ hợp với dáng người của khách, kèm size gợi ý.")
    para(doc, "Ý tưởng cốt lõi của đề tài là **dáng người × kiểu dáng trang phục**. Số đo cơ thể không quyết định khách đi "
              "dịp nào hay cần áo dài hay váy; đó là nhu cầu của khách. Số đo quyết định kiểu dáng nào hợp: phom ôm hay "
              "xòe, độ dài, phần vai, chất liệu. Vì vậy hệ thống tách thành ba phần với vai trò khác nhau (Bảng 2.1).")
    table(doc, ["Thành phần", "Vai trò", "Phương pháp"], [
        ["Dịp mặc, loại trang phục", "Lọc theo nhu cầu khách chọn", "Lọc theo điều kiện"],
        ["Mạng MLP", "Xếp hạng trang phục theo mức hợp giữa dáng người và kiểu dáng", "Học máy (trọng tâm đề tài)"],
        ["Size gợi ý", "Chọn size vừa với số đo theo bảng size của từng mẫu", "Quy tắc so sánh, không phải học máy"],
    ], widths=[4, 7, 5], caption="Bảng 2.1: Các thành phần của hệ thống")
    para(doc, "Phần học máy được phát biểu là bài toán **phân loại nhị phân có giám sát**:")
    bullets(doc, [
        f"**Đầu vào**: vector {ck['n_in']} số, ghép từ {D.N_USER_FEATURES} số mô tả dáng người của khách và "
        f"{D.N_ITEM_FEATURES} số mô tả kiểu dáng của trang phục.",
        "**Nhãn**: 1 nếu khách đã thuê trang phục đó, 0 với trang phục khách chưa thuê.",
        "**Đầu ra**: điểm phù hợp trong khoảng (0, 1). Khi gợi ý, mạng chấm điểm mọi trang phục còn lại sau bước lọc "
        "và sắp xếp giảm dần.",
    ])
    para(doc, "Cách làm này thuộc hướng kết hợp ở mục 1.3.3: mạng học từ lịch sử thuê của nhiều khách, nhưng mỗi khách được "
              "biểu diễn bằng đặc trưng dáng người và mỗi trang phục bằng đặc trưng kiểu dáng. Nhờ vậy khách mới chỉ cần "
              "nhập số đo là nhận được gợi ý, không cần lịch sử thuê.")

    doc.add_heading("2.2 Công nghệ và các thuật toán đã sử dụng", 2)
    doc.add_heading("2.2.1 Perceptron và mạng nơ-ron perceptron nhiều lớp (MLP)", 3)
    para(doc, "Perceptron là mô hình một nơ-ron nhân tạo. Nơ-ron nhận vector đầu vào x, tính tổng có trọng số với vector "
              "trọng số w và độ lệch b, sau đó đưa qua hàm kích hoạt:")
    equation(doc, "z = wᵀx + b,        ŷ = σ(z) = 1 / (1 + e⁻ᶻ)", "2.1")
    para(doc, "Hàm sigmoid σ ánh xạ z về khoảng (0, 1). Khi dùng sigmoid và hàm mất mát cross-entropy, perceptron chính là "
              "mô hình hồi quy logistic. Siêu phẳng wᵀx + b = 0 chia không gian đầu vào thành hai miền, do đó perceptron chỉ "
              "phân tách được dữ liệu tách được tuyến tính. Bài toán XOR (Bảng 2.2) là ví dụ kinh điển perceptron một lớp "
              "không giải được, vì không tồn tại đường thẳng nào tách các điểm (0, 1), (1, 0) khỏi (0, 0), (1, 1).")
    table(doc, ["x₁", "x₂", "XOR"], [["0", "0", "0"], ["0", "1", "1"], ["1", "0", "1"], ["1", "1", "0"]],
          widths=[3, 3, 3], caption="Bảng 2.2: Bài toán XOR")
    para(doc, "Bài toán của đề tài có tính chất tương tự XOR: phom xòe chữ A hợp với người dáng quả lê nhưng không phải lựa "
              "chọn tốt nhất cho người dáng đồng hồ cát; váy dài hợp người cao nhưng không hợp người nhỏ nhắn. Mức hợp phụ "
              "thuộc vào **sự kết hợp** giữa dáng người và kiểu dáng, nên mô hình tuyến tính không học được.")
    para(doc, "MLP khắc phục hạn chế này bằng cách ghép nhiều tầng nơ-ron: tầng đầu vào, một hoặc nhiều tầng ẩn và tầng đầu "
              "ra. Đầu ra của tầng l được tính từ đầu ra của tầng trước:")
    equation(doc, "a⁽ˡ⁾ = ReLU( W⁽ˡ⁾ a⁽ˡ⁻¹⁾ + b⁽ˡ⁾ ),        ReLU(z) = max(0, z)", "2.2")
    para(doc, "Hàm kích hoạt phi tuyến ở tầng ẩn là điều kiện để MLP biểu diễn được quan hệ không tách được tuyến tính: nếu "
              "bỏ hàm kích hoạt, nhiều tầng tuyến tính ghép lại vẫn chỉ là một hàm tuyến tính. ReLU được dùng vì tính toán "
              "đơn giản và hạn chế hiện tượng gradient tiêu biến. Tầng đầu ra dùng sigmoid để cho giá trị trong (0, 1).")
    para(doc, "Định lý xấp xỉ vạn năng (Cybenko, 1989; Hornik, 1991) khẳng định MLP chỉ với **một tầng ẩn**, nếu đủ số "
              "nơ-ron, có thể xấp xỉ mọi hàm liên tục trên miền đóng và bị chặn với độ chính xác tùy ý. Thêm tầng ẩn giúp "
              "biểu diễn hiệu quả hơn với dữ liệu phức tạp nhưng không phải điều kiện bắt buộc; số tầng phù hợp được chọn "
              "bằng thực nghiệm trên tập validation (mục 3.4).")

    doc.add_heading("2.2.2 Huấn luyện mạng: hàm mất mát, lan truyền ngược và Adam", 3)
    para(doc, "Với bài toán phân loại nhị phân, hàm mất mát là binary cross-entropy (BCE) trên N mẫu:")
    equation(doc, "L = −(1/N) Σ [ y·log ŷ + (1 − y)·log(1 − ŷ) ]", "2.3")
    para(doc, "Hàm mất mát này phạt nặng các dự đoán sai với độ tin cậy cao và tương ứng với cực đại hóa likelihood của mô "
              "hình Bernoulli trên nhãn. Tham số được học bằng lan truyền ngược kết hợp gradient descent:")
    bullets(doc, [
        "Lan truyền thuận: tính đầu ra ŷ qua từng tầng.",
        "Tính hàm mất mát L trên một mini-batch.",
        "Lan truyền ngược: áp dụng quy tắc đạo hàm hàm hợp từ tầng cuối về tầng đầu để tính gradient ∂L/∂θ của mọi tham "
        "số. Với sigmoid kết hợp cross-entropy, gradient tại đầu ra có dạng ∂L/∂z = ŷ − y.",
        "Cập nhật tham số θ ← θ − η·∂L/∂θ với tốc độ học η.",
    ], style="List Number")
    para(doc, "Đề tài dùng thuật toán Adam (Kingma & Ba, 2015), một biến thể của gradient descent dùng trung bình động của "
              "gradient và bình phương gradient để có tốc độ học thích nghi theo từng tham số. Dữ liệu được chia thành các "
              "mini-batch; một lượt duyệt hết dữ liệu huấn luyện gọi là một epoch. Trọng số được khởi tạo theo phương pháp "
              "Xavier (Glorot & Bengio, 2010) để phương sai tín hiệu ổn định qua các tầng, độ lệch khởi tạo bằng 0.")

    doc.add_heading("2.2.3 Chống overfitting: điều chuẩn L2 và dừng sớm", 3)
    para(doc, "Mạng nơ-ron có nhiều tham số nên dễ ghi nhớ dữ liệu huấn luyện. Dấu hiệu nhận biết là loss trên tập train "
              "tiếp tục giảm trong khi loss trên tập validation ngừng giảm rồi tăng lại. Đề tài dùng hai kỹ thuật:")
    bullets(doc, [
        "**Điều chuẩn L2 (weight decay)**: cộng thêm λ‖θ‖² vào hàm mất mát, khiến trọng số không quá lớn và mô hình trơn hơn.",
        "**Dừng sớm (early stopping)**: sau mỗi epoch tính loss trên tập validation, giữ lại trọng số có validation loss "
        "nhỏ nhất và dừng khi validation loss không giảm thêm trong một số epoch liên tiếp (patience).",
    ])

    doc.add_heading("2.2.4 Lấy mẫu âm và độ đo đánh giá", 3)
    para(doc, "Dữ liệu lượt thuê là phản hồi ngầm (implicit feedback): chỉ biết khách đã thuê trang phục nào (nhãn 1); "
              "trang phục chưa thuê không đồng nghĩa với không thích. Đề tài dùng kỹ thuật lấy mẫu âm (negative sampling): "
              "với mỗi lượt thuê, chọn ngẫu nhiên 4 trang phục khách chưa thuê làm mẫu nhãn 0, lấy lại ở mỗi epoch. Vì tỉ lệ "
              "mẫu dương và mẫu âm do người huấn luyện đặt, đầu ra sigmoid được dùng như **điểm phù hợp để xếp hạng**, "
              "không phải xác suất thuê thực tế.")
    para(doc, "Để đánh giá, với mỗi khách trong tập test, mô hình chấm điểm mọi trang phục và lấy K = 10 mẫu có điểm cao "
              "nhất. Gọi T_u là tập trang phục khách u đã thuê, hits_u là số mẫu thuộc T_u nằm trong 10 gợi ý đầu, và r là "
              "vị trí (bắt đầu từ 1) trong danh sách gợi ý:")
    equation(doc, "Recall@10 = hits_u / min(10, |T_u|)", "2.4")
    equation(doc, "NDCG@10 = DCG / IDCG,    DCG = Σ_{r=1..10} 𝟙[mẫu ở vị trí r ∈ T_u] / log₂(r + 1)", "2.5")
    para(doc, "Recall@10 đo tỉ lệ mẫu khách thật sự thuê được đưa vào 10 gợi ý đầu. NDCG@10 (Järvelin & Kekäläinen, 2002) "
              "xét thêm vị trí: mẫu đúng đứng càng cao càng được nhiều điểm; IDCG là DCG của danh sách lý tưởng nên NDCG "
              "nằm trong khoảng [0, 1]. Kết quả được lấy trung bình trên mọi khách test.")

    doc.add_heading("2.3 Các thư viện đã sử dụng", 2)
    para(doc, "Hệ thống được viết bằng ngôn ngữ Python 3 với các thư viện trong Bảng 2.3.")
    table(doc, ["Thư viện", "Phiên bản", "Công dụng trong đề tài"], [
        ["PyTorch", "2.x (bản CPU)", "Xây dựng mạng MLP, tính gradient tự động (lan truyền ngược), tối ưu bằng Adam"],
        ["NumPy", "2.x", "Tính toán ma trận, chuẩn hóa z-score, xếp hạng trang phục, tính Recall@10, NDCG@10"],
        ["pandas", "3.x", "Đọc và xử lý dữ liệu trang phục, khách hàng, lượt thuê từ file CSV"],
        ["Flask", "3.x", "Xây dựng web demo: nhận số đo, gọi mô hình, trả kết quả gợi ý"],
        ["Matplotlib", "3.x", "Vẽ đường loss và biểu đồ so sánh kết quả thực nghiệm"],
    ], widths=[3, 3, 10], caption="Bảng 2.3: Các thư viện đã sử dụng")

    doc.add_heading("2.4 Quy trình của bài toán", 2)
    para(doc, "Quy trình của hệ thống gồm hai giai đoạn: huấn luyện (thực hiện một lần) và gợi ý (thực hiện mỗi khi khách "
              "nhập số đo). Hình 2.1 minh họa giai đoạn gợi ý.")
    figure(doc, figs["flow"], "Hình 2.1: Quy trình gợi ý trang phục cho một khách hàng", 16)
    para(doc, "**Giai đoạn huấn luyện:**", indent=False)
    bullets(doc, [
        "Chuẩn bị dữ liệu: danh mục trang phục có gán thuộc tính kiểu dáng; khách hàng có số đo và lịch sử thuê.",
        "Suy ra dáng người của mỗi khách từ số đo; mã hóa khách thành vector 17 số và trang phục thành vector 10 số.",
        "Chia khách thành ba tập train, validation, test; tạo mẫu nhãn 1 từ lượt thuê và mẫu nhãn 0 bằng lấy mẫu âm.",
        "Huấn luyện mạng MLP bằng lan truyền ngược và Adam, dừng sớm theo validation loss.",
        "Chọn số tầng ẩn theo validation loss; đánh giá mô hình cuối trên tập test bằng Recall@10, NDCG@10.",
        "Lưu trọng số mạng và thông số chuẩn hóa để web sử dụng.",
    ], style="List Number")
    para(doc, "**Giai đoạn gợi ý:**", indent=False)
    bullets(doc, [
        "Khách nhập chiều cao, cân nặng (bắt buộc), ba vòng (không bắt buộc); chọn dịp mặc, loại trang phục nếu muốn.",
        "Hệ thống suy ra dáng người và mã hóa thành vector 17 số.",
        "Ghép vector của khách với vector kiểu dáng của từng trang phục, đưa qua mạng MLP để được điểm phù hợp.",
        "Lọc theo dịp mặc và loại khách chọn, sắp xếp theo điểm giảm dần, lấy 9 mẫu đầu.",
        "Với mỗi mẫu, chọn size gợi ý bằng cách so sánh số đo của khách với bảng size.",
    ], style="List Number")
    page_break(doc)


def chapter3(doc, N, figs):
    D, S, items, users, rents, ck, summ = N["D"], N["S"], N["items"], N["users"], N["rents"], N["ck"], N["summ"]
    cfg = ck["config"]
    sizes = [ck["n_in"], *ck["hidden"], 1]
    doc.add_heading("CHƯƠNG 3: XÂY DỰNG VÀ ĐÁNH GIÁ HỆ THỐNG", 1)

    doc.add_heading("3.1 Dữ liệu", 2)
    doc.add_heading("3.1.1 Dữ liệu trang phục", 3)
    n_ad, n_v = (items["type"] == "Áo dài").sum(), (items["type"] == "Váy tiệc").sum()
    para(doc, f"Danh mục gồm {len(items)} trang phục thật của website CostumeHub ({n_ad} áo dài, {n_v} váy tiệc), mỗi mẫu có "
              "tên, loại, dịp mặc, ảnh và bảng size. Nhóm bổ sung bốn thuộc tính kiểu dáng cho từng mẫu dựa trên mô tả "
              "sản phẩm (Bảng 3.1).")
    rows = []
    for col, name, values in D.ITEM_ATTRS:
        cnt = items[col].value_counts()
        rows.append([name, ", ".join(f"{v} ({cnt.get(v, 0)})" for v in values)])
    table(doc, ["Thuộc tính", "Giá trị (số mẫu)"], rows, widths=[3.5, 12.5],
          caption="Bảng 3.1: Thuộc tính kiểu dáng của trang phục")

    doc.add_heading("3.1.2 Dữ liệu khách hàng và lượt thuê (mô phỏng)", 3)
    para(doc, f"Do website chưa có đủ lịch sử thuê kèm số đo, nhóm tạo dữ liệu mô phỏng gồm {len(users)} khách và "
              f"{th(len(rents))} lượt thuê. Cách tạo như sau:")
    bullets(doc, [
        "Chiều cao lấy theo phân phối chuẩn N(158; 6,5) cm, chỉ số BMI theo N(20,5; 2,6); cân nặng tính từ chiều cao và BMI.",
        "Năm dáng ba vòng được chia đều cho các khách; số đo ba vòng được sinh khớp với dáng tương ứng. 15% khách không "
        "nhập ba vòng, giống khách thật thường bỏ trống.",
        "Mỗi khách thuê từ 6 đến 14 lần. Mỗi lần, dịp mặc được chọn ngẫu nhiên, độc lập với dáng người. Trong các mẫu hợp "
        "dịp đó, mỗi mẫu có điểm bằng 1,5 × độ hợp kiểu dáng (theo Bảng 3.2) cộng độ hấp dẫn riêng của mẫu; khách chọn mẫu "
        "với xác suất tỉ lệ với e^điểm (hàm softmax).",
    ])
    rule_rows = []
    for k, v in S.RULES.items():
        plus = ", ".join(a for a, s in v.items() if s > 0)
        minus = ", ".join(a for a, s in v.items() if s < 0)
        rule_rows.append([k[0].upper() + k[1:], plus or "–", minus or "–"])
    table(doc, ["Dáng người", "Hợp (+1)", "Không hợp (−1)"], rule_rows, widths=[4, 6, 6],
          caption="Bảng 3.2: Quy tắc dáng người – kiểu dáng dùng để mô phỏng lựa chọn của khách")
    para(doc, "Vì lựa chọn được lấy ngẫu nhiên theo xác suất, khách không phải lúc nào cũng chọn mẫu hợp nhất, nên dữ liệu "
              "có nhiễu như dữ liệu thật. Mạng MLP không được biết Bảng 3.2; nó phải tự học quan hệ giữa số đo và kiểu "
              "dáng từ các lượt thuê. Đây là giới hạn của đề tài: kết quả chứng minh mạng học được quy luật có trong dữ liệu, "
              "chưa phải kết quả trên khách hàng thật.")

    doc.add_heading("3.2 Biểu diễn đặc trưng", 2)
    para(doc, f"Mạng MLP chỉ nhận số, nên mỗi cặp (khách, trang phục) được mã hóa thành vector {ck['n_in']} số (Bảng 3.3).")
    table(doc, ["Phía", "Đặc trưng", "Mã hóa", "Số chiều"], [
        ["Khách", "Chiều cao, cân nặng, vòng 1, vòng 2, vòng 3, BMI", "z-score theo khách train; thiếu → 0", "6"],
        ["Khách", "Vóc dáng: nhỏ nhắn / trung bình / cao", "one-hot", "3"],
        ["Khách", "Thể trạng theo BMI: mảnh mai / cân đối / đầy đặn", "one-hot", "3"],
        ["Khách", "Dáng 3 vòng: quả lê, tam giác ngược, đồng hồ cát, quả táo, chữ nhật", "one-hot (thiếu → toàn 0)", "5"],
        ["Trang phục", "Phom: ôm / xòe chữ A / suông / đuôi cá", "one-hot", "4"],
        ["Trang phục", "Độ dài: ngắn/midi / dài", "one-hot", "2"],
        ["Trang phục", "Vai: hở vai / có tay", "one-hot", "2"],
        ["Trang phục", "Chất liệu: dày/cứng / mềm/rủ", "one-hot", "2"],
        ["", "**Tổng**", "", f"**{ck['n_in']}**"],
    ], widths=[2.4, 7.2, 4.6, 1.8], caption="Bảng 3.3: Các đặc trưng đầu vào của mạng MLP")
    para(doc, "Chuẩn hóa z-score z = (x − μ) / σ đưa các số đo về cùng thang, với μ, σ tính chỉ trên khách thuộc tập train "
              "để tránh rò rỉ thông tin. Giá trị thiếu được thay bằng 0, tức bằng trung bình. Các nhãn dáng người được suy "
              "ra từ số đo theo Bảng 3.4. Về lý thuyết MLP có thể tự học các ngưỡng này, nhưng với dữ liệu nhỏ, đưa sẵn tri "
              "thức chuyên môn (trích chọn đặc trưng) giúp mô hình học dễ hơn.")
    table(doc, ["Nhãn", "Cách tính", "Các mức"], [
        ["Vóc dáng", "Chiều cao", "Nhỏ nhắn (< 155 cm), trung bình (155–165 cm), cao (≥ 165 cm)"],
        ["Thể trạng", "BMI = cân nặng / chiều cao² (chuẩn châu Á)", "Mảnh mai (< 18,5), cân đối (18,5–23), đầy đặn (≥ 23)"],
        ["Dáng 3 vòng", "Tỉ lệ vòng ngực, eo, hông",
         "Quả lê (hông − ngực > 5 cm), tam giác ngược (ngực − hông > 5 cm), đồng hồ cát (eo / trung bình ngực, hông ≤ "
         "0,75), quả táo (≥ 0,85), chữ nhật (còn lại)"],
    ], widths=[3, 5, 8], caption="Bảng 3.4: Quy tắc suy ra dáng người từ số đo")
    para(doc, "Dịp mặc và loại trang phục **không** được đưa vào mạng, vì chúng phản ánh nhu cầu của khách, không liên quan "
              "tới dáng người; hai thông tin này chỉ dùng để lọc.")

    doc.add_heading("3.3 Kiến trúc mạng và huấn luyện", 2)
    doc.add_heading("3.3.1 Kiến trúc mạng", 3)
    para(doc, f"Mạng MLP gồm một tầng ẩn {ck['hidden'][0]} nơ-ron dùng ReLU và một nơ-ron đầu ra dùng sigmoid (Hình 3.1):")
    equation(doc, "h = ReLU(W₁x + b₁),        ŷ = σ(w₂ᵀh + b₂)", "3.1")
    para(doc, f"trong đó x là vector {ck['n_in']} số, W₁ có kích thước {ck['hidden'][0]} × {ck['n_in']}. Theo định lý xấp xỉ "
              "vạn năng, một tầng ẩn đủ để mạng biểu diễn tương tác phi tuyến giữa dáng người và kiểu dáng. Số tầng ẩn được "
              "chọn bằng thực nghiệm ở mục 3.4.", indent=False)
    figure(doc, figs["arch"], "Hình 3.1: Kiến trúc mạng MLP của đề tài", 14)
    layer_rows = [[("Tầng ẩn" if len(sizes) == 3 else f"Tầng ẩn {k + 1}") if k < len(sizes) - 2 else "Đầu ra",
                   f"{a} → {b}", "ReLU" if k < len(sizes) - 2 else "sigmoid", f"{a} × {b} + {b} = {a * b + b}"]
                  for k, (a, b) in enumerate(zip(sizes, sizes[1:]))]
    layer_rows.append(["**Tổng**", "", "", f"**{th(ck['n_params'])}**"])
    table(doc, ["Tầng", "Kích thước", "Kích hoạt", "Số tham số"], layer_rows, widths=[3, 3.5, 3, 6.5],
          caption="Bảng 3.5: Số tham số của từng tầng")

    doc.add_heading("3.3.2 Huấn luyện", 3)
    para(doc, f"Khách được chia ngẫu nhiên thành ba tập rời nhau: {cfg['n_train']} khách train (70%), {cfg['n_val']} khách "
              f"validation (10%) và {cfg['n_test']} khách test (20%). Chia theo khách nghĩa là khách test không xuất hiện "
              "khi huấn luyện và khi chọn mô hình, giống khách mới vào website. Các siêu tham số ở Bảng 3.6.")
    table(doc, ["Thành phần", "Giá trị"], [
        ["Hàm mất mát", "Binary cross-entropy"],
        ["Thuật toán tối ưu", f"Adam, tốc độ học {vn(cfg['lr'], 3)}"],
        ["Kích thước mini-batch", str(cfg["batch_size"])],
        ["Mẫu âm", f"{cfg['num_neg']} mẫu nhãn 0 cho mỗi mẫu nhãn 1, lấy lại mỗi epoch"],
        ["Điều chuẩn L2 (weight decay)", "0,00001"],
        ["Số epoch", f"tối đa {cfg['max_epochs']}, dừng sớm khi validation loss không giảm trong {cfg['patience']} epoch"],
        ["Khởi tạo trọng số", "Xavier, độ lệch bằng 0"],
    ], widths=[5, 11], caption="Bảng 3.6: Siêu tham số huấn luyện")
    h = np.array(ck["history"])
    para(doc, f"Hình 3.2 là đường loss của mô hình dùng cho web. Train loss giảm đều từ {vn(h[0, 1])} xuống {vn(h[-1, 1])}, "
              f"còn validation loss đạt nhỏ nhất ({vn(cfg['best_val_loss'], 4)}) ở epoch {cfg['best_epoch']} rồi không giảm "
              f"thêm. Quá trình dừng ở epoch {cfg['epochs_run']} và giữ trọng số của epoch {cfg['best_epoch']}.")
    figure(doc, figs["loss"], "Hình 3.2: Train loss và validation loss qua các epoch", 15)

    doc.add_heading("3.4 Kết quả thực nghiệm", 2)
    doc.add_heading("3.4.1 Thiết kế thực nghiệm", 3)
    para(doc, "Mỗi mô hình được chạy 5 lần với 5 cách chia khách khác nhau (seed 0–4), báo cáo trung bình ± độ lệch chuẩn. "
              "Thực nghiệm trả lời hai câu hỏi gắn với tên đề tài:")
    bullets(doc, [
        "**Có cần mạng MLP không?** So sánh MLP với mô hình không có tầng ẩn (hồi quy logistic, tức perceptron một lớp), "
        "đồng thời chọn số tầng ẩn (1 hoặc 3).",
        "**Có cần số đo cơ thể không?** So sánh MLP với chính nó khi bỏ số đo (vector khách toàn 0).",
    ])
    para(doc, "Mốc so sánh chung là **gợi ý phổ biến**: mọi khách nhận cùng một danh sách gồm các mẫu được thuê nhiều nhất "
              "trong tập train. Kiến trúc được chọn chỉ dựa trên validation loss theo quy tắc một độ lệch chuẩn: chọn mạng "
              "đơn giản nhất có validation loss không kém quá một độ lệch chuẩn so với mạng tốt nhất. Tập test chỉ dùng để "
              "báo cáo.")

    doc.add_heading("3.4.2 Kết quả", 3)
    rows, bold = [], []
    for k, r in summ.iterrows():
        name = r["model"] + (" (chọn)" if r["chosen"] else "")
        rows.append([name, vn(r["val_loss"], 4) if not pd.isna(r["val_loss"]) else "–",
                     pmv(r["recall"], r["recall_std"]), pmv(r["ndcg"], r["ndcg_std"])])
        if r["chosen"]:
            bold.append(k)
    table(doc, ["Mô hình", "Validation loss", "Recall@10 (test)", "NDCG@10 (test)"], rows, widths=[6.4, 2.8, 3.4, 3.4],
          caption=f"Bảng 3.7: Kết quả trên {cfg['n_test']} khách test (trung bình ± độ lệch chuẩn qua 5 lần chạy)",
          bold_rows=bold)
    figure(doc, figs["cmp"], "Hình 3.3: So sánh Recall@10 và NDCG@10 trên tập test", 15.5)
    g = {r["model"]: r for _, r in summ.iterrows()}
    pop, lin = g["Gợi ý phổ biến"], g["Không tầng ẩn (hồi quy logistic)"]
    one, three = g["MLP 1 tầng ẩn (16)"], g["MLP 3 tầng ẩn (32-16-8)"]
    ch = summ[summ["chosen"]].iloc[0]
    nb = summ[summ["model"].str.endswith("bỏ số đo")].iloc[0]
    up = (ch["recall"] / pop["recall"] - 1) * 100
    para(doc, "**Nhận xét**", indent=False)
    bullets(doc, [
        f"**Cần tầng ẩn.** Mô hình không tầng ẩn chỉ đạt Recall@10 = {vn(lin['recall'])}, còn thấp hơn gợi ý phổ biến "
        f"({vn(pop['recall'])}). Điểm của mô hình tuyến tính là tổng “phần khách” và “phần trang phục”; phần khách giống "
        "nhau với mọi mẫu nên mọi khách nhận cùng một thứ tự, số đo không làm thay đổi danh sách. Khi có tầng ẩn, mạng học "
        f"được tương tác giữa dáng người và kiểu dáng, Recall@10 tăng lên {vn(one['recall'])} (1 tầng) và "
        f"{vn(three['recall'])} (3 tầng). Kết quả khớp với phân tích bài toán XOR ở mục 2.2.1.",
        f"**Chọn 1 tầng ẩn.** Validation loss của MLP 1 tầng và 3 tầng ẩn lần lượt là {vn(one['val_loss'], 4)} và "
        f"{vn(three['val_loss'], 4)}, chênh nhau nhỏ hơn độ lệch chuẩn giữa các lần chạy "
        f"(± {vn(three['val_loss_std'], 4)}). Theo quy tắc một độ lệch chuẩn, nhóm chọn {ch['model']}, với "
        f"{int(one['params'])} tham số so với {th(three['params'])} tham số của mạng 3 tầng. Kết quả "
        "phù hợp với định lý xấp xỉ vạn năng: với dữ liệu nhỏ, một tầng ẩn đã đủ khả năng biểu diễn, thêm tầng không cải "
        "thiện rõ mà làm mô hình phức tạp hơn.",
        f"**Cần số đo cơ thể.** Khi bỏ số đo, Recall@10 giảm từ {vn(ch['recall'])} xuống {vn(nb['recall'])}. Gợi ý của "
        "hệ thống dựa vào dáng người chứ không chỉ dựa vào độ phổ biến của kiểu dáng.",
        f"**So với gợi ý phổ biến**, MLP được chọn cao hơn khoảng {up:.0f}% về Recall@10. Mức chênh không lớn vì mô hình "
        "chỉ nhìn kiểu dáng, không phân biệt được từng mẫu cụ thể: các mẫu cùng kiểu dáng có cùng điểm (ví dụ nhiều áo dài "
        "truyền thống cùng phom ôm, dài, có tay, chất mềm), trong khi gợi ý phổ biến tận dụng được độ hấp dẫn riêng của "
        "từng mẫu.",
    ])

    doc.add_heading("3.4.3 Ví dụ gợi ý", 3)
    para(doc, "Bảng 3.8 là 5 gợi ý đầu của mô hình cho hai khách có dáng người khác nhau, không áp dụng bộ lọc dịp và loại.")
    for n, ((h_, w_, b_, wa_, hp_), (labels, rows)) in enumerate(N["examples"]):
        para(doc, f"**Khách {h_} cm, {w_} kg, ba vòng {b_}–{wa_}–{hp_} cm** (dáng người: {', '.join(labels)}):", indent=False)
        table(doc, ["Trang phục", "Kiểu dáng (phom, độ dài, vai, chất liệu)", "Điểm"], rows, widths=[6, 8, 2],
              caption="Bảng 3.8: Ví dụ 5 gợi ý đầu cho hai khách" if n == 1 else None)
    para(doc, "Khách nhỏ nhắn, dáng quả lê nhận chủ yếu váy xòe chữ A, độ dài ngắn/midi, đúng với lời khuyên phối đồ cho "
              "dáng người này. Khách cao nhận các mẫu dáng dài. Danh sách thay đổi theo số đo, tức gợi ý được cá nhân hóa.")

    doc.add_heading("3.5 Web demo", 2)
    para(doc, "Web demo được xây dựng bằng Flask trên sản phẩm thật của CostumeHub. Khách nhập chiều cao, cân nặng (bắt buộc) "
              "và ba vòng (không bắt buộc), chọn dịp mặc, loại trang phục; hệ thống suy ra dáng người, lọc theo lựa chọn rồi "
              "dùng mạng MLP xếp hạng các mẫu còn lại (Hình 3.4). Các mẫu bằng điểm được xếp tiếp theo độ phổ biến trong "
              "tập train.")
    figure(doc, figs["web1"], "Hình 3.4: Màn hình gợi ý: mẫu phù hợp nhất, điểm phù hợp và size gợi ý", 16)
    para(doc, "Phần so sánh đặt danh sách của MLP cạnh danh sách gợi ý phổ biến, tính trên toàn bộ trang phục (Hình 3.5). "
              "Mỗi mẫu có hộp thông tin chi tiết gồm kiểu dáng, bảng size và phần giải thích đầu vào của mạng MLP (Hình 3.6).")
    figure(doc, figs["web2"], "Hình 3.5: So sánh danh sách của MLP với gợi ý phổ biến", 15)
    figure(doc, figs["web3"], "Hình 3.6: Thông tin chi tiết một trang phục và đầu vào của mạng MLP", 13)
    para(doc, "Tab “Mô hình học máy” trình bày kiến trúc mạng, siêu tham số, đường loss và bảng kết quả thực nghiệm, đọc "
              "trực tiếp từ mô hình đã lưu (Hình 3.7).")
    figure(doc, figs["web4"], "Hình 3.7: Tab Mô hình học máy trên web demo", 13)
    para(doc, "**Size gợi ý** là quy tắc, không phải học máy: mỗi mẫu có bảng size (S, M, L) gồm khoảng chiều cao và ba vòng; "
              "với mỗi size, hệ thống cộng số cm mà số đo của khách nằm ngoài khoảng và chọn size lệch ít nhất. Nếu lệch "
              "quá 10 cm, web khuyên khách hỏi cửa hàng để chỉnh sửa hoặc may đo.")
    page_break(doc)


def conclusion(doc):
    doc.add_heading("KẾT LUẬN", 1)
    para(doc, "**Kết quả đạt được**", indent=False)
    bullets(doc, [
        "Trình bày cơ sở lý thuyết về perceptron, mạng nơ-ron nhiều lớp, lan truyền ngược, Adam và các kỹ thuật chống "
        "overfitting; cách đưa bài toán gợi ý về bài toán phân loại nhị phân.",
        "Đề xuất cách tiếp cận dáng người × kiểu dáng trang phục: số đo cơ thể và kiểu dáng là đầu vào của mạng MLP, còn "
        "dịp mặc và loại trang phục dùng để lọc theo nhu cầu.",
        "Cài đặt mạng MLP bằng PyTorch với quy trình đánh giá đúng phương pháp: chia theo khách, chọn epoch và kiến trúc "
        "bằng tập validation, tập test chỉ dùng một lần.",
        "Chứng minh bằng thực nghiệm rằng cần có tầng ẩn (mô hình tuyến tính không cá nhân hóa được) và cần số đo cơ thể "
        "(bỏ số đo thì kết quả giảm mạnh).",
        "Xây dựng web demo gợi ý trang phục kèm size trên sản phẩm thật của website CostumeHub.",
    ])
    para(doc, "**Hạn chế**", indent=False)
    bullets(doc, [
        "Dữ liệu khách hàng và lượt thuê là mô phỏng theo quy tắc phối đồ; hệ thống chưa được đánh giá trên khách thật.",
        "Thuộc tính kiểu dáng được gán từ mô tả sản phẩm nên còn thô; nhiều mẫu cùng kiểu dáng có cùng điểm.",
        "Mô hình chưa sử dụng hình ảnh trang phục; size gợi ý mới là quy tắc so sánh với bảng size.",
    ])
    para(doc, "**Hướng phát triển**", indent=False)
    bullets(doc, [
        "Thu thập lịch sử thuê kèm số đo của khách thật để huấn luyện và đánh giá lại.",
        "Trích đặc trưng kiểu dáng tự động từ ảnh sản phẩm bằng mạng nơ-ron tích chập (CNN).",
        "Học size phù hợp từ phản hồi vừa/chật/rộng của khách thay cho quy tắc.",
    ])
    page_break(doc)


def references(doc):
    doc.add_heading("TÀI LIỆU THAM KHẢO", 1)
    refs = [
        "Rosenblatt, F. (1958). The Perceptron: A Probabilistic Model for Information Storage and Organization in the "
        "Brain. Psychological Review, 65(6), 386–408.",
        "Rumelhart, D. E., Hinton, G. E., & Williams, R. J. (1986). Learning Representations by Back-propagating Errors. "
        "Nature, 323, 533–536.",
        "Cybenko, G. (1989). Approximation by Superpositions of a Sigmoidal Function. Mathematics of Control, Signals and "
        "Systems, 2(4), 303–314.",
        "Hornik, K. (1991). Approximation Capabilities of Multilayer Feedforward Networks. Neural Networks, 4(2), 251–257.",
        "Glorot, X., & Bengio, Y. (2010). Understanding the Difficulty of Training Deep Feedforward Neural Networks. "
        "AISTATS, 249–256.",
        "Kingma, D. P., & Ba, J. (2015). Adam: A Method for Stochastic Optimization. ICLR.",
        "Cheng, H.-T. và cộng sự (2016). Wide & Deep Learning for Recommender Systems. DLRS Workshop, 7–10.",
        "He, X., Liao, L., Zhang, H., Nie, L., Hu, X., & Chua, T.-S. (2017). Neural Collaborative Filtering. WWW, 173–182.",
        "Järvelin, K., & Kekäläinen, J. (2002). Cumulated Gain-based Evaluation of IR Techniques. ACM TOIS, 20(4), 422–446.",
        "Tài liệu môn Học máy nâng cao.",
    ]
    for i, r in enumerate(refs, 1):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.left_indent = Cm(0.8)
        p.paragraph_format.first_line_indent = Cm(-0.8)
        add_rich(p, f"[{i}]  {r}")


def footer_page_numbers(doc):
    for s in doc.sections:
        p = s.footer.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        field(p, "PAGE", "1")


# ====================================================================== main

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default=os.path.join(ROOT, "report", "BaoCao_HocMayNangCao_MLP.docx"))
    a = p.parse_args()
    N = load_numbers()
    fig_dir = os.path.join(ROOT, "report", "figures")
    os.makedirs(fig_dir, exist_ok=True)
    figs = {"arch": os.path.join(fig_dir, "kien_truc_mlp.png"),
            "loss": os.path.join(ROOT, "runs", "figures", "loss.png"),
            "cmp": os.path.join(ROOT, "runs", "figures", "so_sanh.png"),
            "web1": os.path.join(fig_dir, "web_goi_y.png"), "web2": os.path.join(fig_dir, "web_so_sanh.png"),
            "web3": os.path.join(fig_dir, "web_chi_tiet.png"), "web4": os.path.join(fig_dir, "web_mo_hinh.png")}
    figs["flow"] = os.path.join(fig_dir, "quy_trinh.png")
    draw_architecture(figs["arch"], [N["ck"]["n_in"], *N["ck"]["hidden"], 1])
    draw_flow(figs["flow"])

    doc = Document()
    setup(doc)
    cover(doc)
    grading_sheet(doc)
    toc(doc)
    thanks(doc)
    preface(doc)
    chapter1(doc)
    chapter2(doc, N, figs)
    chapter3(doc, N, figs)
    conclusion(doc)
    references(doc)
    fix_page_breaks(doc)
    footer_page_numbers(doc)
    doc.save(a.out)
    print("Đã ghi", a.out)


if __name__ == "__main__":
    main()
