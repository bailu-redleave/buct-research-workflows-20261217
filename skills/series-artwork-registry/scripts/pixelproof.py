"""Prove each requested object's visible contribution with the same SVG renderer as the final PNG."""
import sys
sys.dont_write_bytecode=True
import io,copy,re,subprocess
from xml.etree import ElementTree as ET
from caseio import require,sha
from vector import render_once

def rgba(path_or_buffer,background):
    try:from PIL import Image
    except ImportError as e:raise ValueError("install Pillow to check images") from e
    with Image.open(path_or_buffer) as im:
        require(im.width*im.height<=16000000,"downsample the comparison copy to at most 16 megapixels")
        canvas=Image.new("RGBA",im.size,background);canvas.alpha_composite(im.convert("RGBA"))
        return canvas.convert("RGB")
def difference(actual,alternate,threshold):
    try:from PIL import ImageChops
    except ImportError as e:raise ValueError("install Pillow to compare pixels") from e
    require(actual.size==alternate.size,"canvas size changed between renders")
    r,g,b=ImageChops.difference(actual,alternate).split()
    magnitude=ImageChops.lighter(r,ImageChops.lighter(g,b))
    mask=magnitude.point([0 if v<threshold else 255 for v in range(256)])
    return mask,mask.histogram()[255],mask.getbbox()
def visible_color(actual,mask,color,tolerance):
    try:from PIL import Image,ImageChops
    except ImportError as e:raise ValueError("install Pillow to inspect colors") from e
    flat=Image.new("RGB",actual.size,color)
    far=difference(actual,flat,tolerance+1)[0]
    return ImageChops.subtract(mask,far).histogram()[255]
def object_proof(svgpath,preview,requests,background="#ffffff"):
    require(isinstance(requests,list) and 1<=len(requests)<=40,"choose 1 to 40 rendered objects per proof")
    require(isinstance(background,str) and re.fullmatch(r"#[0-9a-fA-F]{6}",background),"declare the final solid viewing background")
    png=svgpath.with_suffix(".png")
    require(preview and png.is_file() and sha(png)==preview["sha256"],"no verified PNG to inspect")
    try:import PIL
    except ImportError as e:raise ValueError("install Pillow for pixel checks") from e
    content=svgpath.read_bytes();scene=ET.fromstring(content)
    actual=rgba(png,background);nodes={n.get("id"):n for n in scene.iter() if n.get("id")}
    engine=preview["engine"];recheck=rgba(io.BytesIO(render_once(svgpath,"png",engine,content)),background)
    require(difference(actual,recheck,1)[1]==0,"renderer output is not repeatable")
    results=[];seen=set()
    for request in requests:
        r={"id":request} if isinstance(request,str) else request
        key=r["id"];require(key in nodes and key not in seen,"unknown or repeated witness target "+str(key));seen.add(key)
        require(set(r)<={"id","min_pixels","contrast","color","tolerance","min_color_pixels","within"},"unknown proof condition")
        minimum=r.get("min_pixels",1);contrast=r.get("contrast",5)
        require(type(minimum) is int and minimum>0 and type(contrast) is int and 1<=contrast<=255,"bad visibility thresholds")
        n=nodes[key];prev=dict(n.attrib)
        try:
            # Mutate only an in-memory copy. A repeat render never gets delivered.
            n.set("display","none");n.set("style",n.get("style","").rstrip(";")+";display:none!important")
            hidden=ET.tostring(scene,encoding="utf-8",xml_declaration=True)
        finally:
            n.attrib.clear();n.attrib.update(prev)
        alternate=rgba(io.BytesIO(render_once(svgpath,"png",engine,hidden)),background)
        mask,count,bounds=difference(actual,alternate,contrast)
        entry={"id":key,"visible_pixels":count,"bbox_px":list(bounds) if bounds else None,
               "min_pixels":minimum,"contrast":contrast,"background":background,"renderer":engine}
        flags=[]
        if count<minimum:flags.append("too few visibly different pixels")
        if "within" in r:
            x,y,u,v=r["within"]
            require(all(type(z) is int for z in (x,y,u,v)) and 0<=x<u<=actual.width and 0<=y<v<=actual.height,"bad expected pixel box")
            escaped=count-mask.crop((x,y,u,v)).histogram()[255]
            entry["outside_pixels"]=escaped
            if escaped:flags.append("visible change outside expected box")
        if "color" in r:
            color=r["color"];tol=r.get("tolerance",3);minimum_color=r.get("min_color_pixels",1)
            require(re.fullmatch(r"#[0-9A-Fa-f]{6}",color) and type(tol) is int and 0<=tol<=48,"use hex and a narrow tolerance")
            require(type(minimum_color) is int and minimum_color>0,"specify a positive number of color pixels")
            matches=visible_color(actual,mask,color,tol)
            entry.update(color=color,color_pixels=matches,tolerance=tol,min_color_pixels=minimum_color)
            if matches<minimum_color:flags.append("target color absent or too rare on the visible object")
        else:require(not (set(r)&{"min_color_pixels","tolerance"}),"color thresholds require a target color")
        entry["flags"]=flags;entry["passed"]=not flags;results.append(entry)
    require(svgpath.read_bytes()==content and sha(png)==preview["sha256"],"artwork changed during proof")
    return results
def screen(output,preview,job,notes):
    if "witnesses" not in job:return []
    try:
        proof=object_proof(output,preview,job["witnesses"],job.get("view_background","#ffffff"))
        for entry in proof:
            if entry["flags"]:notes.append(entry["id"]+" | "+", ".join(entry["flags"]))
        return proof
    except (ImportError,KeyError,TypeError,ValueError,OSError,RuntimeError,subprocess.TimeoutExpired) as e:
        notes.append("pixel inspection incomplete: "+str(e)[:180])
        return []
