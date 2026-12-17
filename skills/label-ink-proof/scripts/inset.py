"""Confine an approved image edit to its original footprint, retaining a native boundary."""
import sys
sys.dont_write_bytecode=True
import hashlib,math
from caseio import require,sha,child

def candidate(root,item,canvas,box):
    try:
        from PIL import Image
    except ImportError as e:raise ValueError("install Pillow before processing an approved edit") from e
    path=child(root,item["candidate"])
    digest=sha(path)
    if item.get("candidate_sha256"):require(digest==item["candidate_sha256"],"edited asset revision mismatch")
    require(item.get("alignment_checked") is True,"align landmarks on the source before selecting an edit")
    with Image.open(path) as raw:
        require(getattr(raw,"n_frames",1)==1 and raw.getexif().get(274,1)==1,"normalize candidate orientation")
        initial=raw.size;pic=raw.convert("RGBA")
    a,b,c,d=box;size=(c-a,d-b)
    scope=item.get("candidate_area","canvas")
    require(scope in ("canvas","box"),"candidate_area must be canvas or box")
    goal=canvas if scope=="canvas" else size
    if initial!=goal:
        require(item.get("scale_confirmed") is True and abs(initial[0]*goal[1]/(initial[1]*goal[0])-1)<.001,
                "candidate size differs; verify source alignment and aspect before scaling")
        pic=pic.resize(goal,Image.Resampling.LANCZOS)
    if scope=="canvas":pic=pic.crop(box)
    return pic,{"candidate_sha256":digest,"candidate_area":scope,"input_dimensions":list(initial),"aligned_dimensions":list(goal)}

def inset(original,clean,width):
    """Raised cosine that is exactly zero on the perimeter and one in the interior."""
    try:from PIL import Image,ImageChops
    except ImportError as e:raise ValueError("install Pillow before editing") from e
    require(original.size==clean.size,"local patch dimensions differ")
    w,h=clean.size
    require(type(width) is int and 0<=width<=min(60,(min(w,h)-1)//2),"inset too wide for box")
    if width==0:return clean
    ramp=[round(127.5*(1-math.cos(math.pi*k/width))) for k in range(width+1)]
    x=Image.new("L",(w,1));y=Image.new("L",(1,h))
    x.putdata([ramp[min(i,w-1-i,width)] for i in range(w)])
    y.putdata([ramp[min(i,h-1-i,width)] for i in range(h)])
    weight=ImageChops.darker(x.resize((w,h),Image.Resampling.NEAREST),y.resize((w,h),Image.Resampling.NEAREST))
    merged=Image.composite(clean,original,weight)
    for r in [(0,0,w,1),(0,0,1,h),(0,h-1,w,h),(w-1,0,w,h)]:
        require(merged.crop(r).tobytes()==original.crop(r).tobytes(),"boundary pixel drift")
    require(merged.crop((width,width,w-width,h-width)).tobytes()==clean.crop((width,width,w-width,h-width)).tobytes(),"inner image changed unexpectedly")
    return merged

def review_patch(root,item,canvas,patch,box,content):
    require(item.get("visually_checked") is True and str(item.get("review_basis","")).strip(),
            "check the actual crop and record a comparison with the approved label")
    require(isinstance(item.get("readback"),dict) and item["readback"]==dict(content),
            "visual transcription differs from required text or languages")
    pic,summary=candidate(root,item,canvas,box)
    width=item.get("inset_px",0)
    revised=inset(patch,pic,width)
    require(revised.tobytes()!=patch.tobytes(),"no visible edit in selected box")
    summary.update(inset_px=width,verification="manual transcription compared with requested strings; no automatic OCR",
                   review_basis=item["review_basis"],readback=item["readback"])
    return revised,summary
