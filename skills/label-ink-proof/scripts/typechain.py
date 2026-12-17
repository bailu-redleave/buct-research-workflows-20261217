"""Align a conservative set of fallback glyph runs on the primary text baseline."""
import sys
sys.dont_write_bytecode=True
import hashlib,math,functools,unicodedata
from pathlib import Path
from html import escape
from caseio import require,sha

@functools.lru_cache(maxsize=4000)
def available(path,index,char):
    try:
        from fontTools.ttLib import TTFont
        return ord(char) in repertoire(path,index)
    except Exception:
        try:
            from PIL import ImageFont
            face=ImageFont.truetype(path,31,index=index)
            a=face.getmask(char);b=face.getmask(chr(0x10ffff))
            return bool(a.getbbox()) and (a.size!=b.size or bytes(a)!=bytes(b))
        except (ImportError,ValueError,OSError):
            return False

@functools.lru_cache(maxsize=48)
def repertoire(path,index):
    try:
        from fontTools.ttLib import TTFont
    except ImportError as e:raise ValueError("no cmap reader") from e
    with TTFont(path,fontNumber=index,lazy=True) as face:
        return set(face.getBestCmap() or {})

def resolve(text,primary,alternatives):
    try:
        from PIL import ImageFont
    except ImportError as e:raise ValueError("install Pillow") from e
    alphabet={x for x in text if not x.isspace()}
    require(all(unicodedata.category(c)!="Cf" for c in alphabet),"review invisible format characters")
    missing=set(alphabet);faces=[];seen=set()
    for name,idx in alternatives:
        try:f=ImageFont.truetype(name,24,index=idx)
        except (OSError,ValueError):continue
        path=str(f.path)
        if (path,idx) in seen:continue
        seen.add((path,idx))
        found={c for c in missing if available(path,idx,c)}
        if not found:continue
        faces.append((path,idx,f.getname()[0]))
        missing-=found
        if not missing:break
    require(not missing,"no verified glyphs for "+"".join(sorted(missing))[:48])
    require(faces and (not primary or Path(primary).resolve()==Path(faces[0][0]).resolve()),"requested primary font cannot be used")
    return faces

def face_info(faces):
    return [{"family":fam,"index":i,"sha256":sha(Path(path))} for path,i,fam in faces]

class TypeLine:
    def __init__(self,faces,px):
        try:
            from PIL import ImageFont
        except ImportError as e:raise ValueError("install Pillow") from e
        self.faces=faces;self.px=px
        self.fonts=[ImageFont.truetype(p,px,index=i) for p,i,_ in faces]
        self.ascent=self.fonts[0].getmetrics()[0]
        self.cache={}
    def layout(self,text):
        if text in self.cache:return self.cache[text]
        # Keep combining marks with the preceding base. Use the first eligible face.
        clusters=[]
        for c in text:
            if unicodedata.combining(c) and clusters:clusters[-1]+=c
            else:clusters.append(c)
        segments=[]
        for part in clusters:
            active=next((i for i,(p,n,f) in enumerate(self.faces) if all(c.isspace() or available(p,n,c) for c in part)),None)
            require(active is not None,"compound character missing from usable fonts")
            if segments and segments[-1][0]==active:segments[-1][1]+=part
            else:segments.append([active,part])
        advance=0.;runs=[];bounds=[]
        for i,part in segments:
            f=self.fonts[i]
            x=round(advance);y=self.ascent-f.getmetrics()[0]
            a,b,c,d=f.getbbox(part)
            if part.strip():bounds.append((a+x,b+y,c+x,d+y))
            runs.append((i,part,x,y))
            advance+=f.getlength(part)
        box=(min(r[0] for r in bounds),min(r[1] for r in bounds),max(r[2] for r in bounds),max(r[3] for r in bounds)) if bounds else (0,0,round(advance),0)
        self.cache[text]=(box,advance,runs)
        return self.cache[text]
    def getbbox(self,text):return self.layout(text)[0]
    def getlength(self,text):return self.layout(text)[1]
    def getmetrics(self):return self.fonts[0].getmetrics()
    def draw(self,canvas,target,text):
        for i,s,x,y in self.layout(text)[2]:
            canvas.text((target[0]+x,target[1]+y),s,font=self.fonts[i],fill=255)
    def svg(self,x,y,text,ink):
        baseline=y+self.ascent;parts=[]
        for i,s,dx,dy in self.layout(text)[2]:
            name=escape(self.faces[i][2],quote=True)
            parts.append(f'<tspan x="{x+dx}" y="{baseline}" font-family="{name}">{escape(s)}</tspan>')
        return f'<text fill="{ink}" font-size="{self.px}" xml:space="preserve">'+"".join(parts)+"</text>"
    def record(self,text):
        return [{"text":part,"family":self.faces[i][2],"offset_x":x} for i,part,x,y in self.layout(text)[2]]
