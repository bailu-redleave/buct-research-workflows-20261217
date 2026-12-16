"""Change only addressed text runs in a PPTX. No serialization of untouched regions."""
import sys
sys.dont_write_bytecode=True
import re, hashlib, zipfile, io, posixpath
import xml.etree.ElementTree as ET
from collections import defaultdict
from xml.parsers import expat
from xml.sax.saxutils import escape
from caseio import main, require, child, sha, dump, write_text
from office import (NS, tag, xml, read_package, write_package, slide_sequence, shape_id,
                    inspect_slide, render, rels, related)

EXAMPLE={"source":"original.pptx","render":True,"edits":[
 {"slide":2,"shape_id":8,"cell":[2,3],"paragraph":1,"old":"A01","new":"A02","reason":"Revised source, entry 2"},
 {"slide":3,"shape_id":4,"paragraph":1,"old":"Preliminary","new":"Interim","reason":"Terminology in the brief"}]}

def positive(v,msg):
    require(type(v) is int and v>0,msg)
    return v

def target(node,op):
    number=positive(op["shape_id"],"choose the numeric shape id from inventory")
    matches=[q for q in node.iter() if shape_id(q)==str(number)]
    require(len(matches)==1,"shape missing or ambiguous")
    sh=matches[0]
    if "cell" in op:
        address=op["cell"]
        require(isinstance(address,list) and len(address)==2,"cell must be [row, column]")
        r,c=[positive(v,"cell coordinates start at 1") for v in address]
        table=sh.find("./a:graphic/a:graphicData/a:tbl",NS)
        require(table is not None,"target is not a native table")
        rows=table.findall("a:tr",NS); cols=table.findall("a:tblGrid/a:gridCol",NS)
        require(1<=r<=len(rows) and 1<=c<=len(cols),"cell outside table grid")
        cells=rows[r-1].findall("a:tc",NS)
        require(len(cells)==len(cols),"inconsistent row width")
        cell=cells[c-1]
        require(not any(cell.get(q,"0").lower() in ("1","true") for q in ("hMerge","vMerge")),"continuation of merged cell")
        if any(int(cell.get(q,"1"))>1 for q in ("gridSpan","rowSpan")):
            require(op.get("allow_merged_anchor") is True,"confirm the top-left anchor of this merged cell")
        body=cell.find("a:txBody",NS)
    else:
        body=sh.find("p:txBody",NS)
    require(body is not None,"target has no text body")
    pars=body.findall("a:p",NS)
    pi=positive(op.get("paragraph",1),"paragraph index starts at 1")
    require(pi<=len(pars),"paragraph missing")
    return pars[pi-1]

def text_ranges(raw,root):
    require(b"\x00" not in raw and b"<!DOCTYPE" not in raw.upper(),"only UTF-8 presentation parts are supported")
    raw.decode("utf-8-sig",errors="strict")
    parser=expat.ParserCreate(namespace_separator="|")
    start=[]; spans=[]
    name=NS["a"]+"|t"
    def open_tag(tagname,attrs):
        if tagname!=name: return
        i=parser.CurrentByteIndex
        q=None
        while i<len(raw):
            ch=raw[i]
            if q is not None:
                if ch==q: q=None
            elif ch in (34,39): q=ch
            elif ch==62: break
            i+=1
        require(i<len(raw),"truncated start tag")
        start.append((i+1,raw[i-1:i]==b"/"))
    def close_tag(tagname):
        if tagname==name:
            i,short=start.pop()
            spans.append(None if short else (i,parser.CurrentByteIndex))
    parser.StartElementHandler=open_tag
    parser.EndElementHandler=close_tag
    parser.Parse(raw,True)
    elems=list(root.iter(tag("a:t")))
    require(len(spans)==len(elems),"text mapping inconsistent")
    return dict(zip(elems,spans))

def locate(par,op):
    old=op["old"]; new=op["new"]
    require(isinstance(old,str) and old and isinstance(new,str) and old!=new,"need a nonempty literal and a real change")
    require(not re.search(r"[\x00-\x1f\ud800-\udfff\ufffe\uffff]",old+new),"one plain-text run range per change")
    require(new or op.get("allow_delete_text") is True,"explicit permission required to remove a label")
    segments=[]; s=""
    for el in par:
        if el.tag==tag("a:r"):
            nodes=el.findall("a:t",NS)
            require(len(nodes)==1,"run with unexpected text structure")
            n=nodes[0]; v=n.text or ""
            segments.append((len(s),len(s)+len(v),n))
            s+=v
        elif el.tag in (tag("a:br"),tag("a:fld")):
            s+="\x00"
        elif el.tag not in (tag("a:pPr"),tag("a:endParaRPr")):
            raise ValueError("unrecognized inline object")
    if "expected_paragraph" in op:
        require(s.replace("\x00","\uFFFC")==op["expected_paragraph"],"paragraph precondition does not match")
    indices=[m.start() for m in re.finditer("(?="+re.escape(old)+")",s)]
    require(indices,"old text not present in addressed static text")
    if "occurrence" in op:
        i=positive(op["occurrence"],"occurrence starts at 1")
        require(i<=len(indices),"occurrence missing")
        at=indices[i-1]
    else:
        require(len(indices)==1,"ambiguous literal; specify occurrence and expected paragraph")
        at=indices[0]
    if len(indices)>1:
        require("expected_paragraph" in op,"repeated literal requires exact paragraph context")
    end=at+len(old)
    overlap=[(a,b,t) for a,b,t in segments if a<end and b>at and b>a]
    require(overlap,"target does not contain static text")
    parts=op.get("parts",[new])
    require(isinstance(parts,list) and all(isinstance(v,str) for v in parts) and len(parts)==len(overlap) and "".join(parts)==new,"supply one replacement fragment per affected styled run")
    return [(node,max(0,at-a),min(b,end)-a,repl) for (a,b,node),repl in zip(overlap,parts)]

def change(raw,actions):
    root=xml(raw)
    spans=text_ranges(raw,root)
    todo=defaultdict(list)
    for op in actions:
        for node,a,b,new in locate(target(root,op),op): todo[node].append((a,b,new))
    patches=[]; expected=[]
    for n in root.iter(tag("a:t")):
        v=n.text or ""
        if n in todo:
            last=len(v)
            for a,b,new in sorted(todo[n],reverse=True):
                require(0<=a<b<=last,"overlapping edits; use one complete replacement")
                v=v[:a]+new+v[b:]
                last=a
            def edges(s):return (s[:len(s)-len(s.lstrip())],s[len(s.rstrip()):])
            require(v==v.strip() or n.get("{http://www.w3.org/XML/1998/namespace}space")=="preserve" or
                    edges(v)==edges(n.text or ""),"whitespace at a boundary might be lost")
            span=spans[n]
            require(span is not None and b"<" not in raw[span[0]:span[1]],"inline XML requires manual review")
            if v!=(n.text or ""): patches.append((*span,escape(v).encode("utf-8")))
        expected.append(v)
    require(patches,"no observable change")
    updated=raw
    for a,b,value in sorted(patches,reverse=True): updated=updated[:a]+value+updated[b:]
    require([x.text or "" for x in xml(updated).iter(tag("a:t"))]==expected,"edited run readback failed")
    return updated,len(patches)

def picture_map(data,part):
    rel=related(data,part); found={}
    for q in xml(data[part]).iter(tag("p:pic")):
        blip=q.find("p:blipFill/a:blip",NS)
        if blip is None:continue
        rid=blip.get(tag("r:embed"))
        if rid not in rel or rel[rid][0]!="image" or rel[rid][2]:continue
        name=rel[rid][1]; ident=shape_id(q)
        require(ident not in found and name in data,"invalid picture reference")
        found[ident]={"relationship":rid,"media":name,"sha256":hashlib.sha256(data[name]).hexdigest()}
    return found

def swap_image(data,name,op,root):
    try:
        from PIL import Image
    except ImportError as e:
        raise ValueError("image replacement needs Pillow; text edits are independent") from e
    ident=str(positive(op["shape_id"],"select picture shape ID"))
    images=picture_map(data,name)
    require(ident in images,"no embedded picture at requested shape")
    current=images[ident]
    require(op.get("expected_image_sha256")==current["sha256"],"wrong original image version")
    old=current["media"];rid=current["relationship"]
    require(sum(q.get(tag("r:embed"))==rid for q in xml(data[name]).iter())==1,"image relationship shared on this slide; isolate it first")
    path=child(root,op["image"]); b=path.read_bytes()
    require(sha(path)!=current["sha256"],"replacement image is unchanged")
    with Image.open(io.BytesIO(data[old])) as first,Image.open(io.BytesIO(b)) as second:
        require(first.format==second.format and second.format in ("PNG","JPEG"),"use a lossless replacement with matching container or a matching JPEG")
        require(abs((first.width*second.height)/(second.width*first.height)-1)<=0.002,"replacement aspect ratio differs; fit in an approved canvas first")
        first.verify();second.verify()
    suffix=posixpath.splitext(old)[1]
    new="ppt/media/revision-"+sha(path)[:24]+suffix
    require(new not in data or data[new]==b,"media hash collision")
    types=xml(data["[Content_Types].xml"])
    require(any(el.get("Extension","").lower()==suffix[1:].lower() and el.get("ContentType","").startswith("image/") for el in types),"missing default MIME type")
    rpath=rels(name); tree=xml(data[rpath])
    links=[el for el in tree if el.get("Id")==rid]
    require(len(links)==1,"ambiguous image link")
    links[0].set("Target",posixpath.relpath(new,posixpath.dirname(name)))
    data[new]=b
    data[rpath]=ET.tostring(tree,encoding="utf-8",xml_declaration=True)
    fresh=picture_map(data,name)
    require(fresh[ident]["sha256"]==sha(path) and all(fresh[k]==v for k,v in images.items() if k!=ident),"picture readback failed")
    return {"shape_id":ident,"original":current["sha256"],"replacement":sha(path),"file":new,"relationship_part":rpath}

def run(root,cfg,out):
    path=child(root,cfg["source"])
    original=sha(path)
    before=read_package(path); parts=slide_sequence(before)
    inventory=[{"slide":i,"part":name,"shapes":inspect_slide(before[name]),"images":picture_map(before,name)} for i,name in enumerate(parts,1)]
    write_text(out/"inventory.json",dump(inventory))
    if not cfg.get("edits"):
        return {"status":"partial","source_sha256":sha(path),"warnings":["inventory only; no edits supplied"]}
    if cfg.get("expected_sha256"): require(sha(path)==cfg["expected_sha256"],"wrong source revision")
    group=defaultdict(list)
    for op in cfg["edits"]:
        k=positive(op["slide"],"slide number starts at 1")
        require(k<=len(parts) and isinstance(op.get("reason"),str) and op["reason"].strip(),"check slide number and source for change")
        group[k].append(op)
    after=dict(before); report=[]; expected_parts=set()
    for k,actions in sorted(group.items()):
        name=parts[k-1]
        words=[op for op in actions if "image" not in op];swaps=[]
        count=0
        if words:
            after[name],count=change(before[name],words)
            expected_parts.add(name)
        for action in actions:
            if "image" not in action:continue
            require(not any(k in action for k in ["old","new","cell"]),"separate image and text instructions")
            x=swap_image(after,name,action,root);swaps.append(x)
            if x["file"] not in before:expected_parts.add(x["file"])
            expected_parts.add(x["relationship_part"])
        report.append({"slide":k,"part":name,"changed_runs":count,"edits":actions,"replacements":swaps,
                       "before":hashlib.sha256(before[name]).hexdigest(),"after":hashlib.sha256(after[name]).hexdigest()})
    dest=out/"revised.pptx"
    readback=write_package(after,dest)
    revised={name for name in readback if before.get(name)!=readback[name]}
    require(revised==expected_parts and set(before)<=set(readback),"unrelated package part modified")
    require(sha(path)==original,"source has changed")
    write_text(out/"changes.json",dump(report))
    write_text(out/"after.json",dump([{"slide":k,"shapes":inspect_slide(readback[parts[k-1]])} for k in sorted(group)]))
    visual=render(dest,len(parts),cfg.get("render",True),cfg.get("require_pdf",False))
    warnings=[] if visual["render"]=="page_count_checked" else ["visual review required: "+visual["render"]]
    return {"status":"needs_review" if warnings else "ok","warnings":warnings,"source_sha256":sha(path),
            "changed_slides":sorted(group),"unchanged_parts":len(before)-len(revised.intersection(before)),"pdf":visual}

if __name__=="__main__":
    main(run,EXAMPLE,"Inventory or edit one or more addressed slide paragraphs and native table cells")
