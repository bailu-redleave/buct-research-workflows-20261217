"""Attach a target template's master, layout and theme graph to a copy of a source deck."""
import sys
sys.dont_write_bytecode=True
import posixpath,re,copy,hashlib
from caseio import require
from office import NS,tag,rels,resolve,related,one_link,slide_sequence

def read(b):
    try:from lxml import etree as X
    except ImportError as e:raise ValueError("lxml is required for namespace-preserving Office edits") from e
    require(b"<!DOCTYPE" not in b.upper(),"unsupported Office declaration")
    return X.fromstring(b,parser=X.XMLParser(resolve_entities=False,no_network=True))
def pack(el):
    try:from lxml import etree as X
    except ImportError as e:raise ValueError("install lxml") from e
    return X.tostring(el,xml_declaration=True,encoding="UTF-8",standalone=True)
def sub(el,key,**attrib):
    try:from lxml import etree as X
    except ImportError as e:raise ValueError("install lxml") from e
    return X.SubElement(el,tag(key),**attrib)
def replace_links(data,node,kind,target):
    part=rels(node);links=read(data[part])
    matches=[r for r in links if r.get("Type","").endswith("/"+kind)]
    require(len(matches)==1 and target in data,"missing relationship: "+kind)
    matches[0].set("Target",posixpath.relpath(target,posixpath.dirname(node)))
    data[part]=pack(links)
def copy_template(source,template):
    after=dict(source)
    ct=read(after["[Content_Types].xml"]);ct2=read(template["[Content_Types].xml"])
    overrides={x.get("PartName","").lstrip("/"):x.get("ContentType") for x in ct2 if x.tag==tag("ct:Override")}
    default={x.get("Extension","").lower():x.get("ContentType") for x in ct2 if x.tag==tag("ct:Default")}
    copied={}
    def transfer(old):
        if old in copied:return copied[old]
        require(old in template,"template resource missing: "+old)
        name=posixpath.join(posixpath.dirname(old),"adapted-"+posixpath.basename(old))
        if name in after:
            name=posixpath.join(posixpath.dirname(old),"adapted-"+hashlib.sha256(template[old]).hexdigest()[:12]+"-"+posixpath.basename(old))
        require(name not in after,"template resource collision")
        mime=overrides.get(old) or default.get(old.rsplit(".",1)[-1].lower())
        require(mime,"template resource type missing")
        copied[old]=name;after[name]=template[old]
        sub(ct,"ct:Override",PartName="/"+name,ContentType=mime)
        if rels(old) in template:
            tree=read(template[rels(old)])
            for rel in tree:
                if rel.get("TargetMode")=="External":
                    require(rel.get("Type","").endswith("/hyperlink"),"external template media needs local resolution")
                    continue
                target=resolve(old,rel.get("Target"))
                require(not target.startswith(("ppt/slides/","ppt/notesSlides/")),"template contains links to sample slides")
                fresh=transfer(target)
                rel.set("Target",posixpath.relpath(fresh,posixpath.dirname(name)))
            after[rels(name)]=pack(tree)
        return name
    main="ppt/presentation.xml";presentation=read(source[main]);example=read(template[main])
    newrels=read(source[rels(main)]);templates=related(template,main)
    master_list=presentation.find("p:sldMasterIdLst",NS)
    require(master_list is not None,"source lacks master list")
    for e in list(master_list):master_list.remove(e)
    for e in list(newrels):
        if e.get("Type","").split("/")[-1] in ("slideMaster","theme"):newrels.remove(e)
    taken={r.get("Id") for r in newrels}
    def add_rel(kind,dest):
        i=1
        while "rId"+str(i) in taken:i+=1
        rid="rId"+str(i);taken.add(rid)
        sub(newrels,"z:Relationship",Type=NS["r"]+"/"+kind,Id=rid,Target=posixpath.relpath(dest,"ppt"))
        return rid
    refs=example.findall("p:sldMasterIdLst/p:sldMasterId",NS)
    require(refs,"template has no master")
    for ref in refs:
        kind,path,external=templates[ref.get(tag("r:id"))]
        require(kind=="slideMaster" and not external,"invalid master relationship")
        node=copy.deepcopy(ref);node.set(tag("r:id"),add_rel(kind,transfer(path)));master_list.append(node)
    for kind,path,external in templates.values():
        if kind=="theme" and not external:add_rel(kind,transfer(path))
    for key in ("p:sldSz","p:defaultTextStyle"):
        previous=presentation.find(key,NS);new=example.find(key,NS)
        if previous is not None and new is not None:presentation.replace(previous,copy.deepcopy(new))
    after[main]=pack(presentation);after[rels(main)]=pack(newrels)
    after["[Content_Types].xml"]=pack(ct)
    return after,copied

def reachable(data):
    seen=set();queue=[""]
    while queue:
        node=queue.pop()
        if node in seen:continue
        seen.add(node)
        if node:require(node in data,"missing embedded part "+node)
        if rels(node) not in data:continue
        seen.add(rels(node))
        for kind,name,external in related(data,node).values():
            if external:continue
            require(name in data,"dangling relationship "+name)
            queue.append(name)
    seen.discard("");seen.add("[Content_Types].xml")
    ct=read(data["[Content_Types].xml"])
    for e in list(ct):
        if e.tag==tag("ct:Override") and e.get("PartName").lstrip("/") not in seen:ct.remove(e)
    data["[Content_Types].xml"]=pack(ct)
    return {k:v for k,v in data.items() if k in seen}

def change_box(el,box):
    if el.tag==tag("p:graphicFrame"):
        geom=el.find("p:xfrm",NS)
        if geom is None:
            geom=sub(el,"p:xfrm");el.insert(1,geom)
    else:
        sp=el.find("p:grpSpPr" if el.tag==tag("p:grpSp") else "p:spPr",NS)
        require(sp is not None,"shape has no transform container")
        geom=sp.find("a:xfrm",NS)
        if geom is None:
            geom=sub(sp,"a:xfrm");sp.insert(0,geom)
    for i,(k,a,b) in enumerate([("a:off","x","y"),("a:ext","cx","cy")]):
        node=geom.find(k,NS)
        if node is None:
            node=sub(geom,k);geom.insert(i,node)
        node.set(a,str(box[2*i]));node.set(b,str(box[2*i+1]))

def bind_placeholder(el,ph):
    nv=el.find("p:nvSpPr/p:nvPr",NS)
    current=el.find("./*/p:nvPr/p:ph",NS)
    if current is not None:current.getparent().remove(current)
    if ph is None:return
    require(nv is not None,"only text shapes can be bound to a target text placeholder")
    source=ph._element.find("./*/"+tag("p:nvPr")+"/"+tag("p:ph"))
    require(source is not None,"target is not a placeholder")
    nv.insert(0,copy.deepcopy(source))
