"""Render a reviewed, self-contained SVG. Source remains available on export failure."""
import sys
sys.dont_write_bytecode=True
import io,shutil,tempfile,subprocess,struct,re
from pathlib import Path
from xml.etree import ElementTree as ET
from caseio import require,sha

def internal(content):
    require(b"<!DOCTYPE" not in content.upper() and b"<!ENTITY" not in content.upper(),"unsupported SVG declarations")
    root=ET.fromstring(content)
    require(root.tag.split("}")[-1]=="svg","expected SVG root")
    for el in root.iter():
        require(el.tag.split("}")[-1].lower() not in ("script","foreignobject","iframe","audio","video"),"use static SVG content")
        for key,v in el.attrib.items():
            attr=key.split("}")[-1].lower()
            require(not attr.startswith("on") and attr!="base","unsupported interactive content")
            if attr=="href":
                require(v.startswith(("#","data:image/png;base64,","data:image/jpeg;base64,")),"embed local assets before rendering")
        for v in list(el.attrib.values())+[el.text or ""]:
            require("@import" not in v.lower() and all(m.group(1).strip(" \t\"'").startswith("#") for m in re.finditer(r"url\s*\(([^)]+)\)",v,re.I)),"unsupported resource in SVG")
    return root

def render_once(path,fmt,engine,content):
    if engine=="resvg":
        try:import resvg_py
        except ImportError as e:raise OSError("no resvg") from e
        return resvg_py.svg_to_bytes(svg_string=content.decode("utf8"),font_family="Arial",sans_serif_family="Arial")
    if engine=="cairosvg":
        try:import cairosvg
        except ImportError as e:raise OSError("no CairoSVG") from e
        fn=cairosvg.svg2png if fmt=="png" else cairosvg.svg2pdf
        return fn(bytestring=content)
    if engine=="inkscape":
        tool=shutil.which("inkscape")
        if not tool:raise OSError("no Inkscape")
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);src=d/"chart.svg";dest=d/("out."+fmt)
            src.write_bytes(content)
            p=subprocess.run([tool,str(src),"--export-type="+fmt,"--export-filename="+str(dest)],cwd=d,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=65)
            require(p.returncode==0 and dest.exists(),"Inkscape export failed")
            return dest.read_bytes()
    raise ValueError("unknown renderer")

def export_svg(path,fmt):
    require(fmt in ("png","pdf"),"PNG and PDF export only")
    dest=path.with_suffix("."+fmt);require(not dest.exists(),"export would overwrite a file")
    content=path.read_bytes();internal(content)
    failures=[]
    for engine in (["resvg","cairosvg","inkscape"] if fmt=="png" else ["cairosvg","inkscape"]):
        try:
            buf=render_once(path,fmt,engine,content)
            require(isinstance(buf,bytes) and len(buf)>80,"empty render")
            record={"file":dest.name,"engine":engine,"format":fmt}
            if fmt=="png":
                require(buf[:8]==b"\x89PNG\r\n\x1a\n","wrong PNG header")
                w,h=struct.unpack(">II",buf[16:24]);require(w*h>0,"empty canvas")
                record["pixels"]=[w,h]
                try:
                    from PIL import Image,ImageChops
                    with Image.open(io.BytesIO(buf)) as im:
                        a=im.convert("RGBA")
                        bg=Image.new("RGBA",a.size,"white");bg.alpha_composite(a)
                        bounds=ImageChops.difference(bg.convert("RGB"),Image.new("RGB",a.size,"white")).getbbox()
                        require(bounds,"blank PNG, check fonts and viewBox")
                        record["nonwhite_box"]=list(bounds)
                except ImportError:record["review"]="inspect pixels manually"
            else:
                require(buf.startswith(b"%PDF-") and b"%%EOF" in buf[-1024:],"invalid PDF document")
            with dest.open("xb") as f:f.write(buf)
            record["sha256"]=sha(dest)
            return record
        except (ImportError,OSError,ValueError,TypeError,RuntimeError,subprocess.TimeoutExpired) as exc:
            failures.append(engine+" "+type(exc).__name__)
    raise ValueError("unavailable "+fmt+": "+", ".join(failures))
