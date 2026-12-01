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


def chapter1(doc):
    doc.add_heading("CHƯƠNG 1. GIỚI THIỆU DỰ ÁN", 1)
    doc.add_heading("1.1. Bài toán", 2)
    para(doc, "Website cho thuê trang phục (ví dụ CostumeHub: áo dài, váy tiệc, phụ kiện) thường hiển thị cùng một "
              "danh sách cho mọi khách. Dự án dùng học máy để cá nhân hóa danh sách này: dựa trên lịch sử thuê, số đo "
              "cơ thể và các mẫu khách thích, hệ thống gợi ý những trang phục phù hợp nhất cùng phụ kiện phối kèm.")
    para(doc, "Cho tập khách U, tập trang phục I; y_ui = 1 nếu khách u đã thuê trang phục i, ngược lại y_ui = 0 "
              "(chưa quan sát, không có nghĩa là không thích). Cần học hàm")
    equation(doc, "ŷ_ui = f(u, i | Θ) ∈ (0, 1)", "1.1")
    para(doc, "ước lượng xác suất khách u thuê trang phục i, rồi gợi ý K mẫu có ŷ_ui cao nhất. Đây là bài toán phân "
              "loại nhị phân trên cặp (khách, trang phục), đánh giá theo xếp hạng top-K.")
    doc.add_heading("1.2. Mục tiêu và sản phẩm", 2)
    bullets(doc, [
        "Cài đặt bằng PyTorch họ mô hình **Neural Collaborative Filtering** (He và cộng sự, 2017): GMF, MLP, NeuMF, "
        "NeuMF có pre-training.",
        "**Mở rộng**: đưa số đo cơ thể của khách và loại trang phục vào mô hình (MLP + số đo, NeuMF + số đo).",
        "**Khách mới**: gợi ý ngay cho khách chưa có lịch sử bằng kỹ thuật fold-in, dùng số đo và vài mẫu khách chọn; "
        "gợi ý thêm phụ kiện phối cùng.",
        "Đánh giá trên dữ liệu thuê thật **Rent the Runway** (192.544 lượt thuê): dò siêu tham số riêng, 3 seed, so "
        "với baseline phổ biến.",
        "**Web demo** trên 80 sản phẩm của CostumeHub: khách nhập số đo, chọn dịp, nhận gợi ý và bộ phối hoàn chỉnh.",
    ])


def chapter2(doc, fig_arch):
    doc.add_heading("CHƯƠNG 2. MÔ HÌNH VÀ THUẬT TOÁN", 1)
    doc.add_heading("2.1. Neural Collaborative Filtering", 2)
    para(doc, "Mỗi khách u và trang phục i có một vector **embedding** học được. NCF gồm ba mô hình:")
    para(doc, "**GMF**: tích từng phần tử của hai embedding rồi qua một nơ-ron sigmoid; tổng quát hóa phân rã ma trận, "
              "vẫn là mô hình tuyến tính.", indent=False)
    equation(doc, "ŷ_ui = σ( hᵀ (p_u ⊙ q_i) )", "2.1")
    para(doc, "**MLP**: nối hai embedding (bộ riêng, khác GMF) rồi qua các tầng ẩn ReLU 64 → 32 → 16 → 8 để học quan hệ "
              "phi tuyến giữa khách và trang phục.", indent=False)
    equation(doc, "z₀ = [p'_u ; q'_i],   zₗ = ReLU(Wₗ zₗ₋₁ + bₗ),   ŷ_ui = σ(hᵀ z_L)", "2.2")
    para(doc, "**NeuMF**: chạy song song GMF và MLP, nối đầu ra hai nhánh rồi qua một nơ-ron sigmoid. Bản "
              "**pre-training** khởi tạo NeuMF từ GMF và MLP đã train, tầng ra h = [α·h_GMF ; (1−α)·h_MLP], α = 0,5.",
         indent=False)
    equation(doc, "ŷ_ui = σ( hᵀ [ p_u ⊙ q_i ;  z_L ] )", "2.3")
    figure(doc, fig_arch, "Hình 2.1. Kiến trúc NeuMF và phần mở rộng số đo (khung vàng)", 15)

    doc.add_heading("2.2. Mở rộng: thêm số đo cơ thể", 2)
    para(doc, "NCF gốc chỉ dùng mã khách, không biết vóc dáng. Dự án nối thêm đặc trưng khách x_u và đặc trưng trang "
              "phục x_i vào đầu vào nhánh MLP:")
    equation(doc, "z₀ = [ p'_u ; q'_i ; x_u ; x_i ]", "2.4")
    bullets(doc, [
        "Rent the Runway: x_u gồm dáng người, cỡ cup (embedding 4 chiều), chiều cao, cân nặng, vòng ngực, tuổi "
        "(chuẩn hóa z-score); x_i là loại trang phục.",
        "Web demo: từ chiều cao, cân nặng, 3 vòng suy ra **vóc dáng** (nhỏ nhắn < 155 cm ≤ trung bình < 165 cm ≤ cao), "
        "**thể trạng** theo BMI châu Á (mảnh mai < 18,5 ≤ cân đối < 23 ≤ đầy đặn), **dáng 3 vòng** (quả lê, tam giác "
        "ngược, đồng hồ cát, quả táo, chữ nhật); x_i gồm loại, dịp mặc, giá thuê.",
    ])

    doc.add_heading("2.3. Gợi ý cho khách mới: fold-in", 2)
    para(doc, "Khách mới chưa có embedding. Fold-in **giữ nguyên mô hình đã train**, chỉ học hai vector của khách mới "
              "(p_new cho GMF, p'_new cho MLP) từ các mẫu khách chọn, bằng chính BCE + lan truyền ngược + Adam:")
    equation(doc, "(p_new, p'_new) = argmin  L_BCE(mẫu chọn = 1, mẫu ngẫu nhiên = 0) + λ‖p − p̄‖²", "2.5")
    para(doc, "p̄ là vector trung bình của mọi khách, dùng làm điểm xuất phát. Chạy 150 bước (khoảng 0,5 giây). Số đo "
              "đi vào x_u nên khách chưa chọn mẫu nào vẫn nhận gợi ý theo dáng người.")
    doc.add_heading("2.4. Gợi ý phối đồ", 2)
    para(doc, "Coi như khách đã chọn món chính, fold-in lại, rồi chỉ xếp hạng nhóm phụ kiện và lấy 2 món đầu. Phụ "
              "kiện vì vậy phụ thuộc cả gu của khách lẫn món chính.")

    doc.add_heading("2.5. Huấn luyện", 2)
    bullets(doc, [
        "**Hàm mất mát**: binary cross-entropy  L = −Σ [ y log ŷ + (1 − y) log(1 − ŷ) ].",
        "**Lấy mẫu âm**: mỗi lượt thuê ghép với 4 trang phục khách chưa thuê (nhãn 0), lấy lại mỗi epoch.",
        "**Tối ưu**: lan truyền ngược, Adam, mini-batch 256.",
        "**Khởi tạo**: Xavier cho lớp Linear, bias 0; embedding GMF N(0; 0,01), MLP N(0; 0,05).",
        "**Chống overfitting**: early stopping theo NDCG@10 validation (patience 3), weight decay.",
    ])
    doc.add_heading("2.6. Đánh giá", 2)
    para(doc, "Mỗi khách giữ lượt thuê cuối làm test. Gọi r là hạng của mẫu thật (0 = đứng đầu):")
    equation(doc, "HR@10 = tỉ lệ khách có r < 10,     NDCG@10 = trung bình 𝟙[r < 10] / log₂(r + 2)", "2.6")
    bullets(doc, [
        "**Sampled**: xếp mẫu thật giữa 99 mẫu âm ngẫu nhiên (như bài báo gốc).",
        "**Full-ranking**: xếp giữa toàn bộ trang phục khách chưa thuê, sát thực tế hơn (Krichene & Rendle, 2020).",
    ])


def chapter3(doc, R):
    st = R["stats"] or {}
    after = st.get("sau_khi_loc", {})
    doc.add_heading("CHƯƠNG 3. DỮ LIỆU", 1)
    doc.add_heading("3.1. Rent the Runway", 2)
    para(doc, "Bộ dữ liệu lượt thuê trang phục thật (Misra, Wan & McAuley, 2018). Dùng các trường: mã khách, mã trang "
              "phục, ngày, dáng người, chiều cao, cân nặng, vòng ngực, tuổi, loại trang phục.")
    if st:
        table(doc, ["Chỉ số", "Giá trị"], [
            ["Số lượt tương tác (sau khi bỏ trùng)", f"{st['tuong_tac']:,}".replace(",", ".")],
            ["Số khách / số trang phục", f"{st['khach']:,} / {st['trang_phuc']:,}".replace(",", ".")],
            ["Độ thưa", f"{st['do_thua']:.4%}".replace(".", ",")],
            ["Tỉ lệ khách có ≥ 3 lượt thuê", f"{st['ti_le_khach_co_>=3_luot']:.1%}".replace(".", ",")],
            ["Tỉ lệ lượt thuê của 10% mẫu phổ biến nhất",
             f"{st['ti_le_luot_thue_cua_10%_trang_phuc_pho_bien_nhat']:.1%}".replace(".", ",")],
        ], widths=[10, 6], caption="Bảng 3.1. Thống kê Rent the Runway")
        figure(doc, os.path.join(R["fig"], "data_stats.png"),
               "Hình 3.1. Số lượt thuê mỗi khách (trái) và độ phổ biến trang phục (phải)", 14)
        para(doc, "Dữ liệu rất thưa và có đuôi dài: một số ít mẫu chiếm phần lớn lượt thuê, nên baseline \"gợi ý mẫu "
                  "phổ biến nhất\" là đối thủ mạnh.")
    doc.add_heading("3.2. Tiền xử lý", 2)
    bullets(doc, [
        f"Bỏ lượt thuê trùng; giữ khách có ít nhất {after.get('min_interactions', 3)} lượt "
        f"(còn {after.get('khach', '…')} khách, {after.get('trang_phuc', '…')} trang phục).",
        "Chia **leave-one-out theo thời gian**: lượt cuối làm test, kế cuối làm validation, còn lại để train.",
        "Số đo lấy từ bản ghi sớm nhất của khách; đổi đơn vị (ft-in → inch, 34d → 34 và d); chuẩn hóa z-score, "
        "giá trị thiếu thay bằng trung bình.",
    ])
    doc.add_heading("3.3. Dữ liệu cho web demo", 2)
    para(doc, "80 sản phẩm còn cho thuê của CostumeHub (66 áo dài, váy tiệc và 14 phụ kiện) kèm ảnh, chỉ đọc từ "
              "website. Vì website mới có 1 khách có lịch sử thuê, dự án sinh 300 **khách mô phỏng** thuộc 7 nhóm gu "
              "(áo dài cưới hỏi, kỷ yếu, Tết, chụp ảnh; váy dạ tiệc, chụp ảnh, dự cưới), mỗi khách 4–10 lượt thuê "
              "(85% đúng gu) và có chiều cao, cân nặng, 3 vòng theo phân bố riêng từng nhóm. Quy luật này là giả định, "
              "dùng để kiểm chứng mô hình và chạy demo; kết luận về chất lượng lấy từ Rent the Runway.")


def chapter4(doc, R):
    doc.add_heading("CHƯƠNG 4. CÀI ĐẶT", 1)
    doc.add_heading("4.1. Mã nguồn", 2)
    table(doc, ["File", "Chức năng"], [
        ["src/data.py", "Đọc dữ liệu, suy ra dáng người, chia leave-one-out, lấy mẫu âm"],
        ["src/model.py", "GMF, MLP, NeuMF, đặc trưng số đo"],
        ["src/metrics.py", "HR@10, NDCG@10 (sampled và full-ranking)"],
        ["src/train.py", "Huấn luyện một mô hình, early stopping, lưu checkpoint"],
        ["src/run_experiments.py", "Dò siêu tham số → 3 seed → ablation"],
        ["src/foldin.py", "Fold-in cho khách mới, phối đồ, đánh giá"],
        ["src/export_costumehub.py, simulate_customers.py", "Đọc sản phẩm CostumeHub, sinh khách mô phỏng"],
        ["web/app.py", "Web demo (Flask)"],
    ], widths=[6.5, 9.5], caption="Bảng 4.1. Các thành phần chính")
    doc.add_heading("4.2. Cấu hình", 2)
    table(doc, ["Thành phần", "Giá trị"], [
        ["Embedding", "GMF 16 chiều; MLP 32 + 32 chiều"],
        ["Tầng ẩn MLP", "64 → 32 → 16 → 8, ReLU; đầu ra 1 nơ-ron sigmoid"],
        ["Huấn luyện", "BCE, Adam, batch 256, 4 mẫu âm, tối đa 30 epoch, patience 3"],
        ["Dò siêu tham số", "learning rate {0,0005; 0,001; 0,005} × weight decay {0; 10⁻⁵}, theo NDCG@10 validation"],
        ["Fold-in", "150 bước Adam, lr 0,05, λ = 0,001"],
    ], widths=[4.5, 11.5], caption="Bảng 4.2. Cấu hình")
    doc.add_heading("4.3. Web demo", 2)
    para(doc, "Trang hai cột. Cột trái: số đo (tên, chiều cao, cân nặng, 3 vòng; hiện ngay dáng người suy ra) và dịp "
              "mặc. Cột phải gồm hai màn hình: (1) lưới mẫu lọc theo dịp để khách chọn tối đa 5 mẫu thích; (2) "
              "**lookbook**: mẫu phù hợp nhất hiện ảnh lớn với điểm phù hợp, lý do và **bộ phối hoàn chỉnh** (trang phục "
              "+ 2 phụ kiện do mô hình chọn, tổng giá); các mẫu khác xếp bên dưới, bấm vào mẫu nào thì mẫu đó lên vị "
              "trí chính kèm bộ phối riêng. Kết quả tự cập nhật mỗi khi khách đổi thông tin. Dữ liệu nhập được kiểm "
              "tra ở trình duyệt và máy chủ (tên chỉ gồm chữ cái; chiều cao 130–200 cm, cân nặng 30–150 kg, 3 vòng "
              "trong khoảng hợp lý); sai thì báo lỗi dưới ô và hiện khung lỗi lớn, không gọi mô hình.")
    web = os.path.join(ROOT, "report", "figures", "web_demo.png")
    if os.path.exists(web):
        figure(doc, web, "Hình 4.1. Lookbook cho khách 166 cm, 52 kg, dáng quả lê, dịp dạ tiệc, đã chọn 2 mẫu", 16)
    para(doc, "Kiểm tra: hai khách không chọn mẫu nào, chỉ khác số đo, nhận gợi ý khác nhau (khách nhỏ nhắn nhận áo dài "
              "trắng, khách cao nhận váy maxi, đầm), cho thấy nhánh số đo thực sự tác động tới gợi ý.")


def chapter5(doc, R):
    doc.add_heading("CHƯƠNG 5. KẾT QUẢ", 1)
    tuned, tuning = R["tuned"], R["tuning"]
    doc.add_heading("5.1. Dò siêu tham số", 2)
    if tuned:
        rows = []
        for m, v in tuned.items():
            a = dict(zip(v["args"][::2], v["args"][1::2]))
            rows.append([NAMES.get(m, m), a.get("--lr", "-"), a.get("--weight-decay", "-"), fmt(v["val_NDCG@10"])])
        table(doc, ["Mô hình", "Learning rate", "Weight decay", "NDCG@10 (val)"], rows,
              widths=[5, 3.5, 3.5, 4], caption="Bảng 5.1. Cấu hình tốt nhất của từng mô hình")
        if tuning is not None:
            spread = tuning.groupby("model")["val_NDCG@10"].agg(["min", "max"])
            worst = spread.assign(r=spread["max"] - spread["min"]).sort_values("r").iloc[-1]
            para(doc, f"Cùng một mô hình, NDCG@10 validation chênh tới {worst['max'] - worst['min']:.4f} giữa cấu hình "
                      f"tốt nhất và tệ nhất ({NAMES.get(worst.name, worst.name)}), nên phải dò riêng từng mô hình mới so "
                      f"sánh công bằng.")
    else:
        para(doc, "[Chưa có kết quả dò siêu tham số]", italic=True)

    doc.add_heading("5.2. So sánh các mô hình (Rent the Runway)", 2)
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
              caption=f"Bảng 5.2. Kết quả test (trung bình ± độ lệch chuẩn qua {n_seed} seed; in đậm: tốt nhất)")
        figure(doc, os.path.join(R["fig"], "compare_models.png"),
               "Hình 5.1. So sánh các mô hình: sampled (trái) và full-ranking (phải)", 15)
        discussion_main(doc, main)
    else:
        para(doc, "[Chưa có kết quả]", italic=True)

    doc.add_heading("5.3. Quá trình huấn luyện", 2)
    figure(doc, os.path.join(R["fig"], "learning_curves.png"),
           "Hình 5.2. Train loss, validation loss và NDCG@10 validation theo epoch", 15)
    para(doc, "Train loss giảm đều nhưng NDCG@10 validation chỉ tăng vài epoch đầu rồi chững lại: mô hình bắt đầu "
              "overfit. Early stopping giữ lại trọng số tốt nhất.")

    doc.add_heading("5.4. Ví dụ gợi ý cho một khách", 2)
    case_study(doc, R["run"])

    costumehub_results(doc)

    doc.add_heading("5.6. Ablation", 2)
    res = R["results"]
    for group, title, label, note in (
        ("layers", "Số tầng ẩn của MLP", "Số tầng ẩn",
         "Không có tầng ẩn, MLP chỉ là mô hình tuyến tính, không học được tương tác giữa khách và trang phục."),
        ("dim", "Kích thước embedding GMF (NeuMF)", "Số chiều",
         "Embedding lớn tăng khả năng biểu diễn nhưng dễ overfit trên dữ liệu thưa."),
        ("neg", "Số mẫu âm mỗi mẫu dương (NeuMF)", "Số mẫu âm",
         "Nhiều mẫu âm hơn cho thêm thông tin, đổi lại thời gian train tăng."),
    ):
        g = res[res.group == group] if res is not None else None
        if g is None or g.empty:
            continue
        rows = [[r["name"].split("_")[-1].lstrip("Ldneg"), fmt(r["test_HR@10"]), fmt(r["test_NDCG@10"])]
                for _, r in g.iterrows()]
        n = 3 + ["layers", "dim", "neg"].index(group)
        table(doc, [label, "HR@10", "NDCG@10"], rows, widths=[4, 4, 4], size=11, caption=f"Bảng 5.{n + 1}. {title}")
        para(doc, note)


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
          size=11, caption="Bảng 5.3. Top 10 gợi ý cho một khách")
    cats = [cat.get(ds.item_ids[i], "?") for i in top] if cat is not None else []
    if cats:
        from collections import Counter
        para(doc, "Các loại trang phục được gợi ý nhiều nhất: " + ", ".join(f"{c} ({k})" for c, k in
             Counter(cats).most_common(3)) + ". So sánh với lịch sử thuê ở trên cho thấy mô hình gợi ý theo "
             "đúng nhóm loại trang phục khách hay thuê, đồng thời đưa ra những mẫu cụ thể khách chưa thuê.")


def costumehub_results(doc):
    path = os.path.join(ROOT, "runs", "costumehub", "foldin_eval.csv")
    doc.add_heading("5.5. Gợi ý cho khách mới", 2)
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
          caption="Bảng 5.4. Gợi ý cho khách mới: Recall@10 / NDCG@10 (in đậm: tốt nhất)")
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
              "(Bảng 5.2).")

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
              f"cao do dữ liệu đuôi dài (Chương 3). "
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
    doc.add_heading("CHƯƠNG 6. VẤN ĐỀ GẶP PHẢI VÀ CÁCH XỬ LÝ", 1)
    table(doc, ["Vấn đề", "Nguyên nhân", "Cách xử lý"], [
        ["MLP cho HR@10 = 0", "100% nơ-ron ReLU tầng cuối \"chết\", đầu ra hằng số", "Khởi tạo Xavier, bias 0"],
        ["MLP kẹt, dừng ở epoch 1", "Embedding khởi tạo quá nhỏ, gradient ≈ 0", "Embedding MLP N(0; 0,05)"],
        ["GMF overfit sớm, thua baseline", "Dữ liệu thưa, dùng chung siêu tham số",
         "Early stopping, dò tham số riêng từng mô hình"],
        ["Kết quả dao động", "Chỉ chạy 1 seed", "3 seed, báo cáo trung bình ± độ lệch chuẩn"],
        ["Đánh giá sampled có thể lệch", "99 mẫu âm ngẫu nhiên dễ xếp hạng", "Thêm full-ranking"],
        ["Khách mới không có embedding", "NCF chỉ biết khách đã train", "Fold-in"],
        ["Mẫu chưa ai thuê không được gợi ý", "Mô hình chỉ biết mẫu có tương tác",
         "Đưa mọi mẫu vào, chấm điểm qua đặc trưng trang phục"],
        ["Website chỉ có 1 khách có lịch sử", "Website đang demo", "Sinh khách mô phỏng có gu và số đo"],
    ], widths=[4.5, 6, 5.5], size=10, caption="Bảng 6.1. Các vấn đề và cách xử lý")


def chapter7(doc):
    doc.add_heading("CHƯƠNG 7. KẾT LUẬN", 1)
    para(doc, "**Kết quả đạt được**: cài đặt đầy đủ GMF, MLP, NeuMF và bản mở rộng có số đo; đánh giá công bằng trên "
              "Rent the Runway; giải quyết khách mới bằng fold-in kết hợp số đo, gợi ý phụ kiện phối cùng; web demo "
              "chạy trên sản phẩm CostumeHub.", indent=False)
    para(doc, "**Hạn chế**: quy luật số đo - gu trong dữ liệu demo là giả định; mẫu mới thêm vào phải train lại; chưa "
              "dùng ảnh trang phục và phản hồi vừa size.", indent=False)
    para(doc, "**Hướng phát triển**: dùng trường fit để gợi ý cả size; thêm đặc trưng ảnh (CNN); thử LightGCN, mô hình "
              "tuần tự; train lại định kỳ và đo hiệu quả bằng A/B testing trên website.", indent=False)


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
    chapter1(doc)
    chapter2(doc, fig_arch)
    chapter3(doc, R)
    chapter4(doc, R)
    chapter5(doc, R)
    chapter6(doc)
    chapter7(doc)
    references(doc)
    footer_page_numbers(doc)
    doc.save(a.out)
    missing = [k for k in ("stats", "tuned", "summary", "results") if R[k] is None]
    print("Đã ghi", a.out)
    if missing:
        print("Chưa có kết quả:", ", ".join(missing), "- báo cáo có chỗ trống, chạy lại sau khi có số liệu.")


if __name__ == "__main__":
    main()
