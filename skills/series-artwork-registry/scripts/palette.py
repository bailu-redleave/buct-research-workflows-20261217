"""Lossless, bounded palette change on existing raster panels."""
import sys
sys.dont_write_bytecode=True
import re,io,hashlib,base64
from caseio import child,require,sha,write_text

def remap(root,job,styles,out):
    try:
        from PIL import Image,ImageColor,ImageChops
    except ImportError as e:raise ValueError("install Pillow to revise raster panels") from e
    src=child(root,job["source"])
    with Image.open(src) as im:
        require(im.getexif().get(274,1)==1 and getattr(im,"n_frames",1)==1,"select one correctly oriented image")
        original=im.convert("RGBA")
    name=job["id"];w,h=original.size
    final=original.copy();mask=Image.new("L",(w,h));events=[];seen=set();counts={}
    require(job.get("patches"),"declare objects and their authorised colors")
    def box(points):
        require(len(points)==4 and all(type(p) is int for p in points) and 0<=points[0]<points[2]<=w and 0<=points[1]<points[3]<=h,"pixel bounds outside image")
        return tuple(points)
    protected=[box(b) for b in job.get("protected",[])]
    for item in job["patches"]:
        key=item["id"];role=item["role"];target=styles[role][item.get("property","fill")]
        require(key and key not in seen and item.get("basis"),"unique object and evidence needed")
        seen.add(key);counts[role]=counts.get(role,0)+1
        a,b,c,d=box(item["box"]);old=ImageColor.getrgb(item["old"]);new=ImageColor.getrgb(target)
        require(len(old)==len(new)==3,"use fixed RGB colors")
        extent=item.get("tolerance",0);require(type(extent) is int and 0<=extent<=24,"choose an explicit narrow channel tolerance")
        match=0;delta=0
        for y in range(b,d):
            for x in range(a,c):
                rgb=original.getpixel((x,y))
                if rgb[3]==0 or max(abs(m-n) for m,n in zip(rgb[:3],old))>extent:continue
                require(mask.getpixel((x,y))==0,"overlapping recolor selections")
                require(not any(u<=x<s and v<=y<t for u,v,s,t in protected),"selected color occurs inside protected region")
                match+=1;mask.putpixel((x,y),255)
                if rgb[:3]!=new:
                    delta+=1;final.putpixel((x,y),new+(rgb[3],))
        require(match>=item.get("min_pixels",1) and match<=item.get("max_pixels",w*h),"unexpected selected pixel count for "+key)
        events.append({"id":key,"role":role,"old":item["old"],"applied":target,"selected":match,"changed_pixels":delta,"changed":delta>0})
    for k,v in job.get("expected",{}).items():require(counts.get(k,0)==v,"unexpected role count "+k)
    buf=io.BytesIO();final.save(buf,format="PNG")
    with Image.open(io.BytesIO(buf.getvalue())) as read:proof=read.convert("RGBA")
    require(proof.tobytes()==final.tobytes() and proof.getchannel("A").tobytes()==original.getchannel("A").tobytes(),"transparency or color changed")
    require(Image.composite(original,proof,mask).tobytes()==original.tobytes(),"change outside selection")
    value=base64.b64encode(buf.getvalue()).decode("ascii")
    srcfile=out/(name+".png");svgfile=out/(name+".svg")
    with srcfile.open("xb") as f:f.write(buf.getvalue())
    write_text(svgfile,f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {w} {h}" width="{w}" height="{h}"><image id="raster-layer" width="{w}" height="{h}" xlink:href="data:image/png;base64,{value}"/></svg>')
    return {"id":name,"file":srcfile.name,"source_sha256":sha(src),"sha256":sha(srcfile),"actions":events,"roles":counts,
            "changed_objects":sum(e["changed"] for e in events),"outside_changed_pixels":0,"review":[],
            "layer_note":"SVG contains one linked-by-value bitmap. It is not an editable reconstruction of source geometry."}
