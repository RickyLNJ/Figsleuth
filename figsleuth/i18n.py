"""Minimal two-language strings (en / zh)."""
LANG = "en"

S = {
    "page_fig": {"en": "p.{page} fig.{idx}", "zh": "第{page}页 图{idx}"},
    "page_render": {"en": "p.{page} (rendered page)", "zh": "第{page}页（整页渲染）"},
    "panel": {"en": " panel {n} (x={x}, y={y}, {w}×{h})", "zh": " 面板{n}（x={x}, y={y}, {w}×{h}）"},
    "whole": {"en": " (whole figure)", "zh": "（整图）"},
    "same_object": {"en": "The same embedded image appears more than once (ignore if it is a logo/header)",
                    "zh": "同一张图片在文件里出现了不止一次（若是页眉/logo可忽略）"},
    "mirror": {"en": "mirrored", "zh": "镜像翻转"},
    "vflip": {"en": "flipped vertically", "zh": "上下翻转"},
    "rot": {"en": "rotated {a}°", "zh": "旋转{a}°"},
    "rot_approx": {"en": "rotated ~{a}°", "zh": "旋转约{a}°"},
    "scale": {"en": "scaled ~{s}×", "zh": "缩放约{s}倍"},
    "partial": {"en": "only part of the area corresponds (cropped, or inside an unsplit multi-panel figure)",
                "zh": "只有部分区域对应（裁切，或位于未拆开的多面板图里）"},
    "contrast": {"en": "brightness/contrast differs", "zh": "亮度/对比度不同"},
    "clone": {"en": "region repeated within the same panel", "zh": "同一面板内部有区域重复"},
    "near_exact": {"en": "near-identical duplicate", "zh": "几乎原样重复"},
    "sep": {"en": ", ", "zh": "，"},
    # report
    "title": {"en": "Figure duplication self-check report", "zh": "图像重复自查报告"},
    "lv_high": {"en": "High", "zh": "高"},
    "lv_medium": {"en": "Medium", "zh": "中"},
    "lv_low": {"en": "Low (worth a quick look)", "zh": "低（建议人工看一眼）"},
    "suspicion": {"en": "Suspicion", "zh": "可疑度"},
    "nums": {"en": "correlation {ncc:.3f} · matched keypoints {inl} · angle {ang:.1f}° · scale {sc:.2f} · gain {g:.2f} / offset {o:.1f}",
             "zh": "相关系数 {ncc:.3f} · 一致关键点 {inl} · 角度 {ang:.1f}° · 缩放 {sc:.2f} · 亮度增益 {g:.2f} / 偏移 {o:.1f}"},
    "none": {"en": "No suspicious duplicated regions found.", "zh": "没有发现可疑的重复区域。"},
    "skipped": {"en": "Skipped {n} chart/diagram panels (use --include-graphics to include them)",
                "zh": "跳过了 {n} 个图表/示意图类面板（加 --include-graphics 可一起查）"},
    "file": {"en": "File", "zh": "文件"},
    "counts1": {"en": "{f} images, {p} panels, {c} compared", "zh": "图片 {f} 张，切出面板 {p} 个，参与比对 {c} 个"},
    "counts2": {"en": "Findings: high {h}, medium {m}, low {l}", "zh": "可疑：高 {h} 处，中 {m} 处，低 {l} 处"},
    "time": {"en": "{s:.1f} s, run entirely on this computer; nothing was uploaded",
             "zh": "用时 {s:.1f} 秒，全程在本机运行，没有上传任何内容"},
    "generated": {"en": "Generated {t}", "zh": "生成时间 {t}"},
    "note": {"en": "Red outlines mark the two corresponding regions. The tool only points out areas that look like the same pixels; it does not judge whether anything is wrong. Zoomed insets of the same sample or legitimately reused controls will also be flagged and should be explained in the figure legend.",
             "zh": "红框是两处相互对应的区域。工具只指出“看起来是同一块像素”的地方，不判断是否违规：同一样本的放大图、合理复用的对照等需要作者自己确认并在图注中说明。"},
    # cli
    "cli_desc": {"en": "Offline figure-duplication self-check for manuscripts", "zh": "本地论文图像重复自查（不联网）"},
    "cli_found": {"en": "{f} images, {p} panels, {c} compared", "zh": "图片 {f} 张，面板 {p} 个，参与比对 {c} 个"},
    "cli_done": {"en": "Done: high {h} · medium {m} · low {l}, {s:.1f} s", "zh": "完成：高 {h} · 中 {m} · 低 {l}，用时 {s:.1f} 秒"},
    "cli_report": {"en": "Report: {p}", "zh": "报告：{p}"},
    "cli_novec": {"en": "Note: no bitmap images found in the PDF. If the figures are vector graphics, try --render-pages.",
                  "zh": "提示：PDF 里没找到位图。如果图是矢量格式，试试 --render-pages。"},
}


def set_lang(lang):
    global LANG
    LANG = "zh" if str(lang).lower().startswith("zh") else "en"


def T(key, **kw):
    return S[key][LANG].format(**kw)
