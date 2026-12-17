"""Presentation package helpers for ordinary, unencrypted PPTX files."""
import sys
sys.dont_write_bytecode=True
import io, os, posixpath, shutil, subprocess, tempfile, zipfile, hashlib
from pathlib import Path
from urllib.parse import unquote
import xml.etree.ElementTree as ET
from caseio import require, sha, dump, write_text

NS={"p":"http://schemas.openxmlformats.org/presentationml/2006/main",
    "a":"http://schemas.openxmlformats.org/drawingml/2006/main",
    "r":"http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "z":"http://schemas.openxmlformats.org/package/2006/relationships",
    "ct":"http://schemas.openxmlformats.org/package/2006/content-types"}

def tag(s):
    p,n=s.split(":",1)
    return "{"+NS[p]+"}"+n

def rels(name):
    d,n=posixpath.split(name)
    return posixpath.join(d,"_rels",n+".rels")

def resolve(part,target):
    target=unquote(target.split("#")[0])
    name=posixpath.normpath(target[1:] if target.startswith("/") else posixpath.join(posixpath.dirname(part),target))
    require(name not in ("",".","..") and not name.startswith(("../","/")) and "\\" not in name,"bad package link")
    return name

def xml(data):
    require(b"<!DOCTYPE" not in data.upper(),"unsupported document type")
    return ET.fromstring(data)

def read_package(path):
    require(Path(path).suffix.lower()==".pptx","use an unsigned, ordinary PPTX file")
    with zipfile.ZipFile(path,"r") as z:
        seq=z.infolist()
        require(len(seq)<=15000 and sum(i.file_size for i in seq)<=800*1024**2,"split the deck before processing")
        require(all(i.file_size<=160*1024**2 and not i.flag_bits&1 for i in seq),"oversize or protected entry")
        names=[n.filename for n in seq if not n.is_dir()]
        require(len(set(names))==len(names) and all(posixpath.normpath(n)==n and not n.startswith(("/","../")) and "\\" not in n for n in names),"ambiguous package names")
        require(all(not n.lower().startswith("_xmlsignatures/") and not n.lower().endswith("vbaproject.bin") for n in names),"signed or macro-enabled package")
        data={n:z.read(n) for n in names}
    require(all(n in data for n in ["[Content_Types].xml","ppt/presentation.xml","ppt/_rels/presentation.xml.rels"]),"missing presentation parts")
    return data

def related(data,part):
    if rels(part) not in data: return {}
    links=xml(data[rels(part)])
    out={}
    for r in links:
        ident=r.get("Id")
        require(ident and ident not in out,"duplicate relationship id")
        ext=r.get("TargetMode")=="External"
        path=r.get("Target") if ext else resolve(part,r.get("Target",""))
        out[ident]=(r.get("Type","").rsplit("/",1)[-1],path,ext)
    return out

def slide_sequence(data):
    part="ppt/presentation.xml"
    p=xml(data[part]); rel=related(data,part); out=[]
    for ref in p.findall("./p:sldIdLst/p:sldId",NS):
        k=ref.get(tag("r:id"))
        require(k in rel and rel[k][0]=="slide" and not rel[k][2],"invalid slide relationship")
        dest=rel[k][1]; require(dest in data,"missing slide")
        out.append(dest)
    require(len(set(out))==len(out),"slide appears twice")
    return out

def size(data):
    node=xml(data["ppt/presentation.xml"]).find("p:sldSz",NS)
    require(node is not None,"missing slide dimensions")
    wh=tuple(int(node.get(k,"0")) for k in ("cx","cy"))
    require(min(wh)>0,"invalid slide dimensions")
    return wh

def write_package(data,path):
    with zipfile.ZipFile(path,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name,b in data.items():
            item=zipfile.ZipInfo(name,(2025,1,1,0,0,0))
            item.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(item,b)
    new=read_package(path)
    require(data.keys()==new.keys() and all(new[k]==v for k,v in data.items()),"write/readback mismatch")
    require(slide_sequence(new)==slide_sequence(data),"slide order changed")
    return new

def one_link(data,part,kind):
    paths=[path for typ,path,ext in related(data,part).values() if typ==kind and not ext]
    require(len(paths)==1 and paths[0] in data,"missing or ambiguous "+kind)
    return paths[0]

def shape_id(node):
    for p in ("p:nvSpPr","p:nvCxnSpPr","p:nvPicPr","p:nvGrpSpPr","p:nvGraphicFramePr"):
        ref=node.find(p+"/p:cNvPr",NS)
        if ref is not None: return ref.get("id")
    return None

def inspect_slide(content):
    result=[]
    for sh in xml(content).iter():
        ident=shape_id(sh)
        if ident is None: continue
        row={"shape_id":ident,"type":sh.tag.split("}")[-1]}
        if sh.tag==tag("p:grpSp"):
            row["note"]="group, inspect descendants"
        else:
            channels=sh.findall("p:txBody/a:p",NS)
            if channels: row["paragraphs"]=["".join(x.text or "" for x in p.iter(tag("a:t"))) for p in channels]
            tbl=sh.find("./a:graphic/a:graphicData/a:tbl",NS)
            if tbl is not None:
                row["table"]=[["".join(t.text or "" for t in tc.iter(tag("a:t"))) for tc in tr.findall("a:tc",NS)] for tr in tbl.findall("a:tr",NS)]
        result.append(row)
    return result

def render(path,slides,enabled,strict=False):
    if not enabled: return {"render":"not_requested"}
    exe=shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        require(not strict,"LibreOffice missing; render separately")
        return {"render":"unavailable"}
    with tempfile.TemporaryDirectory() as td:
        base=Path(td)
        args=[exe,"-env:UserInstallation="+(base/"profile").resolve().as_uri(),"--headless","--convert-to","pdf:impress_pdf_Export","--outdir",td,str(path.resolve())]
        try:
            p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=150,check=False)
            pdf=base/(path.stem+".pdf")
            require(p.returncode==0 and pdf.exists() and pdf.read_bytes().startswith(b"%PDF"),"PDF export failed")
            dest=path.with_suffix(".pdf")
            require(not dest.exists(),"PDF already present")
            shutil.copyfile(pdf,dest)
        except (OSError,ValueError,subprocess.TimeoutExpired) as e:
            if strict: raise
            return {"render":"failed","reason":str(e)[:150]}
        try:
            from contextlib import redirect_stdout
            with redirect_stdout(sys.stderr):
                try: import pymupdf as fitz
                except ImportError: import fitz
            with fitz.open(dest) as doc:
                require(len(doc)==slides,"PDF page count differs; check hidden slides")
                pages=[]
                for page in doc:
                    content=page.get_text()
                    pages.append({"slide":page.number+1,"extractable_characters":len(content),"text":content[:10000]})
                    if len(doc)<=50:
                        page.get_pixmap(matrix=fitz.Matrix(1.15,1.15),alpha=False).save(str(path.parent/("page-%03d.png"%(page.number+1))))
                write_text(path.parent/"pdf_readback.json",dump(pages))
            return {"render":"page_count_checked","pages":slides,"manual_review":"Inspect images for clipping, fonts, overlap and crop."}
        except (ImportError,AttributeError,RuntimeError,ValueError) as e:
            if strict: raise
            return {"render":"exported_unverified","reason":str(e)[:140]}
