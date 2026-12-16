"""Dictionary-led measurement cleaning. Raw values and all row dispositions survive."""
import sys
sys.dont_write_bytecode=True
from caseio import (Decimal, Counter, defaultdict, re, canonical, require, numeric, fmt, table,
                    needcols, pos, info, dump, write_text, write_csv, read_csv, main)

EXAMPLE={"source":"run.csv","key":["batch","day"],"fold_key":False,
 "fields":{"signal":{"unit":"mg/L","unit_column":"unit","missing":["","NA","-999"],
 "nondetect":["ND","未检出"],"min":"0","max":"50","iqr":True}},
 "date_formats":{"day":"%Y-%m-%d"}}
# Scale is a power of ten relative to a base. Case and dimensions matter.
SCALES={
 "kW":("power",3),"W":("power",0),"mW":("power",-3),"uW":("power",-6),"nW":("power",-9),
 "A":("current",0),"mA":("current",-3),"uA":("current",-6),"nA":("current",-9),
 "J":("energy",0),"kJ":("energy",3),"mJ":("energy",-3),"uJ":("energy",-6),
 "Hz":("frequency",0),"kHz":("frequency",3),"MHz":("frequency",6),"GHz":("frequency",9),
 "N":("force",0),"kN":("force",3),"mN":("force",-3),"uN":("force",-6),
 "kg":("mass",3),"g":("mass",0),"mg":("mass",-3),"ug":("mass",-6),"ng":("mass",-9),
 "m":("length",0),"cm":("length",-2),"mm":("length",-3),"um":("length",-6),"nm":("length",-9),
 "L":("volume",0),"mL":("volume",-3),"uL":("volume",-6),
 "g/L":("mass-per-volume",0),"mg/L":("mass-per-volume",-3),"ug/L":("mass-per-volume",-6),
 "ng/L":("mass-per-volume",-9),"mg/mL":("mass-per-volume",0),
 "ug/mL":("mass-per-volume",-3),"ng/mL":("mass-per-volume",-6),
 "V":("voltage",0),"mV":("voltage",-3),"uV":("voltage",-6),
 "Pa":("pressure",0),"kPa":("pressure",3),"MPa":("pressure",6),"GPa":("pressure",9),
 "s":("time",0),"ms":("time",-3),"us":("time",-6),
 "%":("ratio",-2),"1":("ratio",0),"°C":("celsius",0),"K":("kelvin",0)}
NUMBER=re.compile(r"^(<=|>=|[<>≤≥])?\s*([+\-−]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+\-−]?[0-9]+)?)\s*([A-Za-zµμ°%][A-Za-zµμ°% /]*|)$")
def norm(s):
    return re.sub(r"\s*/\s*","/",canonical(s).replace("µ","u").replace("μ","u"))

def parse(raw, separate, spec):
    t=canonical(raw)
    blank={canonical(x) for x in spec.get("missing",[""])}|{""}
    nd={canonical(x) for x in spec.get("nondetect",[])}
    require(not blank.intersection(nd),"missing and nondetect tokens overlap")
    if t in blank:
        return "missing","","declared missing token"
    if t in nd:
        return "nondetect","","not a measured zero"
    m=NUMBER.fullmatch(t)
    if not m:
        return "review","","unrecognized number or qualifier"
    op,number,suffix=m.groups()
    try:
        v=numeric(number)
    except ValueError:
        return "review","","invalid number or scale"
    a,b=norm(suffix),norm(separate)
    if a and b and a!=b and not (a in SCALES and b in SCALES and SCALES[a]==SCALES[b]):
        return "review","","conflicting units"
    declared=norm(spec.get("source_unit",""))
    unit=a or b or declared
    target=norm(spec.get("unit",""))
    if not target and not unit:
        return ("censored" if op else "ok"),(op or "")+fmt(v),"unitless"
    if not unit:
        return "review","","source unit unknown"
    if unit==target and target and (target in SCALES or spec.get("identity_unit") is True):
        return ("censored" if op else "ok"),(op or "")+fmt(v),"same unit "+target
    if unit in spec.get("factors",{}) and target:
        factor=numeric(spec["factors"][unit])
        require(factor>0 and bool(spec.get("factor_source")),"custom factors require a positive value and a source")
        return ("censored" if op else "ok"),(op or "")+fmt(v*factor),unit+" -> "+target+" | "+str(spec["factor_source"])
    if unit not in SCALES or target not in SCALES:
        return "review","","unrecognized or unspecified target unit"
    if SCALES[unit][0]!=SCALES[target][0]:
        return "review","","incompatible dimensions"
    value=v.scaleb(SCALES[unit][1]-SCALES[target][1])
    return ("censored" if op else "ok"),(op or "")+fmt(value),unit+" -> "+target

def quartile(ordered,n,d=4):
    i,r=divmod((len(ordered)-1)*n,d)
    return (ordered[i]*(d-r)+ordered[min(i+1,len(ordered)-1)]*r)/Decimal(d)

def wide(root,cfg,out,subset=None):
    from datetime import datetime
    data,meta=subset if subset is not None else table(root,cfg["source"])
    specs=cfg["fields"]
    keys=cfg["key"]
    require(isinstance(keys,list) and keys and len(set(keys))==len(keys),"specify independent, unique key columns")
    require(isinstance(specs,dict) and specs,"name one or more measurement fields")
    require(type(cfg.get("fold_key",False)) is bool,"fold_key must be boolean")
    dates=cfg.get("date_formats",{})
    require(not set(dates).intersection(specs) and not set(keys).intersection(specs),"a measurement cannot be an identifier or date")
    units={s["unit_column"] for s in specs.values() if s.get("unit_column")}
    require(not units.intersection(set(keys)|set(specs)|set(dates)),"unit columns must be separate")
    needcols(meta,list(keys)+list(specs)+list(dates)+list(units))
    for k,s in specs.items():
        require(type(s.get("iqr",False)) is bool,"iqr must be boolean")
        require("min" not in s or "max" not in s or numeric(s["min"])<=numeric(s["max"]),"inverted limits")
        for f in ["missing","nondetect"]:
            require(isinstance(s.get(f,[]),list),f+" must be a list")
        for code in s.get("missing",[])+s.get("nondetect",[]):
            try: iszero=numeric(code)==0
            except ValueError: iszero=False
            require(not iszero or s.get("documented_zero_code") is True,"zero requires documented_zero_code to be a sentinel")
    headers=["source_row","decision","key"]+["raw:"+k for k in meta["columns"]]
    for col in specs:
        headers.extend([col+suffix for suffix in (":value",":unit",":state",":flag")])
    headers+=["iso:"+k for k in dates]
    require(len(set(headers))==len(headers),"reserved output key collision")
    allrows=[]; events=[]; groups=defaultdict(list); warnings=[]
    for i,raw in enumerate(data):
        p=pos(meta,i)
        row={"source_row":p,"decision":"keep",**{"raw:"+k:v for k,v in raw.items()}}
        for key,form in dates.items():
            try:
                require(isinstance(form,str) and "%Y" in form and ("%m" in form or "%b" in form) and "%d" in form,"date needs year, month and day")
                dt=datetime.strptime(canonical(raw[key]),form)
                row["iso:"+key]=dt.isoformat() if any(x in form for x in ("%H","%I","%M","%S","%z")) else dt.date().isoformat()
            except ValueError:
                row["iso:"+key]=""
                row["decision"]="review_date"
                events.append({"source_row":p,"field":key,"before":raw[key],"after":"","rule":"date did not match "+form})
        key=tuple(canonical(row["iso:"+k] if k in dates else raw[k],cfg.get("fold_key",False)) for k in keys)
        row["key"]=dump(key).replace("\n","")
        if not all(key):
            row["decision"]="review_key"
        for k,s in specs.items():
            u=raw.get(s.get("unit_column"),"")
            status,value,reason=parse(raw[k],u,s)
            row[k+":state"]=status
            row[k+":value"]=value
            row[k+":unit"]=s.get("unit","") if status in ("ok","censored") else ""
            row[k+":flag"]=""
            if status=="review" and row["decision"]=="keep":
                row["decision"]="review_value"
            events.append({"source_row":p,"field":k,"before":raw[k],"after":value,
                           "rule":status+" | "+reason})
        if all(key):
            groups[key].append(row)
        allrows.append(row)
    duplicate_groups=0; conflicts=0
    ignore=cfg.get("ignore_duplicate_fields",[])
    require(isinstance(ignore,list) and all(x in meta["columns"] for x in ignore) and (not ignore or cfg.get("duplicate_reason")),"an ignored provenance column requires duplicate_reason")
    other=[k for k in meta["columns"] if k not in set(keys)|set(specs)|set(dates)|units|set(ignore)]
    def signature(r):
        return tuple(r[k+suffix] for k in specs for suffix in (":state",":value",":unit"))+tuple(r["raw:"+k] for k in other)+tuple(r["iso:"+k] for k in dates)
    for group in groups.values():
        if len(group)==1:
            continue
        duplicate_groups+=1
        if len({signature(r) for r in group})==1 and all(r["decision"]=="keep" for r in group):
            for r in group[1:]:
                r["decision"]="duplicate_of_"+str(group[0]["source_row"])
        else:
            conflicts+=1
            for r in group:
                r["decision"]="conflict"
    kept=[r for r in allrows if r["decision"]=="keep"]
    for k,s in specs.items():
        valid=sorted(numeric(r[k+":value"]) for r in kept if r[k+":state"]=="ok")
        limits=None
        if s.get("iqr") and len(valid)>=4:
            lo,hi=quartile(valid,1),quartile(valid,3)
            if hi>lo:
                width=(hi-lo)*Decimal("1.5")
                limits=lo-width,hi+width
        if s.get("iqr") and not limits:
            warnings.append(k+" secondary IQR check unavailable (n<4 or zero IQR)")
        for r in kept:
            if r[k+":state"]!="ok":
                continue
            v=numeric(r[k+":value"]); reasons=[]
            if ("min" in s and v<numeric(s["min"])) or ("max" in s and v>numeric(s["max"])):
                reasons.append("outside_declared_range")
            if limits and not limits[0]<=v<=limits[1]:
                reasons.append("outside_1.5IQR")
            r[k+":flag"]="|".join(reasons)
        if not valid:
            warnings.append(k+" has no usable numeric observations")
    for r in allrows:
        events.append({"source_row":r["source_row"],"field":"[row]","before":r["key"],"after":r["decision"],"rule":"first equivalent key kept; contradictory keys held"})
    write_csv(out/"row_ledger.csv",allrows,headers)
    write_csv(out/"clean.csv",kept,headers)
    write_csv(out/"changes.csv",events,["source_row","field","before","after","rule"])
    ledger=read_csv(out/"row_ledger.csv"); result=read_csv(out/"clean.csv")
    require([r for r in ledger if r["decision"]=="keep"]==result and len(ledger)==len(data),"row reconciliation failed")
    require(len({r["key"] for r in result})==len(result),"duplicate in cleaned table")
    stats={}
    for k in specs:
        count=Counter(r[k+":state"] for r in result)
        flags=sum(bool(r[k+":flag"]) for r in result)
        stats[k]={"input_states":dict(Counter(r[k+":state"] for r in ledger)),"kept_states":dict(count),
                  "flagged":flags,"missing_n":count["missing"],"denominator":len(result),
                  "missing_rate":count["missing"]/len(result) if result else None,
                  "nondetect_n":count["nondetect"],"censored_n":count["censored"]}
        require(sum(count.values())==len(result),"field total mismatch")
    held=sum(r["decision"].startswith("review_") or r["decision"]=="conflict" for r in ledger)
    if held:
        warnings.append(str(held)+" record(s) held for review, see row_ledger.csv")
    if not data:
        warnings.append("header only, no imputation or fabricated rows")
    if any(s["flagged"] for s in stats.values()):
        warnings.append("flagged values retained; investigate before downstream use")
    lines=["# 数据质量核对","",f"共读入 {len(ledger)} 行，保留 {len(result)} 行，待核 {held} 行。等价重复保留原始顺序中的第一条。","",
           "|字段|保留行数|缺失|未检出|限值|异常标记|","|---|---:|---:|---:|---:|---:|"]
    for k,v in stats.items():
        lines.append("|"+"|".join(str(x).replace("|",r"\|") for x in [k,v["denominator"],v["missing_n"],v["nondetect_n"],v["censored_n"],v["flagged"]])+"|")
    lines+=["","缺失率以保留行数为分母。未检出和限值单列，不参与异常阈值计算。未补值。",""]+["- "+s for s in warnings]
    write_text(out/"quality.md","\n".join(lines)+"\n")
    return {"status":"needs_review" if warnings else "ok","input":info(meta),"kept":len(result),
            "decisions":dict(Counter(r["decision"] for r in ledger)),"duplicate_groups":duplicate_groups,
            "conflict_groups":conflicts,"fields":stats,"warnings":warnings}

def run(root,cfg,out):
    if "by_metric" not in cfg:
        return wide(root,cfg,out)
    data,meta=table(root,cfg["source"]); metric=cfg["metric_column"]; field=cfg["value_column"]
    require(metric in cfg["key"] and field!=metric,"long form requires metric in key")
    needcols(meta,[metric,field])
    specs=cfg["by_metric"]
    require(isinstance(specs,dict) and specs,"supply a dictionary entry per metric")
    batches=defaultdict(list); missing=[]; notices=[]; audits={}
    for i,r in enumerate(data):
        k=canonical(r[metric])
        if k in specs: batches[k].append(i)
        else:missing.append({"source_row":pos(meta,i),"metric":r[metric],"reason":"no rule","raw":show_raw(r)})
    if missing: notices.append("Unspecified metrics held in unmapped.csv")
    write_csv(out/"unmapped.csv",missing,["source_row","metric","reason","raw"])
    for j,(k,ix) in enumerate(sorted(batches.items()),1):
        sub=out/("metric-%03d"%j);sub.mkdir()
        spec=dict(cfg,fields={field:specs[k]})
        sm=dict(meta,positions=[pos(meta,i) for i in ix],rows=len(ix))
        result=wide(root,spec,sub,([data[i] for i in ix],sm))
        audits[k]={"path":sub.name,"audit":result}
        notices.extend(k+" | "+note for note in result["warnings"])
    kept=0
    for name in ["clean","row_ledger","changes"]:
        rows=[]; cols=None
        for meta2 in audits.values():
            filename=out/meta2["path"]/(name+".csv")
            if cols is None:
                import csv
                with filename.open(encoding="utf-8",newline="") as f:cols=next(csv.reader(f))
            rows+=read_csv(filename)
        rows.sort(key=lambda r:int(r["source_row"]))
        if name=="row_ledger":require(len(rows)+len(missing)==len(data),"unaccounted input rows")
        if name=="clean":kept=len(rows)
        if cols:write_csv(out/(name+".csv"),rows,cols)
    if not audits:notices.append("No mapped records. Supply rules or review input.")
    report=["# 分指标质量报告","",f"输入 {len(data)} 行，保留 {kept} 行，未映射 {len(missing)} 行。"]
    for k,a in audits.items():
        d=a["audit"]
        report.append(f"- {k} 读取 {d['input']['rows']} 行，保留 {d['kept']} 行。分母、缺失、限值和异常见 {a['path']}/quality.md。")
    write_text(out/"quality.md","\n".join(report)+"\n")
    return {"status":"partial" if missing or not audits else "needs_review" if notices else "ok",
            "input":info(meta),"kept":kept,"unmapped":len(missing),"metrics":audits,"warnings":notices}

def show_raw(r):
    import json
    return json.dumps(r,ensure_ascii=False,sort_keys=True)

if __name__=="__main__":
    main(run,EXAMPLE,"Normalize measurements using explicit keys, units and dictionary tokens")
