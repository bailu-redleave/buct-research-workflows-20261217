"""Typeset supplied scientific labels inside authorized image rectangles."""
import sys
sys.dont_write_bytecode = True
import math, os, re, io, hashlib, base64, unicodedata, functools, shutil, subprocess
from pathlib import Path
from collections import Counter
from html import escape
from caseio import main,require,child,sha,dump,write_text

EXAMPLE={"source":"panel.png","language":"both","max_px":29,"min_px":15,"background":"auto",
 "labels":[{"id":"axis","box":[14,30,266,132],"zh":"电压 (mV)","en":"Voltage (mV)","source":"approved legend, row 1"}],
 "protected":[[285,0,340,150]],"editable":True}

def libraries():
    try:
        from PIL import Image,ImageDraw,ImageFont,ImageColor,ImageChops
        return Image,ImageDraw,ImageFont,ImageColor,ImageChops
    except ImportError as e:raise ValueError("Install Pillow for image processing") from e

def rect(v,w,h):
    require(isinstance(v,list) and len(v)==4 and all(type(x) is int for x in v),"boxes use integer [left,top,right,bottom]")
    a,b,c,d=v;require(0<=a<c<=w and 0<=b<d<=h,"box outside canvas")
    return tuple(v)

def overlap(a,b):
    return a[0]<b[2] and a[2]>b[0] and a[1]<b[3] and a[3]>b[1]

def atomic(text):
    # A number, uncertainty, exponent and unit stay together on one line.
    pattern=r"(?:[pPqrRnN]\s*(?:<=|>=|[<>=≤≥≈])\s*)?(?:[+\-−]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+\-−]?\d+)?)(?:\s*±\s*\d+(?:\.\d+)?)?(?:\s*[×x·]\s*10(?:\^[+\-−]?\d+|[⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹]+))?(?:\s*(?:[%‰°℃]|[kMGTcmunpµμ]?(?:mol|Hz|Pa|cal|m|L|l|s|g|W|A|V|N|J|K|F|h|d|Ω|eV|°C))(?:[/·\s](?:[a-zA-ZµμΩ]+)(?:[⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹]+|\^[+\-−]?\d+)?)?(?:[⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹]+)?(?![a-zA-Z]))?"
    rx=re.compile(pattern+r"|\([^()\n]{1,45}\)|（[^（）\n]{1,45}）|[A-Za-zΑ-ωμµ][A-Za-z0-9Α-ωμµ₂₀₁₃₄₅₆₇₈₉⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹/_·\-]*|\s+|.",re.UNICODE)
    out=[]
    for m in rx.finditer(text):
        token=m.group()
        if out and (token in ",.;:!?，。！？；：、)]）" or unicodedata.combining(token[0])):out[-1]+=token
        else:out.append(token)
    require("".join(out)==text,"tokenization lost characters")
    return out

def select_text(item,lang):
    if item.get("shared") is True:
        fields=[("shared",item.get("text"))]
    else:
        require(lang in ("zh","en","both","en-zh"),"set language to zh, en, both, or en-zh")
        which={"zh":["zh"],"en":["en"],"both":["zh","en"],"en-zh":["en","zh"]}[lang]
        fields=[(k,item.get(k)) for k in which]
    require(all(isinstance(v,str) and v.strip() and len(v)<=600 and "\r" not in v for k,v in fields),"missing, excessive or ambiguous approved text")
    if len(fields)==2 and fields[0][1]==fields[1][1]:
        require(item.get("allow_identical") is True,"identical bilingual strings require an explicit shared-label decision")
    return fields

def choices(root,userfont):
    if userfont:
        yield str(child(root,userfont));return
    for k in ("NotoSansCJK-Regular.ttc","NotoSansCJKsc-Regular.otf","SourceHanSansSC-Regular.otf","msyh.ttc","arial.ttf","DejaVuSans.ttf","Arial Unicode.ttf"):
        yield k
    for d in ("/usr/share/fonts","/usr/local/share/fonts","/System/Library/Fonts","/Library/Fonts",str(Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts")):
        if not Path(d).is_dir():continue
        for pat in ("*CJK*Regular*","*HanSans*Regular*","*wqy*","*YaHei*","*DroidSansFallback*","*NotoSans*Regular*","*pingfang*","*simhei*"):
            for p in sorted(Path(d).rglob(pat)):
                if p.suffix.lower() in (".ttc",".ttf",".otf"):yield str(p)

@functools.lru_cache(maxsize=64)
def coverage(path,idx):
    try:
        from fontTools.ttLib import TTFont
        with TTFont(path,fontNumber=idx,lazy=True) as f:
            return set((f.getBestCmap() or {}).keys())
    except Exception:return None

def font_for(root,userfont,chars,idx=0):
    _,_,F,_,_=libraries()
    seen=set();best=None
    needed={c for c in chars if not c.isspace() and c not in "\u200b\ufeff"}
    for candidate in choices(root,userfont):
        try:f=F.truetype(candidate,20,index=idx)
        except (OSError,ValueError):continue
        path=str(f.path)
        if path in seen:continue
        seen.add(path); available=coverage(path,idx)
        if available is not None:missing={c for c in needed if ord(c) not in available}
        else:
            def glyph(c):
                m=f.getmask(c);return m.size,hashlib.sha256(bytes(m)).digest()
            absent=glyph(chr(0x10ffff))
            missing={c for c in needed if glyph(c)==absent or not f.getmask(c).getbbox()}
        if not missing:return path,idx,f.getname()[0],"cmap" if available else "glyph probe"
        if best is None or len(missing)<len(best):best=missing
    raise ValueError("no single font covers the requested characters: "+"".join(sorted(best or needed))[:36])

def wrap(text,font,width):
    lines=[]
    for para in text.split("\n"):
        require(para.strip(),"remove empty line or confirm its layout explicitly")
        tokens=atomic(para); buf=""
        for a in tokens:
            z=(buf+a).rstrip()
            b=font.getbbox(z)
            if max(b[2]-b[0],font.getlength(z))<=width:
                buf+=a;continue
            if not buf.strip():return None
            lines.append(buf.rstrip());buf=a.lstrip()
            box=font.getbbox(buf)
            if max(box[2]-box[0],font.getlength(buf))>width:return None
        if buf.strip():lines.append(buf.rstrip())
    if "".join("".join(lines).split())!="".join(text.split()):return None
    return lines

def fit(fields,font,box,high,low,pad):
    _,_,F,_,_=libraries()
    w=box[2]-box[0]-2*pad;h=box[3]-box[1]-2*pad
    require(all(type(x) is int for x in (high,low,pad)) and 6<=low<=high<=400 and pad>=0,"check font bounds and padding")
    for px in range(high,low-1,-1):
        f=F.truetype(font[0],px,index=font[1]);rows=[]
        for lang,s in fields:
            lines=wrap(s,f,w)
            if not lines:break
            for v in lines:rows.append((lang,v,f.getbbox(v)))
        else:
            gap=max(2,round(px*.20))
            total=sum(b[3]-b[1] for _,_,b in rows)+gap*(len(rows)-1)
            if total>h:continue
            y=box[1]+(box[3]-box[1]-total)//2
            plan=[]
            for lang,txt,b in rows:
                ww=b[2]-b[0];hh=b[3]-b[1]
                x=box[0]+(box[2]-box[0]-ww)//2
                plan.append((lang,txt,(x-b[0],y-b[1]),(x,y,x+ww,y+hh)))
                y+=hh+gap
            return f,px,plan
    raise ValueError("insufficient room at lower size bound; supply a larger approved box or approved line breaks")

def contrast(c,b):
    def lum(col):
        x=[v/255 for v in col[:3]]
        return sum(p*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4) for p,v in zip((.2126,.7152,.0722),x))
    a,d=sorted([lum(c),lum(b)])
    return (d+.05)/(a+.05)

def background(patch,spec,Color):
    if spec!="auto":return Color.getcolor(spec,"RGBA")
    w,h=patch.size
    edge=[patch.getpixel((x,y)) for x in range(w) for y in (0,h-1)]+[patch.getpixel((x,y)) for x in (0,w-1) for y in range(h)]
    c,count=Counter(edge).most_common(1)[0]
    require(count/len(edge)>=.93,"nonuniform or occupied border; provide an approved clean plate")
    return c

def run(root,cfg,out):
    Image,Draw,Font,Color,Chops=libraries()
    src=child(root,cfg["source"])
    with Image.open(src) as im:
        require(getattr(im,"n_frames",1)==1 and im.getexif().get(274,1)==1,"flatten orientation or select a frame explicitly")
        original=im.convert("RGBA");dpi=im.info.get("dpi")
    W,H=original.size
    items=cfg["labels"]; require(items and len(items)==len({v["id"] for v in items}),"provide distinct label ids")
    blocks=[rect(r,W,H) for r in cfg.get("protected",[])]
    permitted=[rect(x["box"],W,H) for x in items]
    base=original.copy();rendered=original.copy()
    changes=[];issues=[];layers=[];painted=[]
    plate=None
    if cfg.get("clean_plate"):
        with Image.open(child(root,cfg["clean_plate"])) as im:
            require(im.size==original.size,"clean plate size mismatch")
            plate=im.convert("RGBA")
    mask=Image.new("L",(W,H),0)
    for j,(item,box) in enumerate(zip(items,permitted)):
        row={"id":item["id"],"box":list(box),"source":item.get("source",""),"status":"held"}
        changes.append(row)
        try:
            require(row["source"],"record the glossary or correction source")
            require(not any(overlap(box,r) for r in blocks),"intersects protected content")
            require(not any(overlap(box,r) for k,r in enumerate(permitted) if j!=k),"overlapping label boxes")
            lang=item.get("language",cfg.get("language"));content=select_text(item,lang)
            if item.get("candidate"):
                from inset import review_patch
                original_patch=original.crop(box)
                revised,details=review_patch(root,item,(W,H),original_patch,box,content)
                require(not cfg.get("require_editable_text",False),"use typeset text instead of baked-in candidate lettering")
                base.paste(revised,box);rendered.paste(revised,box);mask.paste(255,box);painted.append(box)
                row.update(status="reviewed_crop",approved=dict(content),changed_from_input=True,editable_text=False,**details)
                continue
            font=font_for(root,item.get("font",cfg.get("font")),"".join(v for _,v in content),item.get("font_index",cfg.get("font_index",0)))
            f,px,lines=fit(content,font,box,item.get("max_px",cfg.get("max_px",32)),item.get("min_px",cfg.get("min_px",12)),item.get("pad",cfg.get("pad",4)))
            x0,y0,x1,y1=box; w=x1-x0;h=y1-y0
            patch=original.crop(box)
            if plate is not None:
                from inset import inset
                edge=item.get("inset_px",cfg.get("inset_px",0))
                clear=inset(patch,plate.crop(box),edge)
                row.update(inset_px=edge,clean_plate_sha256=sha(child(root,cfg["clean_plate"])))
            else:
                bg=background(patch,item.get("background",cfg.get("background","auto")),Color)
                clear=Image.new("RGBA",(w,h),bg)
            ink=Color.getcolor(item.get("color",cfg.get("color","#18344b")),"RGBA")
            require(ink[3]==255,"use opaque text")
            final=clear.copy(); line_evidence=[]; local_svg=[]
            for lng,txt,(x,y),bb in lines:
                target=(x-x0,y-y0)
                region=(bb[0]-x0,bb[1]-y0,bb[2]-x0,bb[3]-y0)
                require(region[0]>=0 and region[1]>=0 and region[2]<=w and region[3]<=h,"ink clipping")
                glyph=Image.new("L",(w,h),0);Draw.Draw(glyph).text(target,txt,font=f,fill=255)
                bounds=glyph.getbbox()
                require(bounds and glyph.getextrema()[1]>70,"line has no visible glyphs")
                require(bounds[0]>=region[0]-1 and bounds[1]>=region[1]-1 and bounds[2]<=region[2]+1 and bounds[3]<=region[3]+1,"invalid ink metrics")
                sample=clear.crop(bounds).convert("RGBA").resize((1,1)).getpixel((0,0))
                if sample[3]<255:
                    sample=Color.getcolor(cfg.get("view_background","#ffffff"),"RGBA")
                ratio=contrast(ink,sample)
                require(ratio>=float(cfg.get("min_contrast",3)),"contrast below requested limit")
                final.paste(ink,(0,0,w,h),glyph)
                delta=Chops.difference(final.crop(bounds),clear.crop(bounds))
                changed=sum(v>0 for v in list(delta.convert("RGB").convert("L").getdata()))
                require(changed>0 or delta.getchannel("A").getbbox(),"erased text line")
                xy=[bounds[0]+x0,bounds[1]+y0,bounds[2]+x0,bounds[3]+y0]
                line_evidence.append(dict(language=lng,text=txt,ink_box=xy,pixel_support=changed,contrast=round(ratio,3)))
                col="#%02x%02x%02x"%ink[:3]
                local_svg.append(f'<text x="{x}" y="{y+f.getmetrics()[0]}" fill="{col}" font-size="{px}" font-family="{escape(font[2],quote=True)}" xml:space="preserve">{escape(txt)}</text>')
            require(all(any(l["language"]==k for l in line_evidence) for k,v in content),"missing language line")
            for k,v in content:
                require("".join(v.split())=="".join("".join(l["text"] for l in line_evidence if l["language"]==k).split()),"text loss")
            base.paste(clear,box);rendered.paste(final,box);mask.paste(255,box);layers.extend(local_svg);painted.append(box)
            row.update(status="rendered",font=font[2],font_sha256=sha(Path(font[0])),font_check=font[3],px=px,
                       lines=line_evidence,approved=dict(content),changed_from_input=patch.tobytes()!=final.tobytes())
        except (ValueError,OSError,TypeError,KeyError) as exc:
            row["reason"]=str(exc)[:240];issues.append(str(item["id"])+" | "+row["reason"])
    path=out/"figure.png";kw={"dpi":dpi} if dpi and len(dpi)==2 and min(dpi)>0 else {}
    rendered.save(path,**kw)
    with Image.open(path) as im:proof=im.convert("RGBA")
    require(proof.tobytes()==rendered.tobytes(),"output pixel readback failed")
    diff=Chops.difference(proof,original)
    channels=diff.split();amount=channels[0]
    for c in channels[1:]:amount=Chops.lighter(amount,c)
    leak=Chops.multiply(amount,Chops.invert(mask))
    require(leak.getbbox() is None and all(proof.crop(r).tobytes()==original.crop(r).tobytes() for r in blocks),"protected pixel change")
    amount.save(out/"change_mask.png")
    write_text(out/"labels_check.json",dump(changes))
    if cfg.get("inspection_sheet",False):
        for idx,box in enumerate(permitted,1):
            a=original.crop(box);b=proof.crop(box);w,h=a.size
            require(w*h<=15000000,"crop too large for a review sheet")
            sheet=Image.new("RGBA",(w*3+8,h),(186,191,193,255))
            sheet.paste(a,(0,0));sheet.paste(b,(w+4,0))
            sheet.paste(amount.crop(box).point(lambda x:min(x*5,255)).convert("RGBA"),(2*w+8,0))
            sheet.save(out/("inspect-%03d.png"%idx))
    if cfg.get("editable",False):
        buf=io.BytesIO();base.save(buf,format="PNG")
        media=base64.b64encode(buf.getvalue()).decode("ascii")
        svg=[f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
             f'<image width="{W}" height="{H}" xlink:href="data:image/png;base64,{media}"/>',*layers,'</svg>']
        write_text(out/"labels.svg","\n".join(svg))
    return {"status":"partial" if issues else "ok","warnings":issues,"source_sha256":sha(src),"size":[W,H],
            "rendered":len(painted),"requested":len(items),"outside_changed_pixels":0,"protected_changed_pixels":0,
            "manually_reviewed_crops":sum(c["status"]=="reviewed_crop" for c in changes),"protected_regions":len(blocks),"changed_pixels":W*H-amount.histogram()[0],
            "review":"Compare letterforms, original content and labels_check. Raster readback alone is not OCR."}
if __name__=="__main__":
    main(run,EXAMPLE,"Render approved labels with per-line ink and protected-pixel checks")
