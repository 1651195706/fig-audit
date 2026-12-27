"""Small deterministic, entirely synthetic manuscript fixtures."""
import struct
import zipfile
import zlib
from pathlib import Path

from .inspectors import A, P, REL, inspect_license_pdf, inspect_svg
from .manifest import dump


def png(variant=False, dpi=True):
    def chunk(tag, payload):
        return (struct.pack(">I", len(payload)) + tag + payload
                + struct.pack(">I", zlib.crc32(tag + payload)))
    width, height = 320, 180
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for x in range(width):
            radius = (x - 160) ** 2 + (y - 90) ** 2
            if (x - (170 if variant else 146)) ** 2 + (y - 87) ** 2 < 680:
                rows.extend((220, 101, 66) if variant else (18, 76, 109))
            elif radius < 4900:
                rows.extend((125, 208, 193))
            else:
                rows.extend((248, 250, 250))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + (chunk(b"pHYs", struct.pack(">IIB", 11811, 11811, 1)) if dpi else b"")
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def svg(revised=False):
    return f"""<svg xmlns="http://www.w3.org/2000/svg"
 xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" width="500" height="200" viewBox="0 0 500 200">
 <g id="A" inkscape:label="Baseline"><text x="20" y="24">A   Baseline</text>
 <circle cx="100" cy="110" r="60" fill="#83ccbb"/><circle cx="90" cy="110" r="18" fill="#185576"/></g>
 <g id="B" inkscape:label="Treatment">
 <metadata xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:cc="http://creativecommons.org/ns#">
 <dc:title>Treatment</dc:title><dc:creator>Example Lab</dc:creator><dc:rights>Bioicons</dc:rights>
 <dc:source>https://example.invalid/treatment</dc:source>
 <cc:license>https://creativecommons.org/licenses/by-sa/4.0/</cc:license></metadata><text x="270" y="24">B   Treatment</text>
 <circle cx="375" cy="110" r="60" fill="#83ccbb"/>
 <path d="M345 110 h{65 if revised else 30}" stroke="#19344a" stroke-width="8"/>
 <image href="reference.png" x="440" y="140" width="60" height="34"/></g></svg>"""


OFFICE = REL[1:-1].rsplit("/", 1)[0] + "/relationships/"
PACKAGE = "http://schemas.openxmlformats.org/package/2006/relationships"


def relationships(*pairs):
    fragments = []
    for i, (kind, target) in enumerate(pairs, 1):
        url = PACKAGE + "/metadata/core-properties" if kind == "core" else OFFICE + kind
        fragments.append(f'<Relationship Id="rId{i}" Type="{url}" Target="{target}"/>')
    return f'<Relationships xmlns="{PACKAGE}">' + "".join(fragments) + "</Relationships>"


def theme():
    colors = zip("dk1 lt1 dk2 lt2 accent1 accent2 accent3 accent4 accent5 accent6 hlink folHlink".split(),
                 "000000 FFFFFF 192E3F F4F6F8 00887A E17749 3988AC FFBF00 227755 888888 0000FF 880088".split())
    palette = "".join(f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>' for k, v in colors)
    fonts = "".join(f'<a:{key}Font><a:latin typeface="Arial"/><a:ea typeface=""/><a:cs typeface=""/></a:{key}Font>'
                    for key in ("major", "minor"))
    fill = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    line = '<a:ln>' + fill + '</a:ln>'
    effect = '<a:effectStyle><a:effectLst/></a:effectStyle>'
    return f"""<a:theme xmlns:a="{A[1:-1]}" name="Study"><a:themeElements>
<a:clrScheme name="Study">{palette}</a:clrScheme><a:fontScheme name="Study">{fonts}</a:fontScheme>
<a:fmtScheme name="Study"><a:fillStyleLst>{fill*3}</a:fillStyleLst><a:lnStyleLst>{line*3}</a:lnStyleLst>
<a:effectStyleLst>{effect*3}</a:effectStyleLst><a:bgFillStyleLst>{fill*3}</a:bgFillStyleLst></a:fmtScheme>
</a:themeElements></a:theme>"""


def pptx(path, case="base"):
    ns = f'xmlns:p="{P[1:-1]}" xmlns:a="{A[1:-1]}" xmlns:r="{REL[1:-1]}"'
    group = """<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>"""
    empty = f"<p:cSld><p:spTree>{group}</p:spTree></p:cSld>"
    crop = '<a:srcRect l="12000" t="4000"/>' if case == "crop" else ""
    x = 1440000 if case == "move" else 720000
    title = "Cell response R1" if case == "title" else "Cell response"
    parts = {
        "presentation.xml": "presentation.main", "slides/slide1.xml": "slide",
        "slideMasters/slideMaster1.xml": "slideMaster", "slideLayouts/slideLayout1.xml": "slideLayout"}
    overrides = "".join(f'<Override PartName="/ppt/{k}" ContentType="application/vnd.openxmlformats-officedocument.presentationml.{v}+xml"/>'
                        for k, v in parts.items())
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        def write(name, body):
            entry = zipfile.ZipInfo(name, (2026, 12, 1, 0, 0, 0))
            archive.writestr(entry, body, compress_type=zipfile.ZIP_DEFLATED)

        write("[Content_Types].xml", f"""<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>
<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>
{overrides}</Types>""")
        write("_rels/.rels", relationships(("officeDocument", "ppt/presentation.xml"), ("core", "docProps/core.xml")))
        write("docProps/core.xml", f"""<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
 xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{title}</dc:title></cp:coreProperties>""")
        write("ppt/presentation.xml", f"""<p:presentation {ns}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>
<p:sldIdLst><p:sldId id="256" r:id="rId2"/></p:sldIdLst><p:sldSz cx="9144000" cy="6858000"/>
<p:notesSz cx="6858000" cy="9144000"/></p:presentation>""")
        write("ppt/_rels/presentation.xml.rels", relationships(("slideMaster", "slideMasters/slideMaster1.xml"),
                                                               ("slide", "slides/slide1.xml")))
        write("ppt/theme/theme1.xml", theme())
        write("ppt/slideMasters/slideMaster1.xml", f"""<p:sldMaster {ns}>{empty}
<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3"
 accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>
<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>""")
        write("ppt/slideMasters/_rels/slideMaster1.xml.rels",
              relationships(("slideLayout", "../slideLayouts/slideLayout1.xml"), ("theme", "../theme/theme1.xml")))
        write("ppt/slideLayouts/slideLayout1.xml", f'<p:sldLayout {ns} type="blank">{empty}</p:sldLayout>')
        write("ppt/slideLayouts/_rels/slideLayout1.xml.rels", relationships(("slideMaster", "../slideMasters/slideMaster1.xml")))
        write("ppt/slides/_rels/slide1.xml.rels", relationships(("image", "../media/cell.png"),
                                                               ("slideLayout", "../slideLayouts/slideLayout1.xml")))
        write("ppt/slides/slide1.xml", f"""<p:sld {ns}><p:cSld><p:spTree>{group}
<p:pic><p:nvPicPr><p:cNvPr id="2" name="Cell"/><p:cNvPicPr/><p:nvPr/></p:nvPicPr>
<p:blipFill><a:blip r:embed="rId1"/>{crop}<a:stretch><a:fillRect/></a:stretch></p:blipFill>
<p:spPr><a:xfrm><a:off x="{x}" y="720000"/><a:ext cx="5760000" cy="3240000"/></a:xfrm>
<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic></p:spTree></p:cSld></p:sld>""")
        write("ppt/media/cell.png", png(case == "replace"))


def asset(name, source, license_name, modified=False):
    return dict(name=name, source=source, license=license_name, author="Example Lab",
                url="https://example.invalid/" + name.lower().replace(" ", "-"), modified=modified)


def fixtures(out):
    root = Path(out) / "fixtures"
    for rev in ("R0", "R1"):
        revised = rev == "R1"
        folder = root / rev
        folder.mkdir(parents=True, exist_ok=True)
        panels = []

        def panel(pid, figure, name, tool, assets, tier="", **extra):
            panels.append(dict(panel_id=pid, figure_id=figure, file_path=name, format=name.split(".")[-1],
                               source_tool=tool, plan_tier=tier, assets=assets, **extra))

        (folder / "reference.png").write_bytes(png())
        panel("1A", "Fig. 1", "reference.png", "BioRender",
              [asset("Reference cell", "BioRender", "BioRender publication")], "Academic")
        (folder / "response.svg").write_text(svg(revised), encoding="utf-8")
        panel("1B", "Fig. 1", "response.svg", "Inkscape",
              [asset("Cytoplasm", "Bioicons / Servier", "CC BY 3.0"),
               asset("Nucleus", "SciDraw", "CC BY 4.0", True)], svg_group="A")
        treatment = inspect_svg(folder / "response.svg")["groups"][1]["metadata"]["assets"]
        treatment[0]["modified"] = True
        panel("1C", "Fig. 1", "response.svg", "Illustrator", treatment, svg_group="Treatment")
        for index, case in enumerate(("move", "crop", "replace", "title")):
            name = case + ".pptx"
            pptx(folder / name, case if revised else "base")
            panel("2" + "ABCD"[index], "Fig. 2", name, "PowerPoint",
                  [asset("Response cell", "BioRender", "BioRender publication", revised and index < 3)],
                  "Academic")
        name = "timepoint-final.png" if revised else "timepoint.png"
        (folder / name).write_bytes(png(True))
        panel("S1", "Fig. S1", name, "Inkscape", [asset("Timepoint", "Example Lab", "Original")])
        (folder / "control.png").write_bytes(png())
        panel("S2", "Fig. S2", "control.png", "PowerPoint",
              [] if revised else [asset("Control", "NIH BioArt", "Public Domain")])
        pdf = folder / "shared.pdf"
        body = zlib.compress(b"BT (Synthetic BioRender example) Tj (License ID: BR-example) Tj "
                             b"(Issued Date: 2026-11-17) Tj (Figure Title: Cell response) Tj "
                             b"(Publication link: https://example.invalid/shared-record) Tj ET")
        pdf.write_bytes(b"%PDF-1.4\n% SYNTHETIC PLACEHOLDER ONLY - NO RIGHTS\n1 0 obj\n"
                        b"<< /Filter /FlateDecode /Length " + str(len(body)).encode() +
                        b" >>\nstream\n" + body + b"\nendstream\nendobj\n%%EOF\n")
        rec = inspect_license_pdf(pdf)
        rec.update(record_id="BR-example", file_path=pdf.name,
                   covers_panels=["1A", "2A", "2B", "2C", "2D"])
        data = dict(schema_version=1, manuscript=dict(revision_label=rev, synthetic=True,
                    target_journal="Example Cell Reports" if revised else "Example Biology"),
                    panels=panels, license_records=[rec])
        (folder / "manifest.json").write_text(dump(data), encoding="utf-8")
    return root / "R0", root / "R1"
