"""Measure target placeholders, solve a slide's free area, and inspect the written presentation."""
import sys
sys.dont_write_bytecode=True
import math,io,copy,unicodedata,hashlib,collections,re
from pathlib import Path
from caseio import require,sha,write_text,dump,read_json
from office import read_package,slide_sequence,one_link,size,related,NS,tag,xml,render
U=914400
TITLE={"TITLE","CENTER_TITLE","VERTICAL_TITLE"}
FOOT={"SLIDE_NUMBER","FOOTER","DATE","HEADER"}
BODY={"BODY","OBJECT","PICTURE","TABLE","CHART","VERTICAL_BODY","VERTICAL_OBJECT","SUBTITLE"}

def presentation(p):
    try:
        from pptx import Presentation
    except ImportError as e:raise ValueError("install python-pptx 1.0.2 (and its dependencies)") from e
    return Presentation(str(p)) if p else Presentation()

def rect(shape):
    vals=(shape.left,shape.top,shape.width,shape.height)
    return tuple(int(v) for v in vals) if all(v is not None for v in vals) else None
def inch(box):
    return [round(v/U,5) for v in box] if box is not None else None
def emu(values):
    require(len(values)==4 and all(type(v) in (int,float) and math.isfinite(v) for v in values),"four finite inch values required")
    return tuple(round(x*U) for x in values)
def kind(shape):
    return str(shape.placeholder_format.type).split(" (")[0] if shape.is_placeholder else None
def x2(r):return r[0]+r[2]
def y2(r):return r[1]+r[3]
def inside(a,b,tol=1):
    return a[0]>=b[0]-tol and a[1]>=b[1]-tol and x2(a)<=x2(b)+tol and y2(a)<=y2(b)+tol
def intersect(a,b):
    return min(x2(a),x2(b))>max(a[0],b[0]) and min(y2(a),y2(b))>max(a[1],b[1])
def clip(a,b):
    x,y=max(a[0],b[0]),max(a[1],b[1])
    return x,y,max(0,min(x2(a),x2(b))-x),max(0,min(y2(a),y2(b))-y)
def envelope(boxes):
    require(boxes,"empty rectangle set")
    x=min(b[0] for b in boxes);y=min(b[1] for b in boxes)
    return x,y,max(x2(b) for b in boxes)-x,max(y2(b) for b in boxes)-y
def rotated(box,deg):
    if not deg:return box
    theta=math.radians(deg)
    a,b=abs(math.cos(theta)),abs(math.sin(theta))
    w,h=box[2]*a+box[3]*b,box[2]*b+box[3]*a
    return (math.floor(box[0]+(box[2]-w)/2),math.floor(box[1]+(box[3]-h)/2),math.ceil(w),math.ceil(h))
def canvas(p):return (0,0,int(p.slide_width),int(p.slide_height))

def free(area,blocks,gutter=0):
    """Search rectangles defined by actual obstacle edges. Preserve the largest usable area."""
    blockers=[]
    for a,b,c,d in blocks:
        q=clip((a-gutter,b-gutter,c+2*gutter,d+2*gutter),area)
        if q[2] and q[3]:blockers.append(q)
    if not blockers:return area
    xs=sorted({area[0],x2(area)}|{v for q in blockers for v in (q[0],x2(q))})
    require(len(xs)<240,"too many reserved boxes; group nearby decorations")
    best=None;rank=0
    for i,left in enumerate(xs):
        for right in xs[i+1:]:
            starts=sorted((q[1],y2(q)) for q in blockers if q[0]<right and x2(q)>left)
            y=area[1]
            for upper,lower in starts+[(y2(area),y2(area))]:
                if upper>y:
                    w=right-left;h=upper-y
                    score=w*h
                    if score>rank:best=(left,y,w,h);rank=score
                y=max(y,lower)
    require(best is not None,"template leaves no unoccupied rectangle")
    return best

def layout_rows(p):
    rows=[]
    for mi,master in enumerate(p.slide_masters):
        for li,lay in enumerate(master.slide_layouts):
            items=[dict(idx=s.placeholder_format.idx,kind=kind(s),bounds=inch(rect(s))) for s in lay.placeholders]
            rows.append({"master":mi,"layout":li,"name":lay.name,"part":str(lay.part.partname).lstrip("/"),"placeholders":items})
    return rows
def select(p,opt):
    mi=opt.get("master",0);li=opt.get("layout",1)
    require(type(mi) is int and 0<=mi<len(p.slide_masters),"invalid master index, inspect layouts.json")
    available=p.slide_masters[mi].slide_layouts
    if isinstance(li,str):
        hits=[j for j,s in enumerate(available) if s.name==li]
        require(len(hits)==1,"layout name not unique or missing")
        li=hits[0]
    require(type(li) is int and 0<=li<len(available),"invalid layout index, inspect layouts.json")
    return available[li]

def slots(p,lay,opt,has_title=True):
    page=canvas(p);_,_,W,H=page
    pad=round(min(W,H)*.042);gap=round(.075*U)
    margin=opt.get("margins")
    if margin is not None:
        l,t,r,b=emu(margin);require(min(l,t,r,b)>=0,"negative margin")
        inner=(l,t,W-l-r,H-t-b)
    else:
        inner=(pad,pad,W-2*pad,H-2*pad)
    require(min(inner[2:])>0,"margins consume canvas")
    blocks=[emu(b) for b in opt.get("reserve",[])]
    require(all(min(b[2:])>0 and inside(b,page) for b in blocks),"invalid reserved area")
    # Ignore decorative backgrounds that cover the canvas. Reserve visible edge ornaments.
    if opt.get("detect_bands",True):
        for collection in [lay.shapes,lay.slide_master.shapes]:
            for sh in collection:
                u=rect(sh)
                if not u or min(u[2:])<=0:continue
                if sh.is_placeholder:
                    if kind(sh) in FOOT and u[1]>=.72*H:
                        blocks.append((0,u[1],W,u[3]))
                    continue
                u=clip(u,page)
                if min(u[2:])<=0 or u[2]*u[3]>.54*W*H:continue
                if u[2]>.52*W and u[3]<.3*H and (u[1]<.2*H or y2(u)>.80*H):
                    blocks.append((0,u[1],W,u[3]))
                elif u[3]>.55*H and u[2]<.28*W and (u[0]<.15*W or x2(u)>.85*W):blocks.append((u[0],0,u[2],H))
                elif u[3]>.025*H and u[2]>.025*W and (u[1]<.21*H or y2(u)>.78*H or u[0]<.09*W or x2(u)>.91*W):
                    blocks.append(u)
    placeholders=[s for s in lay.placeholders if rect(s) and min(rect(s)[2:])>0]
    titles=[s for s in lay.placeholders if kind(s) in TITLE]
    bodies=[s for s in placeholders if kind(s) in BODY]
    chosen_title=titles[0] if titles else None
    if "title_idx" in opt:
        chosen_title=next((s for s in lay.placeholders if s.placeholder_format.idx==opt["title_idx"]),None)
        require(chosen_title is not None,"missing target title placeholder")
    title=None
    if has_title:
        original=rect(chosen_title) if chosen_title is not None else None
        if opt.get("title_box"):
            title=emu(opt["title_box"]);require(inside(title,page) and min(title[2:])>0 and not any(intersect(title,r) for r in blocks),"invalid title_box")
        elif original and original[3]>.25*U and inside(original,page) and not any(intersect(original,r) for r in blocks) and original[2]>.3*W:
            title=original
        else:
            best=free(inner,blocks,gap);height=min(round(.9*U),round(best[3]*.21))
            title=best[0],best[1],best[2],height
    reserved=blocks+([title] if title else [])
    if opt.get("content_box"):
        area=emu(opt["content_box"])
        require(inside(area,page) and not any(intersect(area,r) for r in reserved),"explicit content_box conflicts with page or protected element")
    else:
        area=free(inner,reserved,gap)
        if opt.get("follow_body",True) and bodies:
            bounds=clip(envelope([rect(s) for s in bodies]),inner)
            if min(bounds[2:])>0:
                try:
                    candidate=free(bounds,reserved,gap)
                    if candidate[2]*candidate[3]>=.53*area[2]*area[3]:area=candidate
                except ValueError:pass
    require(area[2]>=U and area[3]>.36*U,"no legible content area")
    return title,area,blocks,chosen_title,bodies

def notes(s):
    if not s.has_notes_slide:return ""
    frame=s.notes_slide.notes_text_frame
    return frame.text if frame else ""
def word_units(s):
    n=0.0
    for c in s:
        if unicodedata.combining(c):continue
        if unicodedata.east_asian_width(c) in ("W","F"):n+=1
        elif c in " il.,':;!|":n+=.29
        elif c in "MW%@":n+=.89
        elif c.isupper():n+=.68
        else:n+=.54
    return n

def validate_ppt(dest,expected,expected_canvas):
    data=read_package(dest);parts=slide_sequence(data)
    require(size(data)==expected_canvas and len(parts)==len(expected),"wrong slide count or page dimensions")
    result=[]
    for i,(part,entry) in enumerate(zip(parts,expected),1):
        lay=one_link(data,part,"slideLayout");master=one_link(data,lay,"slideMaster");theme=one_link(data,master,"theme")
        require(lay==entry["layout_part"],"layout relationship lost on page "+str(i))
        for node in (part,lay,master):
            require(all(ext or target in data for _,target,ext in related(data,node).values()),"broken internal relationship on page "+str(i))
        result.append({"page":i,"part":part,"layout":lay,"master":master,"theme":theme,
                       "layout_sha256":hashlib.sha256(data[lay]).hexdigest(),"theme_sha256":hashlib.sha256(data[theme]).hexdigest()})
    return result

def preview(dest,out,pages,cfg,issues):
    report=render(dest,len(pages),cfg.get("render",True),cfg.get("require_pdf",False))
    if report["render"]!="page_count_checked":issues.append("inspect exported slides: "+report["render"])
    else:
        reads=read_json(out/"pdf_readback.json")
        normalize=lambda t:re.sub(r"[\s\u00ad\u200b]+","",t)
        checks=[]
        for i,(r,row) in enumerate(zip(reads,pages),1):
            text=normalize(r["text"])
            need=[x for x in row.get("must_show",[]) if x.strip()]
            missing=[s for s in need if normalize(s) not in text]
            if missing:issues.append(f"page {i} needs visual inspection, {len(missing)} strings not found in PDF text")
            checks.append({"page":i,"searched":len(need),"missing":missing})
        write_text(out/"render_check.json",dump(checks))
    return report
