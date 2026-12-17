"""Adapt a deck onto an actual target master without redrawing the source data."""
import sys
sys.dont_write_bytecode=True
import math,hashlib,collections,copy,re
from caseio import require,main,dump,child,sha,write_text,read_json
from layout import (presentation,layout_rows,select,slots,canvas,rect,inch,emu,kind,inside,rotated,
                    intersect,envelope,notes,word_units,preview,validate_ppt,TITLE,BODY,FOOT,U)
from office import read_package,size,one_link,slide_sequence,write_package,inspect_slide,NS,tag,shape_id,related
from transplant import copy_template,replace_links,change_box,bind_placeholder,reachable,read,pack,sub

EXAMPLE={"source":"talk.pptx","template":"target.pptx","layout":1,"fit":"contain","render":True,
         "minimum_pt":12,"pages":[{"page":1,"layout":0,"source_ref":"title page"}]}

def color_run(node,font,color):
    if font:
        for name in ("a:latin","a:ea"):
            el=node.find(name,NS)
            if el is None:el=sub(node,name)
            el.set("typeface",font)
    if color:
        require(re.fullmatch(r"[0-9a-fA-F]{6}",color),"supply a six-digit text colour")
        for style in ("solidFill","gradFill","noFill","pattFill","blipFill","grpFill"):
            child0=node.find(tag("a:"+style))
            if child0 is not None:node.remove(child0)
        fill=sub(node,"a:solidFill");sub(fill,"a:srgbClr",val=color)
        node.insert(1 if len(node) and node[0].tag==tag("a:ln") else 0,fill)
def typography(el,ratio,opt,title,issues,page):
    minimum=float(opt.get("minimum_pt",12))
    require(5<=minimum<=50,"review minimum_pt")
    explicit=opt.get("title_pt" if title else "body_pt")
    if explicit is not None:require(minimum<=explicit<=120,"invalid explicit type size")
    changed=0;smallest=None
    for run in el.iter(tag("a:r")):
        rpr=run.find("a:rPr",NS)
        if rpr is None:
            rpr=sub(run,"a:rPr");run.insert(0,rpr)
        size=rpr.get("sz")
        if explicit is not None or size:
            original=int(size)/100 if size else float(explicit)
            revised=float(explicit) if explicit is not None else original*(1 if title else min(1,ratio))
            if revised<minimum:
                if original>=minimum:revised=minimum
                else:issues.add(f"page {page}: pre-existing text below the requested floor")
            rpr.set("sz",str(round(revised*100)))
            smallest=min(smallest or revised,revised);changed+=1
        color_run(rpr,opt.get("title_font" if title else "font"),opt.get("title_color" if title else "text_color"))
    return {"explicit_runs":changed,"minimum_explicit_pt":round(smallest,2) if smallest else None}
def scale_table(el,box):
    table=el.find(".//a:tbl",NS)
    if table is None:return
    for elements,dimension,key in [(table.findall("a:tblGrid/a:gridCol",NS),box[2],"w"),(table.findall("a:tr",NS),box[3],"h")]:
        weights=[int(e.get(key)) for e in elements];total=sum(weights)
        require(total>0,"table has no visible dimensions")
        prev=0;acc=0
        for element,v in zip(elements,weights):
            acc+=v;stop=round(acc*dimension/total)
            element.set(key,str(stop-prev));prev=stop

def signature(b):
    doc=read(b)
    return {"words":[x.text or "" for x in doc.iter(tag("a:t"))],
            "ids":[x.get("id") for x in doc.iter(tag("p:cNvPr"))],
            "crops":[sorted(x.attrib.items()) for x in doc.iter(tag("a:srcRect"))],
            "links":[(n.tag,k,v) for n in doc.iter() for k,v in n.attrib.items() if k.startswith("{"+NS["r"]+"}")],
            "tables":[[len(tr.findall("a:tc",NS)) for tr in tab.findall("a:tr",NS)] for tab in doc.iter(tag("a:tbl"))]}
def transform(before,name,slide,template,lay,opt,issues,page):
    tree=read(before[name]);root=tree.find("p:cSld/p:spTree",NS)
    nodes={shape_id(x):x for x in root if shape_id(x)}
    shapes=list(slide.shapes)
    require(len(nodes)==len(shapes) and all(str(q.shape_id) in nodes for q in shapes),"unsupported top-level shape in slide "+str(page))
    titles=[s for s in shapes if kind(s) in TITLE]
    if "title_id" in opt:
        titles=[s for s in shapes if s.shape_id==opt["title_id"]] if opt.get("title_id") is not None else []
        require(titles or opt["title_id"] is None,"source title id not found")
    require(len(titles)<=1,"select a title_id explicitly")
    source_title=titles[0] if titles else None
    if source_title is not None:require(source_title.has_text_frame,"title is not a text object")
    tbox,body,blocked,ph,bph=slots(template,lay,opt,source_title is not None)
    before_boxes={s.shape_id:rect(s) for s in shapes}
    require(all(q is not None for q in before_boxes.values()),"resolve missing geometry on slide "+str(page))
    content=[s for s in shapes if s!=source_title]
    oldrot=[rotated(rect(s),s.rotation) for s in content]
    source_area=envelope(oldrot) if oldrot else (0,0,1,1)
    sw,sh=max(1,source_area[2]),max(1,source_area[3])
    scale=min(body[2]/sw,body[3]/sh)
    if opt.get("fit","contain")=="shrink_only":scale=min(scale,1.0)
    else:require(opt.get("fit","contain")=="contain","choose contain or shrink_only")
    scale=min(scale,4.0)
    dx=body[0]+(body[2]-sw*scale)/2-source_area[0]*scale
    dy=body[1]+(body[3]-sh*scale)/2-source_area[1]*scale
    data=[];used=set();required=[]
    bg=tree.find("p:cSld/p:bg",NS)
    if bg is not None and opt.get("inherit_background",True):bg.getparent().remove(bg)
    if opt.get("inherit_background",True):
        tree.attrib.pop("showMasterSp",None)
        cmap=tree.find("p:clrMapOvr",NS)
        if cmap is not None:tree.remove(cmap)
    for shape in shapes:
        key=shape.shape_id;el=nodes[str(key)];orig=before_boxes[key];is_title=shape==source_title
        mapped=None
        if is_title:
            mapped=ph;goal=tbox
            if ph is None:issues.add(f"page {page}: no title slot, placed an editable text shape")
        else:
            x,y,w,h=orig
            goal=(round(x*scale+dx),round(y*scale+dy),round(w*scale),round(h*scale))
            if shape.is_placeholder and shape.has_text_frame:
                matches=[q for q in bph if q.placeholder_format.idx not in used and kind(q) in ("BODY","OBJECT","SUBTITLE")]
                if kind(shape) in FOOT:matches=[q for q in lay.placeholders if kind(q)==kind(shape)]
                if matches:mapped=matches[0]
                else:issues.add(f"page {page}: retained shape {key} as free text because the target placeholder is absent")
        if mapped is not None:used.add(mapped.placeholder_format.idx)
        if shape.is_placeholder or mapped is not None:bind_placeholder(el,mapped)
        actual=rotated(goal,shape.rotation)
        require(inside(actual,canvas(template),4) and (is_title or inside(actual,body,5)),"element leaves usable canvas: "+str(key))
        require(not any(intersect(actual,b) for b in blocked),"element overlaps a protected decoration")
        change_box(el,goal);scale_table(el,goal)
        font=typography(el,scale,opt,is_title,issues,page)
        text=shape.text if shape.has_text_frame else ""
        if text.strip():
            required.extend(s for s in text.splitlines() if s.strip())
            if font["minimum_explicit_pt"]:
                pt=font["minimum_explicit_pt"]
                lines=sum(max(1,math.ceil(word_units(s)*pt/max(1,goal[2]*72/U-10))) for s in text.splitlines())
                if lines*pt*1.07>goal[3]*72/U+2:issues.add(f"page {page}: inspect tight text on shape {key}")
        if shape.has_table:required.extend(c.text for c in shape.table.iter_cells() if c.text.strip())
        data.append(dict(id=key,object=shape.name,role="title" if is_title else "content",before=inch(orig),after=inch(goal),
                         placeholder=mapped.placeholder_format.idx if mapped is not None else None,rotation=shape.rotation,**font))
    fresh=pack(tree)
    require(signature(fresh)==signature(before[name]),"source text, cell structure, crop or relationship drift")
    return fresh,{"page":page,"source_ref":opt.get("source_ref","source deck page "+str(page)),"layout":lay.name,
                  "body_region":inch(body),"title_region":inch(tbox),"reserved":[inch(b) for b in blocked],
                  "source_part":name,"scale":scale,"must_show":required,"shapes":data,"notes":notes(slide)}

def run(root,cfg,out):
    src=child(root,cfg["source"]);target=child(root,cfg["template"])
    require(src!=target,"source and template must differ")
    before=read_package(src);example=read_package(target)
    p=presentation(src);template=presentation(target);order=slide_sequence(before)
    require(order and len(order)==len(p.slides),"no usable original slides")
    write_text(out/"layouts.json",dump({"canvas":inch(canvas(template)),"options":layout_rows(template)}))
    write_text(out/"source_inventory.json",dump([{"page":i,"objects":inspect_slide(before[part]),"notes":notes(p.slides[i-1])} for i,part in enumerate(order,1)]))
    if cfg.get("inventory_only"):return {"status":"partial","warnings":["inventory only; select template layouts and run again"]}
    if "expected_pages" in cfg:require(cfg["expected_pages"]==len(order),"source page count differs")
    settings=cfg.get("pages",[]);opts={r["page"]:r for r in settings}
    require(len(opts)==len(settings) and all(type(k) is int and 1<=k<=len(order) for k in opts),"duplicate or unknown page")
    after,aliases=copy_template(before,example);pages=[];issues=set()
    for i,name in enumerate(order,1):
        opt={**cfg,**opts.get(i,{})}
        lay=select(template,opt)
        after[name],record=transform(before,name,p.slides[i-1],template,lay,opt,issues,i)
        layout=aliases[str(lay.part.partname).lstrip("/")]
        replace_links(after,name,"slideLayout",layout)
        record["layout_part"]=layout;pages.append(record)
    after=reachable(after);dest=out/"adapted.pptx"
    rebuilt=write_package(after,dest)
    require(slide_sequence(rebuilt)==order,"slide sequence changed")
    check=presentation(dest)
    for i,part in enumerate(order):
        require(notes(p.slides[i])==notes(check.slides[i]),"speaker notes changed")
        require(signature(before[part])==signature(rebuilt[part]),"slide semantics changed")
        require(str(check.slides[i].slide_layout.part.partname).lstrip("/")==pages[i]["layout_part"],"layout not resolved by reader")
        actual={s.shape_id:s for s in check.slides[i].shapes}
        for item in pages[i]["shapes"]:
            shape=actual[item["id"]]
            require(rect(shape) and inside(rotated(rect(shape),shape.rotation),canvas(check),5),"saved slide outside canvas")
            require(all(abs(a-b)<.00003 for a,b in zip(inch(rect(shape)),item["after"])),"saved geometry differs")
            if item["placeholder"] is not None:require(shape.placeholder_format.idx==item["placeholder"],"placeholder inheritance lost")
    fixed=[k for k in before if k.startswith(("ppt/charts/","ppt/embeddings/","ppt/notesSlides/","ppt/diagrams/"))]
    require(all(k in rebuilt and before[k]==rebuilt[k] for k in fixed),"notes, charts or embedded content changed")
    for part in order:
        for typ,path,external in related(before,part).values():
            if not external and typ=="image":require(before[path]==rebuilt[path],"source picture changed")
    verified=validate_ppt(dest,pages,size(example))
    write_text(out/"inheritance.json",dump(verified));write_text(out/"migration.json",dump(pages))
    warnings=sorted(issues)
    pdf=preview(dest,out,pages,cfg,warnings)
    return {"status":"needs_review" if warnings else "ok","warnings":warnings,"slides":len(order),"source_sha256":sha(src),
            "template_sha256":sha(target),"canvas_inches":inch(canvas(check))[2:],"page_order_preserved":True,
            "notes_verified":len(pages),"fixed_parts":len(fixed),"pdf":pdf}
if __name__=="__main__":
    main(run,EXAMPLE,"Transfer editable slides onto measured master and layout relationships")
