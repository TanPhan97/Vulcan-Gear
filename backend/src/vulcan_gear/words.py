"""Texts that go into files: drawing, data sheet and calculation report. The texts of the window are
in frontend/src/i18n."""

from __future__ import annotations

from typing import Any, Literal

Lang = Literal["en", "vi"]

# key: English, Vietnamese, unit
WORDS: dict[str, tuple[str, str, str]] = {
    "teeth": ("Number of teeth", "Số răng", ""),
    "z": ("Number of teeth", "Số răng", ""),
    "starts": ("Number of starts", "Số đầu mối ren", ""),
    "module": ("Normal module", "Module pháp", "mm"),
    "module_end": ("Module at the large end", "Module mặt mút lớn", "mm"),
    "module_axial": ("Axial module", "Module dọc trục", "mm"),
    "pressure_angle": ("Pressure angle", "Góc áp lực", "°"),
    "helix_angle": ("Helix angle", "Góc nghiêng răng", "°"),
    "lead_angle": ("Lead angle", "Góc nâng ren vít", "°"),
    "hand": ("Hand", "Chiều nghiêng", ""),
    "right": ("Right", "Phải", ""),
    "left": ("Left", "Trái", ""),
    "herringbone": ("Herringbone", "Chữ V", ""),
    "x": ("Profile shift x", "Hệ số dịch chỉnh x", ""),
    "x2": ("Profile shift of gear 2", "Hệ số dịch chỉnh bánh 2", ""),
    "x3": ("Profile shift of the ring gear", "Hệ số dịch chỉnh vành răng", ""),
    "z3": ("Teeth of the ring gear", "Số răng vành răng", ""),
    "h": ("Tooth height", "Chiều cao răng", "mm"),
    "tip": ("Tip thickness", "Bề dày đỉnh răng", "mm"),
    "volume": ("Volume", "Thể tích", "mm³"),
    "width": ("Face width", "Bề rộng răng", "mm"),
    "bore": ("Bore diameter", "Đường kính lỗ trục", "mm"),
    "d": ("Pitch diameter", "Đường kính vòng chia", "mm"),
    "da": ("Tip diameter", "Đường kính vòng đỉnh", "mm"),
    "df": ("Root diameter", "Đường kính vòng chân", "mm"),
    "db": ("Base diameter", "Đường kính vòng cơ sở", "mm"),
    "dform": ("Form diameter", "Đường kính bắt đầu thân khai", "mm"),
    "outer": ("Outside diameter", "Đường kính ngoài", "mm"),
    "delta": ("Pitch cone angle", "Góc côn chia", "°"),
    "delta_a": ("Tip cone angle", "Góc côn đỉnh", "°"),
    "delta_f": ("Root cone angle", "Góc côn chân", "°"),
    "zv": ("Virtual number of teeth", "Số răng tương đương", ""),
    "lead": ("Lead", "Bước xoắn", "mm"),
    "pitch": ("Pitch", "Bước răng", "mm"),
    "length": ("Length", "Chiều dài", "mm"),
    "height": ("Total height", "Chiều cao tổng", "mm"),
    "span_k": ("Teeth spanned k", "Số răng đo k", ""),
    "span": ("Span measurement Wk", "Khoảng pháp tuyến chung Wk", "mm"),
    "span_max": ("Wk, maximum", "Wk lớn nhất", "mm"),
    "span_min": ("Wk, minimum", "Wk nhỏ nhất", "mm"),
    "pin": ("Measuring pin diameter", "Đường kính con lăn đo", "mm"),
    "over_pins": ("Measurement over pins", "Kích thước qua con lăn", "mm"),
    "pins_max": ("Over pins, maximum", "Qua con lăn, lớn nhất", "mm"),
    "pins_min": ("Over pins, minimum", "Qua con lăn, nhỏ nhất", "mm"),
    "quality": ("Tolerance class", "Cấp chính xác", ""),
    "fpt": ("Single pitch deviation fpt", "Sai lệch bước đơn fpt", "µm"),
    "Fp": ("Total pitch deviation Fp", "Sai lệch bước tổng Fp", "µm"),
    "Fa": ("Total profile deviation Fα", "Sai lệch biên dạng tổng Fα", "µm"),
    "ffa": ("Profile form deviation ffα", "Sai lệch hình dạng biên dạng ffα", "µm"),
    "fHa": ("Profile slope deviation fHα", "Sai lệch góc biên dạng fHα", "µm"),
    "Fb": ("Total helix deviation Fβ", "Sai lệch hướng răng tổng Fβ", "µm"),
    "ffb": ("Helix form deviation ffβ", "Sai lệch hình dạng hướng răng ffβ", "µm"),
    "fHb": ("Helix slope deviation fHβ", "Sai lệch góc hướng răng fHβ", "µm"),
    "Fr": ("Runout Fr", "Độ đảo Fr", "µm"),
    # meshes
    "a": ("Centre distance", "Khoảng cách trục", "mm"),
    "a0": ("Reference centre distance", "Khoảng cách trục chuẩn", "mm"),
    "alpha_w": ("Operating pressure angle", "Góc ăn khớp", "°"),
    "ratio": ("Gear ratio", "Tỉ số truyền", ""),
    "travel": ("Rack travel per turn", "Hành trình thanh răng mỗi vòng", "mm"),
    "eps_a": ("Transverse contact ratio εα", "Hệ số trùng khớp ngang εα", ""),
    "eps_b": ("Overlap ratio εβ", "Hệ số trùng khớp dọc εβ", ""),
    "eps": ("Total contact ratio εγ", "Hệ số trùng khớp tổng εγ", ""),
    "c1": ("Tip clearance of the first gear", "Khe hở đỉnh răng bánh thứ nhất", "mm"),
    "c2": ("Tip clearance of the second gear", "Khe hở đỉnh răng bánh thứ hai", "mm"),
    "jt": ("Circumferential backlash", "Khe hở cạnh răng theo chu vi", "mm"),
    "jn": ("Normal backlash", "Khe hở cạnh răng theo pháp tuyến", "mm"),
    "q": ("Diameter quotient q", "Hệ số đường kính q", ""),
    "efficiency": ("Meshing efficiency", "Hiệu suất ăn khớp", "%"),
    "cone": ("Cone distance", "Chiều dài côn", "mm"),
    "delta1": ("Pitch cone angle of gear 1", "Góc côn chia bánh 1", "°"),
    "delta2": ("Pitch cone angle of gear 2", "Góc côn chia bánh 2", "°"),
    "total": ("Total ratio", "Tỉ số truyền tổng", ""),
    "carrier": ("Carrier turns per input turn", "Số vòng cần dẫn trên một vòng đầu vào", ""),
    # belt, chain, spline, carrier
    "belt_size": ("Belt profile", "Loại đai", ""),
    "chain_size": ("Chain ISO 606", "Loại xích ISO 606", ""),
    "loop": ("Teeth of the belt", "Số răng dây đai", ""),
    "links": ("Links of the chain", "Số mắt xích", ""),
    "loop_length": ("Length of the belt or chain", "Chiều dài dây đai / xích", "mm"),
    "belt_width": ("Belt width", "Bề rộng đai", "mm"),
    "wrap": ("Wrap angle on the small wheel", "Góc ôm trên bánh nhỏ", "°"),
    "inside": ("Teeth in mesh on the small wheel", "Số răng ăn khớp trên bánh nhỏ", ""),
    "flange_d": ("Flange diameter", "Đường kính vành chặn", "mm"),
    "db_ref": ("Reference diameter dB", "Đường kính danh nghĩa dB", "mm"),
    "bearing_h": ("Contact height of the teeth", "Chiều cao tiếp xúc của răng", "mm"),
    "bearing_l": ("Contact length", "Chiều dài tiếp xúc", "mm"),
    "throat_r": ("Throat radius", "Bán kính phần ôm", "mm"),
    "pins": ("Pins", "Số chốt", ""),
    "plate": ("Plate thickness", "Bề dày đĩa", "mm"),
    "pin_d": ("Pin diameter", "Đường kính chốt", "mm"),
    "pin_l": ("Pin length", "Chiều dài chốt", "mm"),
    "spiral_angle": ("Spiral angle", "Góc xoắn răng", "°"),
    "force_w": ("Force per mm of belt width, with KA", "Lực trên 1 mm bề rộng đai, có KA", "N/mm"),
    "chain_s": ("Static safety factor of the chain", "Hệ số an toàn tĩnh của xích", ""),
    "pressure": ("Flank pressure", "Áp suất trên mặt răng", "MPa"),
    # strength
    "ft": ("Tangential force", "Lực vòng", "N"),
    "v": ("Pitch line speed", "Vận tốc vòng", "m/s"),
    "sh": ("Contact stress σH", "Ứng suất tiếp xúc σH", "MPa"),
    "SH1": ("Pitting safety factor SH, first gear", "Hệ số an toàn tiếp xúc SH, bánh thứ nhất", ""),
    "SH2": ("Pitting safety factor SH, second gear", "Hệ số an toàn tiếp xúc SH, bánh thứ hai", ""),
    "sf1": ("Tooth root stress σF, first gear", "Ứng suất uốn chân răng σF, bánh thứ nhất", "MPa"),
    "sf2": ("Tooth root stress σF, second gear", "Ứng suất uốn chân răng σF, bánh thứ hai", "MPa"),
    "SF1": ("Bending safety factor SF, first gear", "Hệ số an toàn uốn SF, bánh thứ nhất", ""),
    "SF2": ("Bending safety factor SF, second gear", "Hệ số an toàn uốn SF, bánh thứ hai", ""),
    "t2": ("Output torque", "Mô men đầu ra", "N·m"),
    "loss": ("Power loss", "Tổn thất công suất", "W"),
    "material": ("Material", "Vật liệu", ""),
    # words
    "gear_n": ("Gear {n}", "Bánh răng {n}", ""),
    "mesh_n": ("Gear {a} with gear {b}", "Bánh {a} ăn khớp bánh {b}", ""),
    "gears": ("Gears", "Các bánh răng", ""),
    "meshes": ("Meshes", "Các cặp ăn khớp", ""),
    "set": ("Whole set", "Cả bộ", ""),
    "strength": ("Strength", "Độ bền", ""),
    "positions": ("Positions", "Vị trí", ""),
    "value": ("Quantity", "Đại lượng", ""),
    "unit": ("Unit", "Đơn vị", ""),
    "sheet": ("Gear data sheet", "Bảng thông số bánh răng", ""),
    "spectrum": ("Load spectrum", "Phổ tải", ""),
    "level": ("Level", "Mức", ""),
    "torque_part": ("Torque (%)", "Mô men (%)", ""),
    "speed_part": ("Speed (%)", "Tốc độ (%)", ""),
    "time_part": ("Time (%)", "Thời gian (%)", ""),
    "verdict": ("Result", "Kết luận", ""),
    "ok": ("Sufficient", "Đạt", ""),
    "not_ok": ("Not sufficient", "Không đạt", ""),
    "phase": ("Rotation angle", "Góc xoay", "°"),
    "direction": ("Direction of the axis", "Hướng trục", ""),
    "kind": ("Type", "Loại", ""),
    "view_front": ("Front", "Trước", ""),
    "view_back": ("Back", "Sau", ""),
    "view_left": ("Left", "Trái", ""),
    "view_right": ("Right", "Phải", ""),
    "view_top": ("Top", "Trên", ""),
    "view_bottom": ("Bottom", "Dưới", ""),
    "single": ("Single gear", "Bánh răng đơn", ""),
    "external": ("External gear pair", "Cặp bánh răng ăn khớp ngoài", ""),
    "internal": ("Internal gear pair", "Cặp bánh răng ăn khớp trong", ""),
    "rack": ("Rack and pinion", "Bánh răng - thanh răng", ""),
    "planetary": ("Planetary gear set", "Bộ truyền hành tinh", ""),
    "train": ("Gear train", "Hệ bánh răng", ""),
    "worm": ("Worm gear pair", "Trục vít - bánh vít", ""),
    "bevel": ("Straight bevel gear pair", "Cặp bánh răng côn răng thẳng", ""),
    "spiral": ("Spiral bevel gear pair", "Cặp bánh răng côn răng xoắn", ""),
    "belt": ("Timing belt drive", "Bộ truyền đai răng", ""),
    "chain": ("Chain drive", "Bộ truyền xích", ""),
    "spline": ("Involute spline DIN 5480", "Then hoa thân khai DIN 5480", ""),
    "the_carrier": ("Carrier", "Cần dẫn", ""),
    "pulley_n": ("Pulley {n}", "Puli {n}", ""),
    "sprocket_n": ("Sprocket {n}", "Đĩa xích {n}", ""),
    "the_shaft": ("Shaft", "Trục", ""),
    "the_hub": ("Hub", "Moay-ơ", ""),
    "sun": ("Sun gear", "Bánh mặt trời", ""),
    "planet": ("Planet gear", "Bánh hành tinh", ""),
    "ring": ("Ring gear", "Vành răng", ""),
    "the_worm": ("Worm", "Trục vít", ""),
    "the_wheel": ("Worm wheel", "Bánh vít", ""),
    "the_rack": ("Rack", "Thanh răng", ""),
    # materials
    "m_c45": ("C45, quenched and tempered", "Thép C45 nhiệt luyện", ""),
    "m_42crmo4": ("42CrMo4, quenched and tempered", "Thép 42CrMo4 nhiệt luyện", ""),
    "m_42crmo4n": ("42CrMo4, nitrided", "Thép 42CrMo4 thấm nitơ", ""),
    "m_16mncr5": ("16MnCr5, case-hardened", "Thép 16MnCr5 thấm cacbon tôi cứng", ""),
    "m_18crnimo7": ("18CrNiMo7-6, case-hardened", "Thép 18CrNiMo7-6 thấm cacbon tôi cứng", ""),
    "m_304": ("Stainless steel 304", "Thép không gỉ 304", ""),
    "m_cusn12": ("Bronze CuSn12", "Đồng thanh CuSn12", ""),
    "m_7075": ("Aluminium 7075-T6", "Nhôm 7075-T6", ""),
    "m_pom": ("POM", "POM", ""),
    "m_pa66": ("PA66, conditioned", "PA66 đã hút ẩm", ""),
    "m_pa12": ("PA12, SLS or MJF print", "PA12 in SLS / MJF", ""),
    "m_pacf": ("PA-CF, FDM print", "PA-CF in FDM", ""),
    "m_pla": ("PLA, FDM print", "PLA in FDM", ""),
    "m_petg": ("PETG, FDM print", "PETG in FDM", ""),
    "m_abs": ("ABS, FDM print", "ABS in FDM", ""),
    "m_custom": ("Custom values", "Tự nhập", ""),
}


def w(key: str, lang: Lang) -> str:
    return WORDS[key][1 if lang == "vi" else 0]


def unit(key: str) -> str:
    return WORDS[key][2] if key in WORDS else ""


def fmt(v: float, digits: int = 4) -> str:
    """Without trailing zeros."""
    text = f"{v:.{digits}f}"
    return (text.rstrip("0").rstrip(".") if "." in text else text).replace("-0", "0") if abs(v) < 0.5 * 10**-digits \
        else (text.rstrip("0").rstrip(".") if "." in text else text)


def gear_name(kind: str, shape: str, i: int, worm: bool, lang: Lang, own: str = "") -> str:
    """"Sun gear", "Gear 2", ..."""
    if own:
        return f"{w('gear_n', lang).format(n=i)} ({own})"
    if kind == "planetary":
        return w(("sun", "planet", "ring", "the_carrier")[i - 1], lang)
    if kind == "spline":
        return w("the_shaft" if i == 1 else "the_hub", lang)
    if shape in ("pulley", "sprocket"):
        return w(f"{shape}_n", lang).format(n=i)
    if kind == "worm":
        return w("the_worm" if worm else "the_wheel", lang)
    if shape == "rack":
        return w("the_rack", lang)
    return w("gear_n", lang).format(n=i)


def kind_name(p: Any, lang: Lang) -> str:
    return w("spiral" if p.kind == "bevel" and p.helix_angle else p.kind, lang)


def module_name(p: Any) -> str:
    return {"worm": "module_axial", "bevel": "module_end"}.get(p.kind, "module")
