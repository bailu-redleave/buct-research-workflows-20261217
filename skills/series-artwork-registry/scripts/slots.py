"""Replace only explicitly authorised SVG placeholders and prove the untouched context."""
import sys
sys.dont_write_bytecode=True
import hashlib,re,math,copy
from xml.etree import ElementTree as E
from collections import Counter
from caseio import require,dump,sha,child

def local(tag):return tag.split("}")[-1]
def fingerprint(item):return hashlib.sha256(dump(item).encode("utf-8")).hexdigest()
def scene(doc,ids):
    def walk(node):
        if node.get("id") in ids:
            return ["slot",node.get("id"),node.tail or ""]
        return [node.tag,sorted(node.attrib.items()),node.text or "",node.tail or "",[walk(x) for x in node]]
    return fingerprint(walk(doc))
def scalar(x):
    require(not isinstance(x,bool) and x is not None,"supply a numeric length in local drawing units")
    value=str(x).strip()
    if value.endswith("px"):value=value[:-2]
    y=float(value);require(math.isfinite(y) and abs(y)<1e6,"invalid local coordinate")
    return y
def bounds(n,b):
    kind=local(n.tag)
    def get(k,default=None):return scalar(n.get(k,default))
    if kind=="g":
        box=b.get("box")
        require(isinstance(box,list) and len(box)==4,"supply a measured local box for the approved group")
        values=list(map(scalar,box))
    else:
        if kind in ("rect","image"):values=[get("x",0),get("y",0),get("width"),get("height")]
        elif kind in ("circle","ellipse"):
            rx,ry=(get("r"),get("r")) if kind=="circle" else (get("rx"),get("ry"))
            values=[get("cx",0)-rx,get("cy",0)-ry,2*rx,2*ry]
        else:raise ValueError("bind one rect, image, circle, ellipse or dedicated group")
        if "box" in b:require(values==list(map(scalar,b["box"])),"slot size or position differs from source")
    require(min(values[2:])>0,"slot has no area")
    return values
def linked(node):
    for k,v in node.attrib.items():
        if local(k)=="href" and v.startswith("#"):yield v[1:]
        yield from re.findall(r"url\(\s*['\"]?#([^\s)'\";]+)",v)
    if local(node.tag)=="style":yield from re.findall(r"url\(\s*['\"]?#([^\s)'\";]+)",node.text or "")
def bind(root,doc,job,assets,place,lookup,tag,read_style):
    requests=job.get("bindings",[])
    if not requests:return []
    require(isinstance(requests,list),"bindings must be a list")
    nodes=lookup(doc);owners={c:p for p in doc.iter() for c in p}
    ids=[b["id"] for b in requests]
    require(len(set(ids))==len(ids) and all(k in nodes for k in ids),"select each existing slot once")
    selected=set(ids);guard=scene(doc,selected);work=[];reserved=set(nodes)
    for b in requests:
        k=b["id"];name=b["asset"];reason=b.get("basis")
        require(isinstance(reason,str) and reason.strip() and name in assets,"slot needs an approved asset and reason")
        old=nodes[k];kind=local(old.tag)
        require(old in owners and b.get("kind",kind)==kind,"source slot type changed")
        ancestors=[];parent=owners[old]
        while parent is not None:
            ancestors.append(parent);parent=owners.get(parent)
        require(all(local(q.tag) in ("svg","g","a","switch") for q in ancestors),"bind a visible instance, not its definition")
        require(not any(q.get("id") in selected for q in ancestors),"do not bind a nested slot twice")
        inner={q for q in old.iter()};inner_ids={q.get("id") for q in inner if q.get("id")}
        require(not inner_ids.intersection(job.get("mapping",{})),"style the asset first, do not restyle its replaced slot")
        require(not any(local(q.tag) in {"text","tspan","textPath","style","script","foreignObject","animate","set"} for q in inner),"split scientific text or active content from the placeholder")
        require(not any(inner_ids.intersection(linked(q)) for q in doc.iter() if q not in inner),"another object references this slot or a removed child")
        for q in [old]+ancestors:
            style=read_style(q.get("style",""))
            for key,hidden in [("display",{"none"}),("visibility",{"hidden","collapse"}),("opacity",{"0","0.0","0%"})]:
                require(style.get(key,q.get(key)) not in hidden,"hidden slot or ancestor "+k)
        box=bounds(old,b)
        attrs={a:v for a,v in old.attrib.items() if a in {"id","transform","opacity","visibility","clip-path","mask","filter","display","role","class"} or a.startswith(("aria-","data-"))}
        style=read_style(old.get("style",""))
        require(not set(style).intersection({"x","y","cx","cy","r","rx","ry","height","width","transform-origin","transform-box"}),"resolve computed slot geometry before replacing")
        keep={a:v for a,v in style.items() if a in {"transform","opacity","visibility","clip-path","mask","filter","display"}}
        if keep:attrs["style"]=";".join(a+":"+v for a,v in keep.items())
        group=E.Element(tag("g"),attrs);group.tail=old.tail
        for q in old:
            if local(q.tag) in ("title","desc"):group.append(copy.deepcopy(q))
        prefix="bound-"+hashlib.sha256(k.encode("utf-8")).hexdigest()[:12]
        while any(s.startswith(prefix+"--") for s in reserved):prefix+="x"
        digest=place(root,group,prefix,assets[name],*box)
        require(digest==b.get("sha256",digest),"asset changed after approval")
        require(not any(local(q.tag) in ("text","tspan","textPath") for q in group.iter()),"use a text-free asset and keep labels in the original figure")
        reserved.update(lookup(group))
        group.set("data-series-asset",str(name))
        work.append((owners[old],old,group,dict(object=k,asset=name,sha256=digest,basis=reason,box=box,slot_kind=kind,
                         original_sha256=hashlib.sha256(E.tostring(old)).hexdigest(),context_sha256=guard)))
    for parent,old,replacement,event in work:
        index=list(parent).index(old);parent.remove(old);parent.insert(index,replacement)
    require(scene(doc,selected)==guard,"changes outside approved slots")
    names=lookup(doc)
    for _,_,group,event in work:
        require(names[event["object"]] is group and local(group[-1].tag) in ("svg","image"),"slot missing after binding")
    return [e for _,_,_,e in work]
def audit_uses(job,events,doc):
    counts=Counter(e["asset"] for e in events)
    if "expected_assets" in job:
        expected=job["expected_assets"]
        require(isinstance(expected,dict) and all(type(v) is int and v>=0 for v in expected.values()),"declare integer asset counts")
        require(dict(counts)=={k:v for k,v in expected.items() if v},"asset counts differ from approved inventory")
    index={n.get("id"):n for n in doc.iter() if n.get("id")}
    for e in events:
        if "slot_kind" not in e:continue
        n=index[e["object"]]
        require(n.get("data-series-asset")==e["asset"] and [scalar(n[-1].get(k)) for k in ["x","y","width","height"]]==e["box"],"asset placement changed during export")
    return dict(counts)
