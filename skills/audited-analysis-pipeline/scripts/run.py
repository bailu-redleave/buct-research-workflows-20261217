"""Relational review, lossless dispositions, and named aggregate outputs."""
import sys
sys.dont_write_bytecode=True
import re, sqlite3, statistics
from collections import Counter, defaultdict
from decimal import Decimal, localcontext
from caseio import (main, table, info, needcols, pos, canonical, numeric, fmt, require,
                    write_text, write_csv, read_csv, dump, child)

EXAMPLE={"facts":"readings.csv","row_key":["instrument","time"],"fold_keys":False,
 "lookups":[{"name":"site","source":"sites.csv","left":["instrument"],"right":["id"],
             "fields":["region"],"cardinality":"many_to_one"}],
 "group_by":["site.region"],"metrics":[{"name":"mean_voltage","field":"voltage","op":"mean","unit":"mV"}],
 "missing":["","NA"],"filter":[{"column":"qc","allowed":["pass"]}]}

def key(row,names,fold):
    parts=tuple(canonical(row[c],fold) for c in names)
    return parts if all(parts) else None

def index_rows(rows,keys,fold):
    index=defaultdict(list)
    for i,raw in enumerate(rows):
        index[key(raw,keys,fold)].append(i)
    return index

def show(v):
    return dump(v).replace("\n","") if v is not None else ""

def aggregate(a,method):
    if method=="count": return str(len(a))
    if not a: return ""
    if method=="sum": return fmt(sum(a,Decimal(0)))
    if method=="mean":
        total=sum(a,Decimal(0))
        with localcontext() as ctx:
            ctx.prec=34
            return fmt(total/len(a))
    if method=="median": return fmt(statistics.median(a))
    if method=="min": return fmt(min(a))
    if method=="max": return fmt(max(a))
    raise ValueError("invalid aggregation")

def run(root,cfg,out):
    rows,meta=table(root,cfg["facts"])
    keys=cfg["row_key"]; fold=cfg.get("fold_keys",False)
    require(isinstance(keys,list) and keys and len(set(keys))==len(keys) and type(fold) is bool,"unique row keys and boolean fold_keys required")
    needcols(meta,keys)
    first=index_rows(rows,keys,fold)
    log=[]; warnings=[]; sources=[info(meta)]; reasons=[[] for _ in rows]
    for k,idx in first.items():
        if k is None or len(idx)>1:
            for i in idx: reasons[i].append("missing_row_key" if k is None else "duplicate_row_key")
    merged=[dict(r) for r in rows]; fields=meta["columns"][:]
    lookups=cfg.get("lookups",[])
    require(len({s["name"] for s in lookups})==len(lookups),"lookup names must be unique")
    for spec in lookups:
        name=spec["name"]; left=spec["left"]; right=spec["right"]; selected=spec["fields"]
        require(spec.get("cardinality","many_to_one") in ("many_to_one","one_to_one"),"pre-aggregate any expanding lookup, then retry")
        require(len(left)==len(right)>0 and isinstance(left,list) and isinstance(right,list),"join keys do not match")
        require(all(k in fields for k in left) and selected and len(set(selected))==len(selected),"invalid left key or requested fields")
        src,sm=table(root,spec["source"])
        needcols(sm,right+selected); sources.append(info(sm))
        mapped=[name+"."+k for k in selected]
        require(not set(mapped).intersection(fields),"lookup column collision")
        fields.extend(mapped)
        lidx=index_rows(merged,left,fold); ridx=index_rows(src,right,fold)
        used=set()
        for i,row in enumerate(merged):
            k=key(row,left,fold); ids=ridx.get(k,[]) if k is not None else []
            why="matched"
            if k is None: why="missing_join_key"
            elif len(ids)==0: why="unmatched"
            elif len(ids)>1: why="ambiguous_lookup"
            elif spec.get("cardinality")=="one_to_one" and len(lidx[k])!=1: why="repeated_left_key"
            if why!="matched":
                reasons[i].append(name+"."+why)
                row.update(dict.fromkeys(mapped,""))
            else:
                used.add(ids[0])
                row.update({a:src[ids[0]][b] for a,b in zip(mapped,selected)})
            log.append({"table":name,"source_row":pos(meta,i),"key":show(k),
                        "mapping_rows":"|".join(str(pos(sm,x)) for x in ids),"decision":why})
        for j,r in enumerate(src):
            if j not in used:
                log.append({"table":name,"source_row":"","key":show(key(r,right,fold)),
                            "mapping_rows":pos(sm,j),"decision":"unused_lookup"})
    write_csv(out/"joins.csv",log,["table","source_row","key","mapping_rows","decision"])
    missing={canonical(x) for x in cfg.get("missing",[""])}|{""}
    differences=[]
    if cfg.get("reference"):
        rspec=cfg["reference"]
        ref,rm=table(root,rspec["source"]); sources.append(info(rm))
        compare=rspec["fields"]
        require(compare,"specify reference fields and their types")
        require(all(t in ("number","text") for t in compare.values()),"unsupported reference type")
        require(all(k in fields for k in compare),"unknown reference field")
        needcols(rm,keys+list(compare))
        second=index_rows(ref,keys,fold)
        for k in sorted(set(first)|set(second),key=show):
            left=first.get(k,[]); right=second.get(k,[])
            if k is None or len(left)!=1 or len(right)!=1:
                differences.append({"key":show(k),"field":"[key]","facts":len(left),"reference":len(right),"issue":"cardinality"})
                for i in left: reasons[i].append("reference_key")
                continue
            i=left[0]
            for c,t in compare.items():
                a=merged[i][c]; b=ref[right[0]][c]
                if canonical(a) in missing or canonical(b) in missing:
                    equal=canonical(a) in missing and canonical(b) in missing
                elif t=="number":
                    try: equal=numeric(a)==numeric(b)
                    except ValueError: equal=False
                else: equal=a==b
                if not equal:
                    differences.append({"key":show(k),"field":c,"facts":a,"reference":b,"issue":"value"})
                    reasons[i].append("reference_value:"+c)
        if differences: warnings.append("reference discrepancies retained, affected observations excluded")
    write_csv(out/"crosscheck.csv",differences,["key","field","facts","reference","issue"])
    for cond in cfg.get("filter",[]):
        col=cond["column"]; levels=cond["allowed"]
        require(col in fields and isinstance(levels,list) and levels,"invalid allow-list filter")
        for i,r in enumerate(merged):
            if r[col] not in levels: reasons[i].append("filtered:"+col)
    groupcols=cfg.get("group_by",[])
    require(isinstance(groupcols,list) and len(groupcols)==len(set(groupcols)) and all(k in fields for k in groupcols),"invalid grouping columns")
    buckets=defaultdict(list); detail=[]
    for i,row in enumerate(merged):
        g=tuple(canonical(row[k]) for k in groupcols)
        if any(x in missing for x in g): reasons[i].append("unknown_group")
        detail.append({"_record":pos(meta,i),"_status":"|".join(reasons[i]) or "included",**{"data:"+k:row[k] for k in fields}})
        if not reasons[i]: buckets[g].append(i)
    dcols=["_record","_status"]+["data:"+k for k in fields]
    write_csv(out/"records.csv",detail,dcols)
    kept=[r for r in read_csv(out/"records.csv") if r["_status"]=="included"]
    write_csv(out/"eligible.csv",[{k:r["data:"+k] for k in fields} for r in kept],fields)
    require(len(kept)==sum(len(v) for v in buckets.values()),"included rows not reconciled")
    if not kept: warnings.append("no eligible data; no invented result")
    if any(any(not x.startswith("filtered:") for x in rs) for rs in reasons):
        warnings.append("records withheld for quality review")
    metrics=cfg["metrics"]; require(metrics and len({r["name"] for r in metrics})==len(metrics),"unique metric names required")
    results=[]; missing_columns=[]; encoded={}; invalid=[]
    for m in metrics:
        name=m["name"]; fld=m["field"]; op=m["op"]
        require(op in ("count","mean","sum","median","min","max"),"unknown metric")
        require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*",name),"use stable metric identifiers")
        if fld not in fields:
            missing_columns.append(fld)
            warnings.append(name+" cannot be computed, missing field "+fld)
            continue
        for group,idx in sorted(buckets.items()):
            vals=[]; excluded=0; included=[]
            for i in idx:
                v=merged[i][fld]
                if canonical(v) in missing:
                    excluded+=1; continue
                try:
                    vals.append(numeric(v));included.append(i)
                except ValueError:
                    invalid.append({"record":pos(meta,i),"metric":name,"value":v})
            value=aggregate(vals,op)
            if not vals: warnings.append(name+" has no eligible measurements for "+show(group))
            results.append({"group":show(group),"metric":name,"unit":m.get("unit",""),"operation":op,
                            "value":value,"eligible_rows":len(idx),"n":len(vals),"missing":excluded,
                            "invalid":len(idx)-len(vals)-excluded,"records":"|".join(str(pos(meta,i)) for i in included)})
            if not groupcols and value: encoded[name]=value
    if invalid: warnings.append("invalid measurements excluded and listed")
    write_csv(out/"invalid.csv",invalid,["record","metric","value"])
    headers=["group","metric","unit","operation","value","eligible_rows","n","missing","invalid","records"]
    write_csv(out/"metrics.csv",results,headers)
    audit=read_csv(out/"metrics.csv")
    require(all(int(r["n"])+int(r["missing"])+int(r["invalid"])==int(r["eligible_rows"]) for r in audit),"metric reconciliation failed")
    db=sqlite3.connect(":memory:")
    try:
        db.execute("CREATE TABLE observations(record INTEGER PRIMARY KEY, grp TEXT)")
        db.executemany("INSERT INTO observations VALUES (?,?)",[(int(row["_record"]),show(tuple(canonical(row["data:"+k]) for k in groupcols))) for row in kept])
        recheck=dict(db.execute("SELECT grp, COUNT(*) FROM observations GROUP BY grp"))
        require(recheck=={show(k):len(v) for k,v in buckets.items()},"group counts disagree on reread")
    finally: db.close()
    chart=None
    if cfg.get("plot"):
        from summary_plot import draw
        try:chart=draw(audit,cfg["plot"],out)
        except (ArithmeticError,ValueError) as err:warnings.append("plot withheld: "+str(err))
    lines=["# 分析结果","",f"输入 {len(rows)} 条，纳入 {len(kept)} 条。联表前后事实表行数不变。", ""]
    if chart:lines.extend(["![指标与有效分母](metric.svg)","","各点表示分组统计量，n 是该指标有效观测数。图上显示值经过舍入，未舍入结果见 metrics.csv。",""])
    if cfg.get("template"):
        template=child(root,cfg["template"]).read_text(encoding="utf-8-sig")
        def fill(m):
            k=m.group(1)
            if k not in encoded:
                warnings.append("unresolved report field "+k)
                return m.group(0)
            return encoded[k]
        lines+=[re.sub(r"\{\{([A-Za-z][A-Za-z0-9_]*)\}\}",fill,template),""]
    for r in audit:
        lines.append("- "+r["group"]+" · "+r["metric"]+" = "+(r["value"] or "待核")+" "+r["unit"]+"，有效 n = "+r["n"]+" / "+r["eligible_rows"])
    lines+=[""]+["- "+w for w in warnings]
    write_text(out/"report.md","\n".join(lines)+"\n")
    return {"status":"partial" if missing_columns else "needs_review" if warnings else "ok",
            "chart":chart,"sources":sources,"eligible":len(kept),"excluded":len(rows)-len(kept),"groups":recheck,
            "comparisons_failed":len(differences),"warnings":warnings}

if __name__=="__main__":
    main(run,EXAMPLE,"Join reviewed observations without row expansion and reconcile named metrics")
