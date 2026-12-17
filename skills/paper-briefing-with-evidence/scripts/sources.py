"""Build evidence locations from the actual source files and excerpt geometry."""
import sys
sys.dont_write_bytecode=True
import re,io,csv,hashlib,unicodedata,contextlib
from pathlib import Path
from caseio import child,sha,write_text,dump,require,table,info,canonical,pos

def pdf_engine():
    try:
        with contextlib.redirect_stdout(sys.stderr):
            try:import pymupdf as fitz
            except ImportError:import fitz
    except ImportError as e:raise ValueError("install PyMuPDF to inspect or crop a source PDF") from e
    return fitz

def norm(s):
    return "".join(unicodedata.normalize("NFC",s).replace("\u00ad","").split())

def extract(p,page):
    if p.suffix.lower()==".pdf":
        fitz=pdf_engine()
        with fitz.open(p) as doc:
            require(type(page) is int and 1<=page<=len(doc),"provide a 1-based PDF page")
            return doc[page-1].get_text()
    if p.suffix.lower() in (".md",".txt",".csv",".tsv",".json"):
        return p.read_text(encoding="utf-8-sig")
    raise ValueError("use readable PDF or UTF-8 evidence, with a verified transcription for scanned originals")

def index_document(path,out):
    if path.suffix.lower()==".pdf":
        fitz=pdf_engine()
        with fitz.open(path) as doc:
            require(len(doc)>0,"empty PDF")
            for page in doc:
                s=page.get_text()
                write_text(out/("source-%04d.txt"%(page.number+1)),s)
                yield {"page":page.number+1,"characters":len(s),"snippet":s[:300],"needs_visual_check":len(s.strip())<70}
    else:
        s=extract(path,None);write_text(out/"source-0001.txt",s)
        for n,line in enumerate(s.splitlines(),1):
            if line.startswith("#") or not n%50 or n==1:yield {"line":n,"sample":line[:190]}

def locate(root,entry,default,cache):
    source=entry.get("file",default);file=child(root,source);page=entry.get("page")
    where=entry["locator"];quote=entry.get("quote","")
    require(isinstance(where,str) and where.strip(),"include article, section, figure number or table cells")
    data={"file":source,"sha256":sha(file),"locator":where,"page":page}
    if quote:
        key=(source,page)
        if key not in cache:cache[key]=extract(file,page)
        whole=cache[key];s=norm(whole);pattern=norm(quote)
        require(pattern and pattern in s,"quote not found in "+str(where))
        at=s.index(pattern);count=s.count(pattern)
        data.update(quote=quote,normalized_offset=at,matches=count,verification="source excerpt located")
    else:
        require(entry.get("visual_basis"),"use a real quotation or document the visually checked evidence")
        if file.suffix.lower()==".pdf":extract(file,page)
        data.update(verification="manual visual citation",basis=entry["visual_basis"])
    return data

def source_picture(root,spec):
    path=child(root,spec["file"]);record={"file":spec["file"],"original_sha256":sha(path),"caption":spec["caption"],"locator":spec["locator"]}
    require(spec["caption"].strip() and spec["locator"].strip(),"supply figure number, caption and source")
    if path.suffix.lower()==".pdf":
        fitz=pdf_engine();box=spec["clip_pt"];page_no=spec["page"]
        with fitz.open(path) as doc:
            require(type(page_no) is int and 1<=page_no<=len(doc),"invalid figure page")
            page=doc[page_no-1]
            require(page.rotation==0,"check page rotation in a reference copy before cropping")
            clip=fitz.Rect(*box)
            require(not clip.is_empty and page.rect.contains(clip),"figure clip must remain inside page")
            dpi=spec.get("dpi",216);require(type(dpi) is int and 100<=dpi<=600,"set a reasonable figure DPI")
            require(clip.width*clip.height*(dpi/72)**2<=40000000,"select a smaller crop")
            buf=page.get_pixmap(clip=clip,dpi=dpi,alpha=False).tobytes("png")
            record.update(page=page_no,clip_pt=box,dpi=dpi)
    else:
        require(path.suffix.lower() in (".png",".jpg",".jpeg"),"supply PNG, JPEG or a PDF crop")
        buf=path.read_bytes()
    try:from PIL import Image
    except ImportError as e:raise ValueError("Pillow is required for reading figure dimensions") from e
    with Image.open(io.BytesIO(buf)) as im:
        require(getattr(im,"n_frames",1)==1 and im.getexif().get(274,1)==1,"use a verified single, correctly oriented frame")
        record["pixels"]=list(im.size)
    record.update(embedded_sha256=hashlib.sha256(buf).hexdigest())
    return buf,record

def source_table(root,spec):
    data,meta=table(root,spec["source"])
    cols=spec.get("columns",meta["columns"])
    require(isinstance(cols,list) and 0<len(cols)<=12 and len(set(cols))==len(cols) and all(k in meta["columns"] for k in cols),"invalid source columns")
    rows=spec.get("rows",list(range(1,len(data)+1)))
    require(0<len(rows)<=22 and len(set(rows))==len(rows) and all(type(k) is int and 1<=k<=len(data) for k in rows),"provide 1-based data row numbers, no header")
    matrix=[cols]+[[data[i-1][k] for k in cols] for i in rows]
    require(all(not re.search(r"[\r\n\x00-\x08]",item) for row in matrix for item in row),"reflow multiline cells before transfer")
    require(spec.get("caption") and spec.get("locator"),"table caption and locator are required")
    record={"source":info(meta),"columns":cols,"data_rows":rows,"positions":[pos(meta,i-1) for i in rows],"matrix":matrix,
            "caption":spec["caption"],"locator":spec["locator"]}
    return matrix,record
