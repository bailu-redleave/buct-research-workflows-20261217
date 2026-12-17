"""Compose editable evidence-bound slides from a paper and a real template."""
import sys
sys.dont_write_bytecode=True
import math,hashlib,io,re,copy
from caseio import child,require,main,dump,sha,write_text,write_csv,read_json
from layout import presentation,layout_rows,select,slots,canvas,rect,inside,intersect,inch,kind,U,notes,word_units,validate_ppt,preview
from office import read_package,tag
from sources import locate,index_document,source_picture,source_table,norm

EXAMPLE={"paper":"paper.md","template":"seminar.pptx","audience":"research seminar","expected_pages":1,
         "budget_seconds":65,"render":True,"layout":1,"pages":[{"title":"Measured signal at the two stations",
          "points":["Compare readings under the same setting."],"sources":[{"locator":"Results, Table 1","quote":"The same setting was used."}],
          "seconds":60,"notes":"Explain the common setting before showing the difference.",
          "uncertainty":"No causal comparison is justified.","table":{"source":"table.csv","locator":"Table 1","caption":"Table 1. Station measurements"}}]}

def remove_examples(p):
    root=p.slides._sldIdLst;count=len(root)
    for ref in list(root):
        p.part.drop_rel(ref.rId);root.remove(ref)
    for entry in list(p._element):
        if entry.tag==tag("p:custShowLst"):p._element.remove(entry)
        if entry.tag==tag("p:extLst"):
            for extra in list(entry):
                if any(el.tag.endswith("}sectionLst") for el in extra.iter()):entry.remove(extra)
    return count

def choose_size(texts,box,high,low,gap=0):
    width=box[2]/U*72-6;height=box[3]/U*72-5
    require(width>0 and height>0 and 8<=low<=high<=104,"invalid type limits or region")
    for size in range(high,low-1,-1):
        length=sum(max(1,math.ceil(word_units(s)*size*1.045/width)) for txt in texts for s in txt.split("\n"))
        if length*size*1.26+max(0,len(texts)-1)*gap<=height:return size,False
    return low,True

def write_box(slide,slot,box,lines,role,opt,issues,i,pt,floor,align="left",bold=False):
    try:
        from pptx.enum.text import MSO_ANCHOR,MSO_AUTO_SIZE,PP_ALIGN
        from pptx.util import Pt
        from pptx.dml.color import RGBColor
        from pptx.oxml.xmlchemy import OxmlElement
    except ImportError as e:raise ValueError("python-pptx is required") from e
    require(lines and all(isinstance(s,str) and s.strip() for s in lines),"blank "+role)
    if slot is None:
        shape=slide.shapes.add_textbox(*box)
    else:
        shape=slot;shape.left,shape.top,shape.width,shape.height=box
    shape.name="page-%02d-%s"%(i,role)
    frame=shape.text_frame;frame.clear()
    frame.auto_size=MSO_AUTO_SIZE.NONE;frame.word_wrap=True
    frame.margin_top=frame.margin_bottom=Pt(1);frame.margin_left=frame.margin_right=Pt(2)
    frame.vertical_anchor=MSO_ANCHOR.MIDDLE
    gap=9 if role=="points" else 0
    size,too_tight=choose_size(lines,box,pt,floor,gap)
    if too_tight:issues.append(f"page {i}: inspect wrapping in {role}, reflow at the stated type floor")
    for j,line in enumerate(lines):
        para=frame.paragraphs[0] if j==0 else frame.add_paragraph()
        para.alignment={"left":PP_ALIGN.LEFT,"right":PP_ALIGN.RIGHT,"center":PP_ALIGN.CENTER}[align]
        para.space_before=Pt(0);para.space_after=Pt(gap if j+1<len(lines) else 0)
        para.line_spacing=1.06
        props=para._p.get_or_add_pPr();props.set("marL","0");props.set("indent","0")
        props.append(OxmlElement("a:buNone"))
        r=para.add_run();r.text=line;r.font.size=Pt(size);r.font.bold=bold
        family=opt.get("title_font" if role=="title" else "font",opt.get("font"))
        if family:
            r.font.name=family
            props=r._r.get_or_add_rPr();east=OxmlElement("a:ea");east.set("typeface",opt.get("east_asian_font",family));props.append(east)
        color=opt.get("title_color" if role=="title" else "caption_color" if role.startswith(("caption","source")) else "body_color")
        if color:r.font.color.rgb=RGBColor.from_string(color)
    return shape

def table_shape(slide,box,matrix,opt,issues,page):
    try:
        from pptx.enum.text import MSO_ANCHOR,PP_ALIGN
        from pptx.util import Pt
        from pptx.dml.color import RGBColor
    except ImportError as e:raise ValueError("python-pptx required") from e
    rows=len(matrix);cols=len(matrix[0])
    sh=slide.shapes.add_table(rows,cols,*box);t=sh.table
    size=opt.get("table_pt",15);floor=opt.get("table_min_pt",11)
    require(8<=floor<=size<=50,"table point sizes out of range")
    desired=[max(4,max(word_units(row[j])+1.2 for row in matrix)) for j in range(cols)]
    widths=[round(box[2]*v/sum(desired)) for v in desired];widths[-1]+=box[2]-sum(widths)
    for j,w in enumerate(widths):t.columns[j].width=w
    while size>floor and (any((v-.5)*size>w*72/U-6 for v,w in zip(desired,widths)) or rows*(size*1.34+7)>box[3]*72/U):size-=1
    if rows*(size*1.28+5)>box[3]*72/U or any((v-1.1)*size>w*72/U-4 for v,w in zip(desired,widths)):
        issues.append(f"page {page}: review dense table or select a smaller, documented row subset")
    rowh=box[3]//rows
    for i,row in enumerate(matrix):
        t.rows[i].height=rowh if i+1<rows else box[3]-rowh*(rows-1)
        for j,s in enumerate(row):
            c=t.cell(i,j);c.text=s;c.vertical_anchor=MSO_ANCHOR.MIDDLE
            c.margin_left=c.margin_right=Pt(4);c.margin_top=c.margin_bottom=Pt(2)
            if opt.get("table_header_fill") and i==0:
                c.fill.solid();c.fill.fore_color.rgb=RGBColor.from_string(opt["table_header_fill"])
            p=c.text_frame.paragraphs[0];p.alignment=PP_ALIGN.LEFT if not j else PP_ALIGN.CENTER
            p.space_after=Pt(0);p.space_before=Pt(0)
            for r in p.runs:
                r.font.bold=i==0;r.font.size=Pt(size)
                if opt.get("font"):r.font.name=opt["font"]
                if i==0 and opt.get("table_header_color"):r.font.color.rgb=RGBColor.from_string(opt["table_header_color"])
    return sh

def split_area(body,points,number,opt):
    x,y,w,h=body;pad=round(.19*U)
    if not number:return body,[]
    if points:
        frac=opt.get("text_fraction",.39);require(.2<=frac<=.65,"text_fraction out of range")
        if number==1 and w>1.34*h:
            n=round((w-pad)*frac);primary=(x,y,n,h);x+=n+pad;w-=n+pad
        else:
            n=round((h-pad)*min(frac,.36));primary=(x,y,w,n);y+=n+pad;h-=n+pad
    else:primary=None
    band=(w-pad*(number-1))//number
    return primary,[(x+j*(band+pad),y,band,h) for j in range(number)]

def add_page(root,p,plan,cfg,i,cache,out,issues):
    opt={**cfg,**plan};lay=select(p,opt)
    slide=p.slides.add_slide(lay)
    title=plan["title"];points=plan.get("points",[]);visuals=plan.get("visuals",[])
    require(isinstance(title,str) and title.strip() and isinstance(points,list),"provide a short title and a list of points")
    require(not (visuals and ("table" in plan or "figure" in plan)),"choose visuals or a single inline visual")
    if not visuals:visuals=[dict(plan[k],kind=k) for k in ("table","figure") if k in plan]
    require(len(visuals)<=2,"split more than two visuals across permitted pages")
    references=[locate(root,s,cfg["paper"],cache) for s in plan["sources"]]
    require(references and plan["notes"].strip() and plan["uncertainty"].strip(),"each slide needs a source, speaking notes and an evidence boundary")
    require(type(plan["seconds"]) is int and plan["seconds"]>0,"positive integer seconds required")
    require(norm(plan["notes"])!=norm(title+"".join(points)),"give explanatory notes, not a transcript of the slide")
    tbox,body,blocks,ph,bodyph=slots(p,lay,opt,True)
    choices={q.placeholder_format.idx:q for q in slide.placeholders}
    top=choices.get(ph.placeholder_format.idx) if ph is not None else None
    second=next((choices[q.placeholder_format.idx] for q in bodyph if q.placeholder_format.idx in choices and choices[q.placeholder_format.idx].has_text_frame and kind(q) in ("BODY","SUBTITLE","OBJECT")),None)
    items=[];required=[];evidence=[]
    def record(shape,role):
        bounds=rect(shape);require(bounds and inside(bounds,canvas(p),3),"outside target canvas")
        require(not any(intersect(bounds,b) for b in blocks),"template exclusion conflict")
        require(not any(intersect(bounds,item["_box"]) for item in items),"unexpected overlap between content objects")
        items.append({"id":shape.shape_id,"role":role,"box_inches":inch(bounds),"_box":bounds,
                      "placeholder":shape.placeholder_format.idx if shape.is_placeholder else None})
    def addtext(place,bounds,lines,role,pt,minimum,align="left",bold=False):
        sh=write_box(slide,place,bounds,lines,role,opt,issues,i,pt,minimum,align,bold);record(sh,role)
        required.extend(lines)
    addtext(top,tbox,[title],"title",opt.get("title_pt",31),opt.get("title_min_pt",21),opt.get("title_align","left"),True)
    if top is None:issues.append(f"page {i}: title retained in an editable text box, no title placeholder found")
    cite=plan.get("credit"," · ".join(dict.fromkeys(r["locator"] for r in references)))
    x,y,w,h=body;foot=round(opt.get("credit_height",.37)*U)
    require(h>foot+U*.5 and foot>0,"too little room for slide evidence")
    addtext(None,(x,y+h-foot,w,foot),[cite],"source",opt.get("credit_pt",12),opt.get("credit_min_pt",10))
    content=(x,y,w,h-foot-round(.1*U));textbox,boxes=split_area(content,points,len(visuals),opt)
    if points:
        addtext(second,textbox,points,"points",opt.get("body_pt",21),opt.get("body_min_pt",15))
    for j,(spec,box) in enumerate(zip(visuals,boxes),1):
        cap=round(spec.get("caption_height",.5)*U);gap=round(.055*U)
        x,y,w,h=box;h-=cap+gap;require(h>U*.42 and w>U*.6,"visuals too small at this page size")
        if spec["kind"]=="figure":
            buf,rec=source_picture(root,spec);iw,ih=rec["pixels"]
            ratio=min(w/iw,h/ih);a=round(iw*ratio);b=round(ih*ratio)
            sh=slide.shapes.add_picture(io.BytesIO(buf),x+(w-a)//2,y+(h-b)//2,width=a,height=b)
            if iw/(a/U)<opt.get("min_image_ppi",96):issues.append(f"page {i}: low effective figure resolution")
        elif spec["kind"]=="table":
            data,rec=source_table(root,spec)
            dh=min(h,round(max(.82,len(data)*.48)*U))
            sh=table_shape(slide,(x,y+(h-dh)//2,w,dh),data,opt,issues,i)
            required.extend(v for row in data for v in row if v.strip())
        else:raise ValueError("unsupported visual kind")
        rec.update(kind=spec["kind"],shape_id=sh.shape_id)
        evidence.append(rec);record(sh,spec["kind"]+"-"+str(j))
        addtext(None,(x,y+h+gap,w,cap),[spec["caption"]],"caption-"+str(j),opt.get("caption_pt",13),opt.get("caption_min_pt",10),"center")
    for sh in list(slide.placeholders):
        if sh.shape_id not in {a["id"] for a in items}:
            sh._element.getparent().remove(sh._element)
    frame=slide.notes_slide.notes_text_frame
    require(frame is not None,"template does not expose editable notes")
    frame.text=plan["notes"]
    for item in items:item.pop("_box")
    return dict(page=i,title=title,points=points,seconds=plan["seconds"],notes=plan["notes"],sources=references,visuals=evidence,
                uncertainty=plan["uncertainty"],layout_part=str(lay.part.partname).lstrip("/"),layout=lay.name,credit=cite,objects=items,must_show=required)

def run(root,cfg,out):
    paper=child(root,cfg["paper"]);theme=child(root,cfg["template"]) if cfg.get("template") else None
    if theme:read_package(theme)
    p=presentation(theme);write_text(out/"layouts.json",dump({"canvas_inches":inch(canvas(p)),"options":layout_rows(p)}))
    warnings=[]
    if cfg.get("inventory_only"):
        write_text(out/"paper_index.json",dump(list(index_document(paper,out))))
        return {"status":"partial","warnings":["inventory only; inspect the actual article, then compose a cited plan"]}
    require(cfg.get("audience") and cfg.get("pages"),"specify audience and evidence plan")
    removed=remove_examples(p)
    if not theme:warnings.append("using library default because no template was supplied")
    data=cfg["pages"];require(len(data)==cfg.get("expected_pages",len(data)),"page-count requirement not met")
    cache={};results=[add_page(root,p,s,cfg,i,cache,out,warnings) for i,s in enumerate(data,1)]
    duration=sum(q["seconds"] for q in results)
    if cfg.get("budget_seconds") is not None:require(duration<=cfg["budget_seconds"],"talk exceeds allocated time")
    if cfg.get("exact_seconds") is not None:require(duration==cfg["exact_seconds"],"reconcile exact talk duration")
    path=out/"briefing.pptx";p.save(path)
    checked=presentation(path)
    inherited=validate_ppt(path,results,canvas(p)[2:]);write_text(out/"inheritance.json",dump(inherited))
    rundown=[];seconds=0
    for i,(slide,r) in enumerate(zip(checked.slides,results),1):
        require(notes(slide)==r["notes"],"notes differ on page "+str(i))
        shapes={s.shape_id:s for s in slide.shapes}
        require(set(shapes)=={a["id"] for a in r["objects"]},"lost or unexpected object")
        for item in r["objects"]:
            sh=shapes[item["id"]];require(inside(rect(sh),canvas(checked),3),"off-page shape after save")
            if item["placeholder"] is not None:require(sh.placeholder_format.idx==item["placeholder"],"placeholder lost")
        for visual in r["visuals"]:
            sh=shapes[visual["shape_id"]]
            if visual["kind"]=="table":
                got=[[c.text for c in row.cells] for row in sh.table.rows]
                require(got==visual["matrix"],"native table changed")
            else:require(hashlib.sha256(sh.image.blob).hexdigest()==visual["embedded_sha256"],"figure content mismatch")
        rundown.append({"page":i,"start":seconds,"end":seconds+r["seconds"],"title":r["title"],"notes":r["notes"],"credit":r["credit"],"boundary":r["uncertainty"]})
        seconds+=r["seconds"]
    write_csv(out/"rundown.csv",rundown,["page","start","end","title","notes","credit","boundary"])
    write_text(out/"page_sources.json",dump(results))
    narrative=["# "+cfg["audience"],""]
    for e in rundown:narrative.extend([f"## {e['page']} · {e['title']} ({e['start']}–{e['end']} s)","",e["notes"],"",e["credit"],"",e["boundary"],""])
    write_text(out/"speaker_notes.md","\n".join(narrative)+"\n")
    pdf=preview(path,out,results,cfg,warnings)
    return {"status":"needs_review" if warnings else "ok","warnings":warnings,"pages":len(results),"duration_seconds":duration,
            "template_sha256":sha(theme) if theme else None,"paper_sha256":sha(paper),"example_pages_removed":removed,"preview":pdf}
if __name__=="__main__":
    main(run,EXAMPLE,"Plan an evidence-based talk with native slides, verified quotes, tables and notes")
