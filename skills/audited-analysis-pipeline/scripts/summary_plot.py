"""Generate one labelled horizontal dot chart from the checked, named metric rows."""
import sys
sys.dont_write_bytecode=True
import math,json,html
from xml.etree import ElementTree as ET
from caseio import require,write_text,write_csv

def draw(rows,choice,out):
    name=choice["metric"]
    records=[r for r in rows if r["metric"]==name and r["value"]!=""]
    require(1<=len(records)<=36,"select a computed metric with 1 to 36 non-empty groups")
    labels=[" · ".join(json.loads(r["group"])) or "All" for r in records]
    require(max(map(len,labels))<=50,"long group labels need a custom layout")
    values=[float(r["value"]) for r in records]
    require(all(math.isfinite(v) for v in values),"rescale the figure units")
    a=min(0,min(values));b=max(0,max(values))
    if a==b:a,b=-1,1
    require(math.isfinite(b-a),"range too wide")
    unit=records[0]["unit"];left=max(155,40+16*max(map(len,labels)));width=580
    def x(v):return left+(v-a)/(b-a)*width
    title=choice.get("title",name)+(" ("+unit+")" if unit else "")
    require(len(title)<=62,"shorten the figure title")
    w=max(left+width+300,48+23*len(title));h=128+len(values)*43
    L=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">',
       '<rect width="100%" height="100%" fill="white"/>',
       '<g font-family="Noto Sans CJK SC,Microsoft YaHei,Arial,sans-serif" fill="#172f47">',
       f'<text x="24" y="36" font-size="23" font-weight="bold">{html.escape(title)}</text>']
    L.append(f'<line x1="{x(0):.3f}" x2="{x(0):.3f}" y1="58" y2="{h-53}" stroke="#718697" stroke-width="1.5"/>')
    evidence=[]
    for j,(r,v,label) in enumerate(zip(records,values,labels)):
        y=80+j*43;cx=x(v);code="dot-"+str(j+1)
        formatted=f"{v:.8g}"
        L.extend([f'<text x="{left-22}" y="{y+5}" text-anchor="end" font-size="15">{html.escape(label)}</text>',
                  f'<line x1="{left}" x2="{left+width}" y1="{y}" y2="{y}" stroke="#d8e2ea"/>',
                  f'<line x1="{x(0):.3f}" x2="{cx:.3f}" y1="{y}" y2="{y}" stroke="#197569" stroke-width="3"/>',
                  f'<circle id="{code}" cx="{cx:.3f}" cy="{y}" r="6" fill="#12565f"/>',
                  f'<text x="{left+width+25}" y="{y+5}" font-size="15">{formatted}   (n={r["n"]})</text>'])
        evidence.append({"id":code,"metric":name,"group":r["group"],"value":r["value"],"n":r["n"],"cx":f"{cx:.3f}","cy":y})
    for value,anchor in [(a,"start"),(b,"end")]:
        L.append(f'<text x="{x(value):.3f}" y="{h-25}" text-anchor="{anchor}" font-size="14">{value:.6g}</text>')
    if a<0<b and min(x(0)-left,left+width-x(0))>90:
        L.append(f'<text x="{x(0):.3f}" y="{h-25}" text-anchor="middle" font-size="14">0</text>')
    L.append("</g></svg>")
    write_text(out/"metric.svg","\n".join(L)+"\n")
    write_csv(out/"visual_key.csv",evidence,["id","metric","group","value","n","cx","cy"])
    m=ET.parse(out/"metric.svg")
    data={x.get("id"):(x.get("cx"),x.get("cy")) for x in m.iter() if x.tag.endswith("}circle")}
    require(len(data)==len(records) and all(data[e["id"]]==(e["cx"],str(e["cy"])) for e in evidence),"visual mapping mismatch")
    return {"metric":name,"groups_rendered":len(data),"domain":[a,b],"file":"metric.svg"}
