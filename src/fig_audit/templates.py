"""Parameterized conceptual diagrams. No experimental values are inferred."""
import re

from .composer import write_scene
from .scene import SceneSpec, NodeSpec, EdgeSpec, measure, text
from .themes import THEMES

TEMPLATES = {
    "drug_mechanism_pathway": (
        "Receptor signaling|受体信号通路",
        ["Ligand|配体","GPCR|受体","Kinase cascade|激酶级联","Nuclear response|核内响应"],
        ["small_molecule","gpcr","enzyme","nucleus"]),
    "lnp_mrna_delivery": (
        "Lipid nanoparticle delivery|脂质纳米颗粒递送",
        ["LNP · mRNA|脂质纳米颗粒","Endocytosis|内吞","Endosomal escape|内体逃逸",
         "Translation|核糖体翻译","Protein expression|蛋白表达"],
        ["lnp","endosome","mrna_strand","ribosome","protein_blob"]),
    "adc_mechanism": (
        "Antibody–drug conjugate|抗体偶联药物",
        ["ADC|抗体偶联药物","Tumor receptor|肿瘤细胞受体","Internalization|内化",
         "Lysosomal cleavage|溶酶体裂解","Payload release|载荷释放"],
        ["adc_conjugate","tumor_cell","endosome","lysosome","small_molecule"]),
    "animal_dosing_timeline": (
        "In vivo study timeline|体内研究时间线",
        ["Acclimation|适应期","Induction|模型诱导","Dosing schedule|给药安排",
         "PK/PD sampling|药代与药效采样","Endpoints|终点评估"],
        ["mouse_schematic","capsule_pill","syringe","microtube","chromatogram_hplc"]),
    "wetlab_assay_workflow": (
        "Assay workflow|实验流程",
        ["96-well seeding|孔板接种","Drug treatment|药物处理","Incubation|孵育",
         "Assay readout|检测读数","HPLC trace|色谱示意"],
        ["microplate_96","capsule_pill","petri_dish","microplate_96","chromatogram_hplc"])
}
SIZES = {"small_molecule":(90,84),"gpcr":(112,162),"rtk_dimer":(110,167),"enzyme":(122,101),
         "nucleus":(158,124),"lnp":(132,132),"endosome":(118,118),"mrna_strand":(155,55),
         "ribosome":(138,108),"protein_blob":(118,96),"adc_conjugate":(125,135),
         "tumor_cell":(144,132),"lysosome":(119,119),"mouse_schematic":(149,85),
         "capsule_pill":(112,52),"syringe":(153,53),"microtube":(65,123),
         "chromatogram_hplc":(149,98),"microplate_96":(144,98),"petri_dish":(134,95)}


def _local(value, lang):
    if isinstance(value,dict):
        value = value.get("en","")+"|"+value.get("zh","")
    en,_,zh = text(value).partition("|")
    if lang=="zh":
        return zh or en
    if lang=="en":
        return en or zh
    return "\n".join(s for s in (en,zh) if s)


def _fit(value, width, height, size):
    """Wrap at words or codepoints, then reduce size to fit all lines."""
    for font in range(size,6,-1):
        output = []
        for line in value.split("\n"):
            current = ""
            for token in re.findall(r"[A-Za-z0-9./-]+|[_^]\{[^{}]+\}|.",line):
                parts = [token] if measure(token,"",font)[0]<=width else list(token)
                for part in parts:
                    if current and measure(current+part,"",font)[0]>width:
                        output.append(current.rstrip())
                        current = ""
                    current += part if current else part.lstrip()
            output.append(current.rstrip())
        label = "\n".join(output)
        w,h = measure(label,"",font)
        if w<=width and h<=height:
            return label,font
    raise ValueError("Label too long for this template. Shorten the text.")


def build_template(name, params=None, theme=None):
    if name not in TEMPLATES:
        raise ValueError("Unknown template: "+name)
    p = {} if params is None else params
    if not isinstance(p,dict):
        raise ValueError("Template parameters must be an object")
    title,steps,icons = TEMPLATES[name]
    steps,icons = list(steps),list(icons)
    theme = theme or p.get("theme","biopastel")
    if theme not in THEMES:
        raise ValueError("Unknown theme")
    c = THEMES[theme]
    lang = p.get("language","bilingual" if p.get("bilingual") else "en")
    if lang not in ("en","zh","bilingual"):
        raise ValueError("Expected en, zh or bilingual")
    title = _local(p.get("title",title),lang)
    if name=="drug_mechanism_pathway":
        kind = p.get("receptor",p.get("target_name","GPCR"))
        if "rtk" in str(kind).lower():
            icons[1]="rtk_dimer"
            steps[1]="RTK dimer|受体酪氨酸激酶"
        if p.get("inhibitor"):
            steps[0]="Inhibitor|抑制剂"
    drug_pos = {"animal_dosing_timeline":2,"wetlab_assay_workflow":1}.get(name,0)
    steps[drug_pos]=p.get("drug_name",steps[drug_pos])
    target_pos = {"lnp_mrna_delivery":4,"animal_dosing_timeline":4,"wetlab_assay_workflow":4}.get(name,1)
    steps[target_pos]=p.get("target_name",steps[target_pos])
    overrides = p.get("steps",[])
    if not isinstance(overrides,list) or len(overrides)>len(steps):
        raise ValueError("steps must be a list with at most one label per slot")
    steps[:len(overrides)] = overrides
    nodes,edges = [],[]
    count = len(steps)
    spacing = 1000/count
    centers = [40+(i+.5)*spacing for i in range(count)]
    timeline = name=="animal_dosing_timeline"
    assay = name=="wetlab_assay_workflow"
    drug = name=="drug_mechanism_pathway"
    compact = timeline and p.get("compact", False)
    y = 118 if compact else (214 if timeline else 238)

    def glyph(key,kind,x,cy,w,h,layer="molecules",rotation=0,**style):
        nodes.append(NodeSpec(key,kind,x-w/2,cy-h/2,w,h,rotation=rotation,layer=layer,style_overrides=style))

    def box(key,x,cy,w,h,value="",font=21,fill="none",ink=None,layer="annotations",radius=14):
        value,font = _fit(value,w-8,h-4,font)
        nodes.append(NodeSpec(key,"label_box",x-w/2,cy-h/2,w,h,label=value,layer=layer,
                              style_overrides=dict(fill=fill,ink=ink or c["ink"],font_size=font,radius=radius)))

    if compact:
        box("heading",540,23,1040,44,title,28)
        box("field",540,133,1040,174,fill=c["light"],layer="background",radius=24)
    else:
        box("heading",540,55,1040,102,title,36)
        box("field",540,240,1040,246,fill=c["light"],layer="background",radius=27)
    if drug:
        glyph("bilayer","phospholipid_bilayer",centers[1],y,236,58,"compartments",-90)
    elif name=="lnp_mrna_delivery":
        glyph("uptake-boundary","cell_membrane_arc",240,y,227,50,"compartments",-90,curvature=23)
    elif name=="adc_mechanism":
        glyph("target-boundary","cell_membrane_arc",440,y,228,47,"compartments",-90,curvature=-26)

    if timeline:
        box("axis",540,202 if compact else 319,spacing*(count-1)+40,6,fill=c["line"],layer="compartments",radius=3)
    for i,(x,kind,step) in enumerate(zip(centers,icons,steps)):
        key = f"step-{i+1}"
        angle = -90 if kind in ("gpcr","rtk_dimer") else (-22 if kind in ("syringe","capsule_pill") else 0)
        w,h = SIZES[kind]
        style = {}
        if assay and i==3:
            style=dict(primary=c["warm"],secondary=c["accent"],violet=c["primary"])
        if assay:
            box(f"tile-{i}",x,y,172,180,fill=c["paper"],layer="compartments",radius=18)
        glyph(key,kind,x,y,w,h,rotation=angle,**style)
        if timeline:
            glyph(f"tick-{i}","timeline_milestone",x,202 if compact else 319,73,42,"compartments")
        else:
            box(f"order-{i}",x,145,50,34,f"{i+1:02d}",18,fill=c["paper"],ink=c["muted"])
        box(f"caption-{i}",x,268 if compact else 428,spacing-8,88 if compact else 114,_local(step,lang),20 if compact else 26)
        if i and not timeline:
            a,b = f"step-{i}:right",key+":left"
            if drug and i==1:
                b=key+":top"
            if drug and i==2:
                a="step-2:bottom"
            mode = "activation"
            if drug and i==1 and p.get("inhibitor"):
                mode="inhibition"
            elif (name=="lnp_mrna_delivery" and i in (1,2)) or (name=="adc_mechanism" and i in (2,4)):
                mode="translocation"
            elif name=="adc_mechanism" and i==1:
                mode="binding"
            elif drug and i==3:
                mode="catalysis"
            edges.append(EdgeSpec(a,b,mode,id=f"link-{i}"))
    if drug:
        nodes.append(NodeSpec("phosphorylation","badge",centers[2]+33,y-65,38,38,label="P",style_overrides={"font_size":20}))
    if name=="adc_mechanism":
        for i,(dx,dy) in enumerate(((-41,45),(46,-43))):
            glyph(f"release-{i}","small_molecule",centers[-1]+dx,y+dy,33,32,rotation=25)
            nodes[-1].attached_to = "step-5"
    return SceneSpec(width=1080,height=316 if compact else 494,title=title,theme=theme,nodes=nodes,edges=edges)


def render_template(name, out, params=None, theme=None, manifest_path=None):
    return write_scene(build_template(name,params,theme),out,manifest_path)
