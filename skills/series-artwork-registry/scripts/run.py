"""Preserve scientific SVG content while applying a role-specific series specification."""
import sys
sys.dont_write_bytecode=True
import re,copy,hashlib,math,base64,io,collections
from pathlib import Path
from xml.etree import ElementTree as E
from caseio import main,child,require,read_json,dump,sha,write_csv,write_text
from vector import internal,export_svg
from pixelproof import screen
from slots import bind,audit_uses
SVG="http://www.w3.org/2000/svg"
XL="http://www.w3.org/1999/xlink"
E.register_namespace("",SVG);E.register_namespace("xlink",XL)
EXAMPLE={"styles":{"sample":{"fill":"#20786b","stroke":"#13394e","stroke-width":"2"},"caption":{"fill":"#13394e","font-family":"Arial","font-size":"18"}},
 "assets":{},"preview":True,"figures":[{"id":"panel-1","source":"input.svg","mapping":{"plate":"sample","label":"caption"},"expected":{"sample":1,"caption":1},"preserve_text":["5 mV"]}]}
FIELDS={"fill","stroke","stroke-width","stroke-dasharray","stroke-linecap","stroke-linejoin","font-size","font-weight","font-family","font-style","letter-spacing","color"}
def tag(v):return "{"+SVG+"}"+v
def loc(s):return s.split("}")[-1]
def named(s):
    require(isinstance(s,str) and re.fullmatch(r"[A-Za-z][\w.-]{0,95}",s),"use a short figure or object identifier")
    return s
def finite(a):
    x=float(a);require(math.isfinite(x) and abs(x)<=1000000,"invalid position")
    return x
def measure(v):
    n=finite(v);require(n>0,"positive length required");return n
def attrs(**kw):return {k:str(v) for k,v in kw.items()}

def read_style(s):
    parts={}
    for item in s.split(";"):
        if not item.strip():continue
        k,sep,v=item.partition(":")
        k=k.strip().lower();v=v.strip()
        require(sep and k and v and k not in parts,"resolve duplicate or unsupported inline CSS first")
        parts[k]=v
    return parts

def validated(values):
    require(isinstance(values,dict) and set(values)<=FIELDS and values,"unknown or empty style properties")
    out={}
    for k,val in values.items():
        v=str(val).strip()
        require(v and not re.search(r"[{};<>\\\n\r]|url\s*\(|!important|@import",v,re.I),"only literal visual attributes are supported")
        if k in ("fill","stroke","color"):
            require(re.fullmatch(r"#[a-fA-F0-9]{6}|#[a-fA-F0-9]{3}|none|currentColor|black|white",v),"specify a reviewed hex color")
        if k in ("font-size","stroke-width"):
            require(re.fullmatch(r"(?:\d+(?:\.\d+)?|\.\d+)(?:px|pt)?",v) and float(v.removesuffix("px").removesuffix("pt"))>0,"positive sizes only")
        out[k]=v
    return out

def apply_style(node,values):
    require(loc(node.tag) in ("rect","circle","ellipse","path","polyline","polygon","line","text","tspan","g","use"),"map the actual drawable element")
    rules=read_style(node.get("style",""))
    before={}
    for k,v in sorted(values.items()):
        before[k]=rules.get(k,node.get(k))
        if k in rules:rules[k]=v
        node.set(k,v)
    if rules:node.set("style",";".join(k+":"+v for k,v in rules.items()))
    return before

def lookup(root):
    names={}
    for n in root.iter():
        key=n.get("id")
        if key is None:continue
        require(key and key not in names,"missing or duplicate object ID")
        names[key]=n
    return names

def safe_svg(data):
    root=internal(data)
    require(not any(loc(x.tag) in ("animate","animateTransform","animateMotion","set") for x in root.iter()),"freeze animated artwork before use")
    lookup(root)
    return root

def check_links(root):
    names=lookup(root)
    for n in root.iter():
        for k,v in n.attrib.items():
            if loc(k)=="href" and v.startswith("#"):require(v[1:] in names,"missing referenced element "+v)
            for t in re.findall(r"url\(\s*['\"]?#([^\s)'\";]+)",v):
                require(t in names,"missing internal definition "+t)

def picture(root,path):
    p=child(root,path);raw=p.read_bytes()
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):mime="image/png"
    elif raw.startswith(b"\xff\xd8\xff"):mime="image/jpeg"
    else:raise ValueError("image asset must be a PNG or JPEG")
    try:
        from PIL import Image
        with Image.open(io.BytesIO(raw)) as im:
            im.verify()
        with Image.open(io.BytesIO(raw)) as im:
            require(im.getexif().get(274,1)==1,"normalize supplied image orientation")
            require(getattr(im,"n_frames",1)==1,"use one static image per asset")
            im.load()
    except ImportError:pass
    return "data:"+mime+";base64,"+base64.b64encode(raw).decode("ascii"),sha(p)

def embed_approved(root,source,aliases,assets,job):
    data=child(root,source).read_bytes()
    require(b"<!DOCTYPE" not in data.upper() and b"<!ENTITY" not in data.upper(),"unsupported declarations")
    doc=E.fromstring(data)
    embedded=bind(root,doc,job,assets,place_icon,lookup,tag,read_style)
    for n in doc.iter(tag("image")):
        links=[k for k in n.attrib if loc(k)=="href"]
        require(len(links)==1,"one image source required")
        k=links[0];uri=n.get(k)
        if uri.startswith("data:"):continue
        name=aliases.get(uri)
        require(name in assets,"external image requires explicit mapping: "+uri)
        content,digest=picture(root,assets[name]);n.set(k,content)
        embedded.append({"object":n.get("id"),"original":uri,"asset":name,"sha256":digest})
    return safe_svg(E.tostring(doc,encoding="utf-8")),embedded

def place_icon(root,parent,name,asset,x,y,w,h):
    f=child(root,asset)
    if f.suffix.lower()==".svg":
        icon=safe_svg(f.read_bytes());check_links(icon)
        require(icon.get("viewBox") and not any(loc(n.tag)=="style" for n in icon.iter()),"provide SVG icon with a viewBox and inline styles")
        mapping={k:name+"--"+str(j) for j,k in enumerate(lookup(icon))}
        for n in icon.iter():
            for k,v in list(n.attrib.items()):
                if k=="id":v=mapping[v]
                elif loc(k)=="href" and v.startswith("#"):v="#"+mapping[v[1:]]
                else:v=re.sub(r"url\(\s*['\"]?#([^\s)'\";]+)['\"]?\s*\)",lambda q:"url(#"+mapping[q[1]]+")",v)
                n.set(k,v)
        icon.attrib.update(attrs(x=x,y=y,width=w,height=h,preserveAspectRatio="xMidYMid meet"))
        parent.append(icon)
    else:
        uri,_=picture(root,asset)
        attrs0=attrs(x=x,y=y,width=w,height=h,preserveAspectRatio="xMidYMid meet")
        attrs0["{"+XL+"}href"]=uri
        E.SubElement(parent,tag("image"),attrs0)
    return sha(f)

def compose(root,job,assets):
    w,h=map(measure,job["canvas"]);require(max(w,h)<=12000 and w*h<=32000000,"reduce canvas")
    doc=E.Element(tag("svg"),attrs(width=w,height=h,viewBox=f"0 0 {w} {h}"))
    if job.get("background"):
        E.SubElement(doc,tag("rect"),attrs(width=w,height=h,fill=validated({"fill":job["background"]})["fill"]))
    roles={};events=[];nodes=job["nodes"]
    require(nodes and len({n["id"] for n in nodes})==len(nodes),"supply distinct node IDs")
    ids={n["id"] for n in nodes}
    for edge in job.get("edges",[]):
        key=named(edge["id"]);require(edge["from"] in ids and edge["to"] in ids,"edge refers to unknown stage")
        pts=edge["points"];require(len(pts)>=2,"supply original bend points")
        for xx,yy in pts:require(0<=finite(xx)<=w and 0<=finite(yy)<=h,"edge outside figure")
        E.SubElement(doc,tag("polyline"),{"id":key,"fill":"none","points":" ".join(f"{a},{b}" for a,b in pts),"data-from":edge["from"],"data-to":edge["to"]})
        roles[key]=edge["role"]
        if edge.get("arrow"):
            (u,v),(a,b)=pts[-2:];theta=math.atan2(b-v,a-u)
            tip=measure(edge.get("tip",9))
            require(math.hypot(b-v,a-u)>tip,"arrow longer than final segment")
            triangle=[(a,b)]+[(a-tip*math.cos(theta+s),b-tip*math.sin(theta+s)) for s in (-.49,.49)]
            require(all(0<=x<=w and 0<=y<=h for x,y in triangle),"arrowhead outside figure")
            E.SubElement(doc,tag("polygon"),{"id":key+"-tip","points":" ".join(f"{x},{y}" for x,y in triangle)})
            roles[key+"-tip"]=edge["arrow"]
    for n in nodes:
        key=named(n["id"]);kind=n["kind"]
        require(n.get("basis"),"record evidence for node "+key)
        if kind=="text":
            x,y=map(finite,n["at"])
            require(0<=x<=w and 0<=y<=h and isinstance(n["text"],str) and n["text"].strip(),"bad label coordinates or text")
            anchor=n.get("anchor","middle");require(anchor in ("start","middle","end"),"invalid text alignment")
            E.SubElement(doc,tag("text"),{"id":key,"x":str(x),"y":str(y),"text-anchor":anchor}).text=n["text"]
        else:
            x,y,a,b=map(finite,n["box"]);require(x>=0 and y>=0 and a>0 and b>0 and x+a<=w and y+b<=h,"node outside canvas")
            if kind=="icon":
                ref=n["asset"];require(ref in assets,"missing icon "+ref)
                obj=E.SubElement(doc,tag("g"),{"id":key})
                digest=place_icon(root,obj,key,assets[ref],x,y,a,b)
                events.append({"object":key,"asset":ref,"sha256":digest,"basis":n["basis"]})
            elif kind=="rect":
                E.SubElement(doc,tag("rect"),attrs(id=key,x=x,y=y,width=a,height=b,rx=finite(n.get("radius",0))))
            elif kind=="ellipse":
                E.SubElement(doc,tag("ellipse"),attrs(id=key,cx=x+a/2,cy=y+b/2,rx=a/2,ry=b/2))
            else:raise ValueError("unsupported node type")
        if n.get("role"):roles[key]=n["role"]
        else:require(kind=="icon","map the visual style for "+key)
    return doc,events,roles

def invariant(doc,editable):
    shape=[]
    for n in doc.iter():
        attrs0=dict(n.attrib);keys=editable.get(n.get("id"),{})
        if keys:
            rules=read_style(attrs0.pop("style",""))
            for k in keys:
                attrs0.pop(k,None);rules.pop(k,None)
            if rules:attrs0["style"]=sorted(rules.items())
        shape.append((n.tag,sorted(attrs0.items()),n.text or "",n.tail or "",len(n)))
    return hashlib.sha256(dump(shape).encode("utf8")).hexdigest()

def process(root,job,styles,assets,preview,out):
    identifier=named(job["id"]);notes=[];init=None
    if job.get("source"):
        init=sha(child(root,job["source"]))
        doc,events=embed_approved(root,job["source"],job.get("images",{}),assets,job)
        roles=job.get("mapping",{})
    else:
        require(not job.get('bindings'),'bindings require an existing SVG source')
        doc,events,roles=compose(root,job,assets)
    require(roles or events,"empty mapping")
    if any(loc(n.tag)=="style" for n in doc.iter()):notes.append("inspect stylesheet cascade before accepting style changes")
    names=lookup(doc);check_links(doc)
    require(all(k in names and v in styles for k,v in roles.items()),"missing role definition or target ID")
    counts=dict(collections.Counter(roles.values()))
    for role,amount in job.get("expected",{}).items():
        require(counts.get(role,0)==amount,"role count differs: "+role)
    allowed={k:styles[v] for k,v in roles.items()}
    locked=invariant(doc,allowed)
    labels=["".join(n.itertext()) for n in doc.iter(tag("text"))]
    for v in job.get("preserve_text",[]):require(v in labels,"missing protected text: "+v)
    actions=[]
    for key,role in roles.items():
        node=names[key];desired=allowed[key]
        previous=apply_style(node,desired)
        if loc(node.tag) in ("g","use"):notes.append("review inherited properties of "+key)
        if any(node.get(k) in ("0","none","hidden") for k in ("opacity","display","visibility")):notes.append("hidden target "+key)
        actions.append(dict(id=key,role=role,old=previous,applied=desired,changed=previous!=desired))
    data=E.tostring(doc,encoding="utf-8",xml_declaration=True)
    again=safe_svg(data);check_links(again)
    require(invariant(again,allowed)==locked,"text, geometry, structure or non-target content changed")
    rerun=lookup(again);uses=audit_uses(job,events,again)
    for k,desired in allowed.items():
        node=rerun[k];attr=read_style(node.get("style",""))
        require(all(node.get(p)==v and attr.get(p,v)==v for p,v in desired.items()),"style not applied to artwork")
    output=out/(identifier+".svg")
    with output.open("xb") as f:f.write(data)
    require(invariant(safe_svg(output.read_bytes()),allowed)==locked,"saved SVG differs")
    raster=None
    if preview:
        try:raster=export_svg(output,"png")
        except (OSError,ValueError) as e:notes.append(str(e))
    witness=screen(output,raster,job,notes)
    return {"id":identifier,"witnesses":witness,"source_sha256":init,"file":output.name,"sha256":sha(output),"preview":raster,
            "preserved":labels,"locked_sha256":locked,"actions":actions,"roles":counts,"assets":events,
            "changed_objects":sum(int(x["changed"]) for x in actions)+sum("slot_kind" in e for e in events),
            "asset_counts":uses,"review":notes}

def run(root,cfg,out):
    styles={k:validated(v) for k,v in cfg["styles"].items()};assets=cfg.get("assets",{})
    figs=cfg["figures"];require(isinstance(figs,list) and figs,"select one or more figures")
    require(len({named(a["id"]).casefold() for a in figs})==len(figs),"duplicate figure names")
    reports=[];warnings=[];finished=0
    for job in figs:
        try:
            if job.get("patches") is not None:
                require(not job.get("bindings"),"SVG slot bindings cannot be applied to a bitmap")
                from palette import remap
                result=remap(root,job,styles,out)
            else:result=process(root,job,styles,assets,cfg.get("preview",True),out)
            finished+=1
            for note in result["review"]:warnings.append(job["id"]+" | "+note)
        except (KeyError,ValueError,OSError,E.ParseError,TypeError,ArithmeticError) as e:
            result={"id":job["id"],"held":str(e)[:230]}
            warnings.append(job["id"]+" | "+result["held"])
        reports.append(result)
    write_text(out/"series_review.json",dump(reports))
    write_text(out/"series_spec.json",dump({"styles":styles,"assets":assets,"figures":figs,"preview":cfg.get("preview",True)}))
    links=[{"figure":r["id"],"object":x["object"],"asset":x["asset"],"sha256":x["sha256"]} for r in reports for x in r.get("assets",[])]
    write_csv(out/"asset_map.csv",links,["figure","object","asset","sha256"])
    return {"status":"partial" if finished<len(figs) else "needs_review" if warnings else "ok","warnings":warnings,
            "completed":finished,"requested":len(figs),"asset_uses":len(links),"changed_objects":sum(r.get("changed_objects",0) for r in reports)}
if __name__=="__main__":
    main(run,EXAMPLE,"Apply approved styles and asset assignments to a scientific figure series")
