"""Original vector art. Coordinates are local to each glyph. Artwork dedicated to CC0 1.0."""
import math
import xml.etree.ElementTree as ET

PROVENANCE = dict(source="fig-audit-builtins", license="CC0-1.0",
                  author="fig-audit procedural library", original=True)
STANDARD = dict(top=(50, 0), bottom=(50, 100), left=(0, 50), right=(100, 50), center=(50, 50))
REGISTRY = {}


def component(name, width=100, height=100, **ports):
    def register(draw):
        REGISTRY[name] = dict(size=(width, height), ports=dict(STANDARD, **ports), draw=draw)
        return draw
    return register


def fmt(v):
    if isinstance(v, (float, int)):
        return f"{v:.6f}".rstrip("0").rstrip(".") if abs(v) >= 0.0000005 else "0"
    return str(v)


def element(parent, tag, **attrs):
    return ET.SubElement(parent, tag, {k.replace("_", "-"): fmt(v) for k, v in attrs.items() if v is not None})


class Pen:
    def __init__(self, group, defs, node, colors):
        self.node, self.group, self.defs = node, group, defs
        self.colors = dict(colors)
        self.colors.update({k: v for k, v in node.style_overrides.items() if k in colors})
        self.index = {}
        self.edge = node.style_overrides.get("stroke_width", 1.7)

    def paint(self, color):
        if not color.startswith("~"):
            return self.colors.get(color, color)
        key = color[1:]
        if key not in self.index:
            name = "fa-grad-" + self.node.id + "-" + key
            g = element(self.defs, "linearGradient", id=name, x1="0%", y1="0%", x2="30%", y2="100%")
            for offset, mix in ((0, .56), (.55, .18), (1, 0)):
                raw = self.colors[key][1:]
                light = "#" + "".join(f"{round(int(raw[i:i+2],16)*(1-mix)+255*mix):02x}" for i in (0, 2, 4))
                element(g, "stop", offset=offset, stop_color=light)
            self.index[key] = "url(#" + name + ")"
        return self.index[key]

    def shape(self, tag, fill, stroke, sw, **attrs):
        style = self.node.style_overrides
        if fill.startswith("~"):
            fill = style.get("fill", fill)
        if stroke == "line":
            stroke = style.get("stroke", stroke)
        return element(self.group, tag, fill=self.paint(fill), stroke=self.paint(stroke),
                       stroke_width=self.edge if sw is None else sw, **attrs)

    def path(self, d, fill="none", stroke="line", sw=None, **attrs):
        return self.shape("path", fill, stroke, sw, d=d, **attrs)

    def oval(self, x, y, rx, ry=None, fill="~primary", stroke="line", sw=None, **attrs):
        return self.shape("ellipse", fill, stroke, sw, cx=x, cy=y, rx=rx, ry=rx if ry is None else ry, **attrs)

    def box(self, x, y, w, h, r, fill="~primary", stroke="line", sw=None, **attrs):
        return self.shape("rect", fill, stroke, sw, x=x, y=y, width=w, height=h, rx=r, **attrs)


def draw_component(group, defs, node, colors):
    # Preserve round heads as a membrane grows. Label frames use native coordinates.
    native = node.component in ("phospholipid_bilayer", "cell_membrane_arc", "label_box", "badge")
    scale = node.height / 100
    sx = scale if native else node.width / 100
    local = element(group, "g", transform=f"scale({fmt(sx)} {fmt(scale)})",
                    stroke_linejoin="round", stroke_linecap="round")
    REGISTRY[node.component]["draw"](Pen(local, defs, node, colors))


@component("phospholipid_bilayer", 420, 64, extracellular=(50, 10), cytosolic=(50, 90))
@component("cell_membrane_arc", 300, 100, apex=(50, 8), inner=(50, 70))
def bilayer(p):
    span = 100*p.node.width/p.node.height
    bend = p.node.style_overrides.get("curvature", 32 if p.node.component.endswith("arc") else 0)
    half = (94-abs(bend))/2
    count = max(1, min(512, round(span/(half*.51))))
    pitch = span/count
    r = min(pitch*.415, half*.22)
    for i in range(count):
        x = (i+.5)*pitch
        t = 2*x/span-1
        mid = 50+bend*(t*t-.5)
        for side in (-1, 1):
            y = mid+side*(half-r)
            for sign in (-1, 1):
                dx = sign*r*.38
                p.path(f"M{x+dx:g} {y:g} L{x+dx:g} {mid+side*half*.53:g} "
                       f"l{dx*.72:g} {-side*half*.19:g} v{-side*half*.22:g}",
                       stroke="muted", sw=r*.28)
            p.oval(x, y, r, fill="~primary" if side < 0 else "~secondary", sw=r*.15,
                   data_part="lipid-head")


@component("nucleus", 150, 120, pore=(50, 5), nucleolus=(58, 54))
def nucleus(p):
    p.oval(50, 50, 47, 46, "~violet")
    p.oval(50, 50, 42, 41, "light", "violet", 1.8)
    p.path("M19 46q-4-17 17-15t-3 12q-20 9 0 20t6 17 M58 20q20-2 17 13t5 24q7 5-10 15",
           stroke="violet", sw=3.5, opacity=.62)
    for i in range(10):
        t = math.tau*i/10
        p.oval(50+44.6*math.sin(t), 50+43.6*math.cos(t), 3.2, fill="paper", stroke="line", sw=1.4)
    p.oval(58, 54, 15, 17, "~violet", "violet")
    p.oval(54, 48, 5, fill="paper", stroke="none", opacity=.48)


@component("mitochondrion", 155, 84, matrix=(48, 52))
def mitochondrion(p):
    p.path("M5 38C15 1 44 6 66 15C100 27 106 72 80 88C57 101 40 73 21 78Q-3 79 5 38Z","~accent")
    p.path("M12 41Q15 22 27 21Q32 21 25 45C21 57 30 58 33 45L39 22Q42 16 50 22"
           "L45 47Q44 60 52 51L59 26Q63 22 70 30L65 53Q62 69 71 63L80 40"
           "Q92 48 86 69Q77 89 60 77Q45 64 27 68Q5 73 12 41Z","~warm","line",2.2)


@component("vesicle", lumen=(50, 50), fusion=(50, 95))
@component("endosome", lumen=(50, 50), sorting=(78, 20))
def vesicle(p):
    p.oval(50, 50, 47, fill="~secondary")
    p.oval(50, 50, 41, fill="light", stroke="secondary")
    p.path("M16 37Q22 18 44 15", stroke="paper", sw=3)
    if p.node.component == "endosome":
        for x,y,r in ((34,41,11),(59,59,15),(66,30,6),(33,69,5)):
            p.oval(x,y,r,fill="~primary",sw=1.4)


@component("lnp", cargo=(46, 46), surface=(81, 17))
def lnp(p):
    p.oval(50,50,43,fill="~warm")
    p.oval(50,50,36,fill="paper",stroke="warm")
    for j in range(30):
        a = math.tau*j/30
        x,y = math.cos(a),math.sin(a)
        p.path(f"M{50+36*x:g} {50+36*y:g} l{7*x:g} {7*y:g}",sw=1.4)
        p.oval(50+43*x,50+43*y,3.6,fill="~warm" if j%4 else "~primary",sw=1)
    p.path("M25 41Q35 16 52 34T72 48Q61 63 44 48T29 58Q30 75 51 66T70 67",
           stroke="violet",sw=4,data_part="cargo")
    for x,y in ((42,24),(69,35),(44,58),(57,75),(25,51)):
        p.oval(x,y,2.8,fill="accent",stroke="none")


@component("blood_vessel", 200, 74, lumen=(90,50), inlet=(10,50))
def vessel(p):
    p.path("M11 9H89V91H11C-2 90-2 10 11 9Z","~accent")
    p.path("M9 25Q40 19 84 25M8 70H84",stroke="paper",sw=2,opacity=.56)
    p.oval(88,50,10,41,"~accent")
    p.oval(88,50,7,33,"accent")
    for x,y in ((18,45),(42,54),(66,40)):
        p.oval(x,y,9,13,"~accent",sw=1.2)
        p.oval(x,y,5,6,"accent","none")


@component("gpcr", 112, 146, ligand=(46, 12), g_protein=(75, 91), n_term=(5, 9))
def gpcr(p):
    p.path("M5 9Q18 6 10 33M10 67Q17 91 23 67M23 33Q29 9 36 33"
           "M36 67Q42 96 49 67M49 33Q55 6 62 33M62 67Q71 86 75 67"
           "M75 33Q82 17 88 33M88 67Q98 86 80 87T67 95",stroke="line",sw=3.8)
    for i in range(7):
        x=5+i*13
        p.box(x,29,10,42,5,"~violet" if i%2==0 else "~secondary",sw=1.6,data_part="tm-helix")
        for y in (37,45,53,61):
            p.path(f"M{x+2} {y}l6 -3",stroke="paper",sw=1.4,opacity=.68)


@component("rtk_dimer", 124, 186, ligand=(50, 7), kinase_l=(30, 79), kinase_r=(70, 79))
def rtk(p):
    for x,s in ((34,-1),(66,1)):
        p.path(f"M{x} 22V80q0 10 {s*17} 15",sw=4)
        p.box(x-5,32,10,34,4,"~primary")
        p.oval(x,22,12,14,"~primary")
        p.oval(x+s*11,12,10,8,"~primary")
        p.box(x-13,67,26,18,8,"~secondary")
        p.path(f"M{x-7} 76h14",stroke="paper",sw=2.4)
    p.oval(50,8,12,5,"~warm")


@component("ion_channel", 110, 98, pore=(50, 50), gate=(50, 72))
def channel(p):
    for mirror in ("","translate(100 0) scale(-1 1)"):
        p.path("M14 9Q6 27 19 39L14 75Q14 97 40 87L46 65L38 40Q46 3 29 8Z","~primary",
               transform=mirror or None)
        p.box(22 if not mirror else 67,28,11,46,5,"~secondary")
    for y in (10,34,59,87):
        p.oval(50,y,4.6,fill="~warm",sw=1.1)


@component("antibody_igg", 108, 120, fab_l=(9,8), fab_r=(91,8), fc=(50,94))
def antibody(p):
    for s in (-1,1):
        x=50+s*7
        p.path(f"M{x} 91V56L{50+s*34} 10",stroke="line",sw=13)
        p.path(f"M{x} 91V56L{50+s*34} 10",stroke="primary",sw=9)
        p.path(f"M{50+s*44} 18l{-s*16} 28",stroke="line",sw=10)
        p.path(f"M{50+s*44} 18l{-s*16} 28",stroke="warm",sw=6)
        p.path(f"M{50+s*34} 10l{-s*8} 14",stroke="secondary",sw=9)
    p.path("M48 60h4M48 67h4",sw=2)


@component("small_molecule", 74, 68, substituent=(90, 18))
def molecule(p):
    p.path("M14 35L43 18L72 35V69L43 86L14 69Z M72 35L89 21 M14 69L6 83",sw=4)
    p.oval(43,52,19,fill="none",sw=3.2)
    p.oval(89,18,8,fill="~accent")
    p.oval(7,85,5,fill="~secondary")


@component("protein_blob", 105, 82, pocket=(70, 31))
@component("enzyme", 105, 82, active_site=(70, 31))
def protein(p):
    p.path("M9 44C-1 25 21 6 37 16C43 0 70 4 74 18L58 32L72 48L88 32"
           "C105 52 94 70 82 73C80 96 56 98 45 86C22 99 1 77 9 44Z","~primary",sw=2.3)
    p.path("M18 37Q21 23 35 26M64 73Q48 62 36 73",stroke="paper",sw=4,opacity=.62)
    if p.node.component=="enzyme":
        p.path("M58 32L72 48L88 32",stroke="accent",sw=4.5)

@component("dna_helix", 178, 72, strand_a=(5,50), strand_b=(95,50))
def dna(p):
    for x in range(8,94,4):
        dy=34*math.sin(math.pi*(x-5)/30)
        p.path(f"M{x} {50+dy:g}V{50-dy:g}",stroke="muted",sw=1.4)
    for sign, color in ((1,"primary"),(-1,"violet")):
        for i in range(3):
            y=50+sign*(-1)**i*45
            x=5+30*i
            p.path(f"M{x} 50 C{x+8} {y} {x+22} {y} {x+30} 50",stroke=color,sw=5)


@component("mrna_strand", 220, 58, cap=(5,52), poly_a=(96,50))
def mrna(p):
    # Local coordinate system compensates for a wide strand.
    p.path("M5 52C15 52 13 19 26 27S37 87 49 72S56 21 66 31S72 50 80 50H97",
           stroke="violet",sw=3.5)
    for x,y in ((13,41),(18,29),(23,26),(28,29),(33,43),(38,62),(43,74),
                (48,73),(53,60),(58,37),(63,30),(68,34),(73,46)):
        p.path(f"M{x} {y}l1 -15",stroke="line" if x%2 else "primary",sw=1.5)
    p.oval(5,52,3.6,13,"~warm",sw=1.1,data_part="5-cap")
    for x in (81,86,91,96):
        p.oval(x,50,1.9,7,"~accent",sw=.7,data_part="poly-A")


@component("ribosome", 114, 88, exit=(56, 7), mrna=(10, 62))
def ribosome(p):
    p.path("M16 53C4 39 14 15 33 16Q49-6 67 13C93 8 99 46 81 55Q55 67 16 53Z","~secondary")
    p.path("M22 70C14 90 43 99 55 91Q85 99 85 70Q56 55 22 70Z","~primary")
    p.path("M5 67Q34 54 54 61T96 62",stroke="violet",sw=5)
    p.path("M34 31Q48 17 65 29",stroke="paper",sw=4,opacity=.62)


@component("plasmid_ring", origin=(50,10), insert=(90,50))
def plasmid(p):
    p.oval(50,50,39,fill="none",sw=9)
    p.oval(50,50,39,fill="none",stroke="light",sw=5)
    p.path("M50 11A39 39 0 0 1 89 50",stroke="accent",sw=12)
    p.path("M48 89A39 39 0 0 1 11 50",stroke="primary",sw=12)
    p.path("M80 49H98L89 64Z M2 51H20L11 36Z","line","none")


@component("syringe", 180, 62, tip=(99,50), plunger=(4,50))
def syringe(p):
    p.path("M72 50H99",sw=2)
    p.box(4,42,23,16,2,"light")
    p.box(2,23,5,54,2,"~secondary")
    p.box(68,39,12,22,2,"~secondary")
    p.box(22,23,48,54,3,"light")
    p.box(38,27,30,46,1,"~primary","none")
    p.box(33,26,5,48,1,"line")
    p.box(20,8,4,84,2,"~secondary")
    for i in range(9):
        p.path(f"M{29+i*4} 24v{10 if i%2 else 17}",sw=1)


@component("capsule_pill", 128, 56, seam=(50,50))
def capsule(p):
    p.box(2,6,96,88,44,"light")
    p.path("M50 6H23C-5 6-5 94 23 94H50Z","~accent")
    p.path("M13 30Q15 20 24 20H42M58 20H76",stroke="paper",sw=5,opacity=.82)


@component("microplate_96", 174, 120, well_A1=(9,12), well_H12=(91,88))
def plate(p):
    p.path("M3 11L10 3H97V97H3Z","light")
    for row in range(8):
        for col in range(12):
            x,y=9+col*7.45,12+row*10.85
            color=("~primary","~secondary","~violet","paper")[col//3]
            p.oval(x,y,2.94,4.25,color,sw=.72,data_well=chr(65+row)+str(col+1))


@component("microtube", 74, 130, cap=(50,12), pellet=(50,92))
def tube(p):
    p.path("M20 18H80V63L58 95Q50 100 42 95L20 63Z","light")
    p.path("M24 54Q42 58 76 54V63L55 93H45L24 63Z","~primary","none")
    p.box(12,7,76,12,4,"~secondary")
    p.path("M32 23V59L44 79",stroke="paper",sw=5)
    for y in (30,41,52,63):
        p.path(f"M65 {y}h14",sw=1.3)


@component("petri_dish", 130, 86, agar=(50,40))
def dish(p):
    p.path("M4 39V60C4 103 96 103 96 60V39Z","~secondary")
    p.oval(50,39,46,32,"light")
    p.oval(50,41,41,26,"~warm","muted",1.2)
    for x,y,r in ((23,34,4),(35,50,3),(63,26,4),(47,33,5),(74,46,6),(55,56,3)):
        p.oval(x,y,r,r*1.2,"paper","accent",1)


@component("mouse_schematic", 172, 90, nose=(96,67), flank=(50,44))
def mouse(p):
    p.path("M32 66C8 90 0 64 9 44S28 28 16 12",stroke="accent",sw=2)
    p.oval(79,36,7,13,"~accent")
    p.path("M27 62C17 25 47 6 63 28Q84 29 95 67Q89 78 73 74Q44 90 27 62Z","light")
    p.path("M39 54Q46 75 35 78L48 81M67 64L71 81H79",sw=2.4)
    p.oval(70,38,8,14,"~accent")
    p.oval(70,38,4,8,"paper","none",opacity=.5)
    p.oval(83,54,1.9,3.4,"ink","none")
    p.oval(95,67,2.4,3.8,"accent","none")
    p.path("M89 66L78 61M89 69L78 70",sw=.9)


@component("timeline_milestone", 94, 54, point=(50,50))
def milestone(p):
    p.path("M2 50H98",sw=3)
    p.oval(50,50,17,30,"paper")
    p.oval(50,50,11,19,"~primary","none")


@component("badge", 42, 42, baseline=(50,71))
@component("label_box", 110, 40, baseline=(50,71))
def label(p):
    width=100*p.node.width/p.node.height
    badge=p.node.component=="badge"
    style=p.node.style_overrides
    radius = (style["radius"]*100/p.node.height if "radius" in style else (49 if badge else 19))
    p.box(1,1,width-2,98,radius,
          style.get("fill","~warm" if badge else "light"),
          style.get("stroke","line" if badge else "none"),2)


@component("tumor_cell", 132, 122, antigen=(50, 3), core=(46, 54))
def tumor_cell(p):
    p.path("M13 36Q7 17 29 17Q40 3 57 12Q80 4 85 31Q100 50 85 66Q82 91 59 87"
           "Q44 97 29 83Q5 82 14 61Q1 47 13 36Z", "~accent")
    p.path("M20 38Q22 22 38 21M71 76Q80 68 79 57",stroke="paper",sw=3,opacity=.65)
    p.path("M26 55C16 33 45 19 56 38C78 41 67 73 46 72Q27 76 26 55Z","~violet")
    p.oval(43,47,7,fill="violet",stroke="none")
    for x,y in ((72,35),(23,65),(66,76),(56,26),(73,50)):
        p.oval(x,y,3,fill="~warm",sw=1)
    for angle in range(0,360,45):
        p.path("M50 14V7L45 3M50 7L55 3",sw=2.5,transform=f"rotate({angle} 50 50)")


@component("t_cell", 108, 108, tcr=(95, 50), synapse=(93, 62))
def t_cell(p):
    p.oval(46,50,43,fill="~primary")
    p.path("M13 50Q14 24 40 17Q62 12 70 34Q78 51 62 62Q54 84 31 76Q15 68 13 50Z","~secondary")
    p.path("M25 40Q31 29 41 30M34 56Q44 50 51 58",stroke="paper",sw=3,opacity=.5)
    for x,y in ((71,65),(62,77),(77,53),(72,42),(53,82)):
        p.oval(x,y,3.3,fill="~violet",sw=1)
    for angle in (-31,0,31):
        p.path("M84 50H92L96 46M92 50L96 54",sw=3,transform=f"rotate({angle} 46 50)")


@component("macrophage", 145, 114, cup=(86,30), phagosome=(67,55))
def macrophage(p):
    p.path("M8 50C18 33 0 28 7 23Q10 20 24 29Q37 4 49 14Q62 25 75 9"
           "Q85 2 78 23C59 47 91 42 94 24Q99 27 95 45Q91 58 94 72Q85 68 78 72"
           "Q76 91 55 85Q45 100 34 86Q30 75 13 88Q5 88 12 71Q0 66 8 50Z","~primary")
    p.path("M24 42C43 21 66 50 49 54C37 51 35 57 40 67Q39 82 24 70Q13 57 24 42Z","~violet")
    for x,y,r in ((68,55,11),(55,70,6),(35,31,4),(16,40,4),(76,71,3)):
        p.oval(x,y,r,fill="~warm",sw=1.2)
        p.oval(x-1,y-1,r*.5,fill="paper",stroke="none",opacity=.6)


@component("adc_conjugate", 119, 124, fab_l=(9,8), fab_r=(91,8), payload=(76,85))
def adc(p):
    antibody(p)
    for x,y,s in ((33,41,-1),(67,41,1),(43,78,-1),(57,78,1)):
        p.path(f"M{x} {y}l{s*7} 7l{s*5} -3l{s*6} 4",stroke="line",sw=2.2,data_part="linker")
        p.path(f"M{x+18*s} {y+3}l5 3v6l-5 3l-5 -3v-6Z","~accent",sw=1.4,data_part="payload")


@component("lysosome", 106, 106, lumen=(50,50), release=(89,70))
def lysosome(p):
    p.oval(50,50,46,fill="~violet")
    p.oval(50,50,40,fill="light",stroke="violet")
    for i,(x,y) in enumerate(((37,28),(62,32),(27,54),(50,50),(70,57),(45,72))):
        p.path(f"M{x} {y}l7 -5a9 9 0 1 1 -9 -4Z","~accent" if i%2 else "~warm",sw=1.1)
    for x,y in ((22,41),(65,72),(44,40),(34,68),(75,42)):
        p.oval(x,y,2,fill="violet",stroke="none")


@component("golgi", 150, 104, cis=(50,19), trans=(50,85))
def golgi(p):
    for i in range(5):
        y=8+i*14
        x=12+i*2
        p.path(f"M{x} {y}Q50 {y+24} {100-x} {y}q10 -2 3 9Q50 {y+36} {x-3} {y+9}q-7 -11 3 -9Z",
               "~primary" if i<3 else "~secondary",sw=1.4)
    for x,y,r in ((7,35,4),(10,58,5),(85,69,5),(94,44,3),(72,90,5),(22,88,4)):
        p.oval(x,y,r,r*1.25,"~primary",sw=1.2)


@component("er_network", 154, 116, lumen=(57,47), export=(90,62))
def er(p):
    paths=("M11 24Q32 5 52 24T90 18","M10 51Q31 31 52 50T89 45",
           "M12 78Q32 59 52 78T88 73","M26 17L29 43M68 31L65 57M39 44L43 71M81 54L79 79")
    for color,sw in (("line",14),("secondary",11),("light",5)):
        for d in paths:
            p.path(d,stroke=color,sw=sw)
    for x,y in ((19,10),(38,9),(52,15),(46,36),(73,21),(57,87),(24,61),(11,89)):
        p.oval(x,y,2.4,3.2,"~violet",sw=1)


@component("chromatogram_hplc", 158, 100, peak=(59,9), baseline=(80,86))
def chromatogram(p):
    p.path("M9 8V87H96",sw=2.3)
    for y in (24,46,68):
        p.path(f"M10 {y}H94",stroke="muted",sw=.75,opacity=.4,stroke_dasharray="3 3")
    for x in range(25,96,17):
        p.path(f"M{x} 88v4",sw=1.4)
    peaks="M11 83H19C26 82 23 54 28 54S32 82 38 82H49C56 82 54 10 59 10S62 82 70 82C76 82 75 39 79 39S83 82 93 82"
    p.path(peaks+"V85H11Z","~primary","none",opacity=.7)
    p.path(peaks,stroke="line",sw=2)
    p.oval(59,10,2.6,4,"accent","none")
