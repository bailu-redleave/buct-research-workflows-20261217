"""Render a data-linked SVG with explicit missingness and reproducible mark positions."""
import sys
sys.dont_write_bytecode=True
import math, statistics, unicodedata
from vector import export_svg
from html import escape
from xml.etree import ElementTree as ET
from collections import Counter, defaultdict
from caseio import (main,table,info,needcols,pos,canonical,numeric,fmt,require,write_text,
                    write_csv,read_csv,dump)

EXAMPLE={"source":"readings.csv","x":"minute","y":"signal","series":"device","kind":"line",
 "title":"Response by device","x_label":"Time (min)","y_label":"Signal (mV)",
 "missing":["","NA"],"duplicates":"separate","formats":["svg"]}
COLORS=["#006394","#ad4800","#007351","#7d4688","#984141","#4256a2","#615107","#6d5268"]
DASH=["","8 4","3 4","9 3 2 3","13 5","3 3 8 3","2 5","6 2"]
def length(s):
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in str(s))

def lines(s,limit):
    result=[]; buf=""
    for ch in str(s):
        if buf and (length(buf+ch)>limit or ch=="\n"):
            result.append(buf); buf=""
        if ch!="\n": buf+=ch
    return result+[buf] if buf else result or [""]

def axes(vals,zero=False):
    if not vals: return -1.,1.,[0]
    low=min(vals); high=max(vals)
    if zero: low=min(low,0); high=max(high,0)
    if low==high:
        span=max(abs(low)*0.08,1.0 if low==0 else 0.0)
        low-=span; high+=span
    require(math.isfinite(high-low) and high>low,"rescale the input axis")
    delta=(high-low)/5
    require(delta>0,"axis underflow")
    scale=10.0**math.floor(math.log10(delta))
    require(scale>0,"axis precision insufficient")
    step=next(x*scale for x in (1,2,2.5,5,10,20) if x*scale>=delta)
    a=math.floor(low/step); b=math.ceil(high/step)
    require(0<b-a<=14,"axis tick precision insufficient")
    return a*step,b*step,[i*step for i in range(a,b+1)]

def ordered(groups,spec):
    if spec is None:return sorted(groups)
    require(isinstance(spec,list) and len(set(spec))==len(spec) and set(groups)<=set(spec),"series_order must cover every observed group exactly once")
    return list(spec)

def run(root,cfg,out):
    data,meta=table(root,cfg["source"])
    x,y=cfg["x"],cfg["y"]; series=cfg.get("series"); kind=cfg["kind"]
    require(kind in ("line","scatter","bar"),"choose line, scatter or bar")
    needcols(meta,[x,y]+([series] if series else []))
    require(x!=y and series not in (x,y),"field roles overlap")
    for key in ("title","x_label","y_label"):
        require(isinstance(cfg.get(key),str) and cfg[key].strip(),"supply title and labels with units")
    nulls={canonical(v) for v in cfg.get("missing",[""])}|{""}
    require("0" not in nulls,"a zero must remain visible")
    method=cfg.get("duplicates","separate")
    require(method in ("separate","mean","error"),"invalid replicate policy")
    groups=[]; cats=[]; parsed=[]; warnings=[]; events=[]
    by=defaultdict(lambda:defaultdict(list))
    def value(s):
        q=numeric(s); z=float(q)
        require(math.isfinite(z) and (z!=0 or q==0),"rescale input")
        return z
    for i,r in enumerate(data):
        name=canonical(r[series]) if series else "All"
        a,b=canonical(r[x]),canonical(r[y]); p=pos(meta,i)
        e={"source_row":p,"series":name,"x_raw":r[x],"y_raw":r[y],"state":"valid"}
        events.append(e)
        if name in nulls:
            e["state"]="missing_series"; continue
        if a in nulls:
            e["state"]="missing_x"; continue
        try: gx=a if kind=="bar" else value(a)
        except ValueError:
            e["state"]="invalid_x"; continue
        if name not in groups: groups.append(name)
        if gx not in cats: cats.append(gx)
        z=None
        if b in nulls: e["state"]="missing_y"
        else:
            try: z=value(b)
            except ValueError: e["state"]="invalid_y"
        by[name][gx].append((z,p))
        if z is not None: parsed.append((name,gx,z,p))
    write_csv(out/"observations.csv",events,["source_row","series","x_raw","y_raw","state"])
    counts=dict(Counter(e["state"] for e in events))
    if not parsed:
        return {"status":"partial","warnings":["No valid x-y pairs. Supply data rather than drawing fictitious points."],"states":counts,"input":info(meta)}
    groups=ordered(groups,cfg.get("series_order"))
    require(len(groups)<=8,"split more than eight series into facets")
    if kind=="bar":
        require(len(cats)<=45,"split more than 45 categories into pages")
        if cfg.get("order"):
            order=cfg["order"]
            require(len(set(order))==len(order) and set(cats)<=set(order),"order omits categories or repeats a label")
            cats=order
    else:
        cats=sorted(cats)
    if any(e["state"] not in ("valid","missing_y") for e in events):
        warnings.append("some rows cannot be positioned; inspect observations.csv")
    if any(len({b for g,a,b,p in parsed if g==name})==1 for name in groups):
        warnings.append("one or more series have constant y; correlation is undefined there")
    if any(len({a for g,a,b,p in parsed if g==name})==1 for name in groups) and kind!="bar":
        warnings.append("one or more series have constant x; do not infer a trend")
    x0,x1,xt=axes([a for g,a,b,p in parsed]+cats) if kind!="bar" else (0,len(cats),[])
    y0,y1,yt=axes([b for g,a,b,p in parsed],kind=="bar")
    require(y1>y0 and x1>x0,"degenerate domain")
    def labels(ticks):
        for precision in (4,6,9,12,15,17):
            z=[format(v,"."+str(precision)+"g") for v in ticks]
            if len(set(z))==len(z): return z
        raise ValueError("tick labels indistinguishable")
    yl=labels(yt); xl=labels(xt)
    bins=max(88,len(groups)*28)
    W=max(830,bins*len(cats)) if kind=="bar" else max(860,(len(xt)+1)*(max(map(length,xl),default=1)*10+24))
    title=lines(cfg["title"],max(36,W//19))
    L=max(96,64+11*max(map(length,yl))); T=40+len(title)*37
    H=446
    legend=[lines(g,25) for g in groups]
    H=max(H,sum(len(g)*24+18 for g in legend)+28)
    xlines=[lines(c,max(6,bins//10-2)) for c in cats] if kind=="bar" else [[s] for s in xl]
    long=max(map(len,xlines),default=1)
    footer=26*long+80
    xcaption=lines(cfg["x_label"],W//12)
    require(length(cfg["y_label"])<=H//10,"shorten y axis label or move long definition into caption")
    width=L+W+306; height=T+H+footer+24*(len(xcaption)-1)
    def xp(a): return L+(a-x0)*W/(x1-x0)
    def yp(b): return T+H-(b-y0)*H/(y1-y0)
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="head desc">',
         '<title id="head">'+escape(cfg["title"])+'</title>',
         f'<desc id="desc">{len(parsed)} valid observations. Missing values are not zeros. See marks.csv.</desc>',
         '<rect width="100%" height="100%" fill="white"/>',
         '<g font-family="Noto Sans CJK SC,Microsoft YaHei,Arial,DejaVu Sans,sans-serif" fill="#182e41">']
    def text(a,b,s,size=16,align="middle",extra=""):
        svg.append(f'<text x="{a:.3f}" y="{b:.3f}" text-anchor="{align}" font-size="{size}" {extra}>{escape(str(s))}</text>')
    def line(a,b,c,d,color="#d5dde3",weight=1,dash=""):
        svg.append(f'<line x1="{a:.3f}" y1="{b:.3f}" x2="{c:.3f}" y2="{d:.3f}" stroke="{color}" stroke-width="{weight}" stroke-dasharray="{dash or "none"}"/>')
    def symbol(a,b,j,attrs=""):
        c=COLORS[j]; size=5.4
        if j%3==0:
            shape=f'circle cx="{a:.3f}" cy="{b:.3f}" r="{size}"'
        elif j%3==1:
            shape=f'rect x="{a-5:.3f}" y="{b-5:.3f}" width="10" height="10"'
        else:
            shape=f'polygon points="{a:.3f},{b-6:.3f} {a+6:.3f},{b+5:.3f} {a-6:.3f},{b+5:.3f}"'
        svg.append(f'<{shape} fill="white" stroke="{c}" stroke-width="2.4" {attrs}/>')
    for j,s in enumerate(title): text(L,40+j*37,s,27,"start",'font-weight="bold"')
    for tick,s in zip(yt,yl):
        b=yp(tick); line(L,b,L+W,b,"#a0b0b9" if tick==0 else "#dfe6eb",1.2)
        text(L-15,b+5,s,15,"end")
    line(L,T,L,T+H,"#617684",1.5); line(L,T+H,L+W,T+H,"#617684",1.5)
    for i,parts in enumerate(xlines):
        a=L+(i+0.5)*W/len(cats) if kind=="bar" else xp(xt[i])
        for q,s in enumerate(parts): text(a,T+H+27+21*q,s,14)
    for i,s in enumerate(xcaption): text(L+W/2,T+H+48+long*22+i*23,s,18)
    text(26,T+H/2,cfg["y_label"],17,"middle",f'transform="rotate(-90 26 {T+H/2})"')
    log=[]; mark=0; legend_y=T+12
    for j,g in enumerate(groups):
        color=COLORS[j]; prev=None; values=by[g]
        if kind=="bar":
            svg.append(f'<rect width="14" height="14" x="{L+W+27}" y="{legend_y-12}" fill="{color}"/>')
        else:
            if kind=="line":line(L+W+19,legend_y-5,L+W+49,legend_y-5,color,2.4,DASH[j])
            symbol(L+W+34,legend_y-5,j)
        for part in legend[j]:
            text(L+W+59,legend_y,part,15,"start"); legend_y+=22
        legend_y+=17
        for i,a in enumerate(cats):
            if kind!="bar" and a not in values and not cfg.get("common_grid",False): continue
            pairs=values.get(a,[]); good=[(b,p) for b,p in pairs if b is not None]
            isrep=len(good)>1
            require(not isrep or method!="error","replicates need a declared policy")
            if kind=="bar" and isrep and method!="mean":
                raise ValueError("bar replicates require explicit mean or a different plot kind")
            px=(L+W/len(cats)*(i+0.5)+(j-(len(groups)-1)/2)*W/len(cats)*.78/len(groups)) if kind=="bar" else xp(a)
            if not good:
                prev=None
                if kind=="bar": text(px,yp(0)-8,"NA",13)
                log.append({"series":g,"x":a,"y":"","n":0,"source_rows":"|".join(str(p) for _,p in pairs),"mark_id":"","decision":"gap","cx":"","cy":""})
                continue
            if method=="mean" and isrep:
                items=[(statistics.fmean(b for b,p in good),[p for b,p in good])]
            else:
                items=[(b,[p]) for b,p in good]
            if len(items)!=1: prev=None
            for b,ids in items:
                py=yp(b); mark+=1; tag="mark-"+str(mark)
                if kind=="line" and prev and len(items)==1:
                    line(prev[0],prev[1],px,py,color,2.4,DASH[j])
                if kind=="bar" and b!=0:
                    bw=.67*W/len(cats)/len(groups)
                    svg.append(f'<rect id="{tag}" x="{px-bw/2:.3f}" y="{min(py,yp(0)):.3f}" width="{bw:.3f}" height="{abs(py-yp(0)):.3f}" fill="{color}"/>')
                else:
                    symbol(px,py,j,f'id="{tag}"')
                prev=(px,py) if len(items)==1 else None
                log.append({"series":g,"x":a,"y":b,"n":len(ids),"source_rows":"|".join(map(str,ids)),
                            "mark_id":tag,"decision":"mean" if len(ids)>1 else "raw","cx":round(px,3),"cy":round(py,3)})
    svg.append("</g></svg>")
    write_text(out/"figure.svg","\n".join(svg)+"\n")
    write_csv(out/"marks.csv",log,["series","x","y","n","source_rows","mark_id","decision","cx","cy"])
    read=read_csv(out/"marks.csv"); tree=ET.parse(out/"figure.svg")
    ids=[e.get("id") for e in tree.iter() if e.get("id","").startswith("mark-")]
    require(len(set(ids))==len(ids)==mark and set(ids)=={r["mark_id"] for r in read if r["mark_id"]},"mark mismatch")
    require(sum(int(r["n"]) for r in read)==len(parsed),"effective sample size mismatch")
    for r in read:
        if r["mark_id"]:
            require(L-.001<=float(r["cx"])<=L+W+.001 and T-.001<=float(r["cy"])<=T+H+.001,"coordinate outside plot")
    outputs=cfg.get("formats",["svg"])
    require(isinstance(outputs,list) and set(outputs)<={"svg","png","pdf"},"unsupported format")
    exports=[]
    for fmtname in ("png","pdf"):
        if fmtname in outputs:
            try:
                exports.append(export_svg(out/"figure.svg",fmtname))
            except (OSError,ValueError) as e:
                warnings.append(str(e))
    if kind=="line" and method=="separate" and any(sum(b is not None for b,p in v)>1 for r in by.values() for v in r.values()):
        warnings.append("replicates shown separately; no invented order across ties")
    n_by_group={g:sum(k==g for k,a,b,p in parsed) for g in groups}
    write_text(out/"scale.json",dump({"x_domain":[x0,x1],"y_domain":[y0,y1],"chart_box":[L,T,W,H],
                                     "category_order":cats if kind=="bar" else None,"series":groups,
                                     "kind":kind,"source":info(meta),"y_unit_label":cfg["y_label"]}))
    cap=[cfg["title"],"",f"{kind}，有效观测 {len(parsed)} / {len(data)}。有效图元 {mark} 个。","分组有效样本数 "+dump(n_by_group).strip(),
         "重复观测策略 "+method+"。缺失不按零绘制。未插补，未推断因果关系。","详见 observations.csv 和 marks.csv。"]
    write_text(out/"caption.md","\n".join(cap)+"\n")
    return {"status":"needs_review" if warnings else "ok","input":info(meta),"states":counts,"marks":mark,
            "exports":exports,"series_n":n_by_group,"valid":len(parsed),"warnings":warnings}

if __name__=="__main__":
    main(run,EXAMPLE,"Make an editable chart and audit every plotted mark")
