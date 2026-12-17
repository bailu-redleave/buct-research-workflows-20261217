"""Two-group inference with a declared estimand, identities, and retained exclusions."""
import sys
sys.dont_write_bytecode=True
import itertools, math, statistics
from collections import Counter, defaultdict
from caseio import (main, table, info, needcols, pos, canonical, numeric, fmt, require, write_text,
                    write_csv, read_csv, dump)

EXAMPLE={"source":"study.csv","id":"station","group":"setting","levels":["B","A"],
 "missing":["","NA"],"confidence":0.95,"adjust":"holm",
 "comparisons":[{"name":"output","value":"voltage","unit":"mV","test":"welch","family":"primary"}]}

def cf(a,b,x):
    small=1e-290
    def nz(v):
        return v if abs(v)>small else math.copysign(small,v)
    c=1.0; d=1/nz(1-(a+b)*x/(a+1)); y=d
    for k in range(1,501):
        j=2*k
        for coef in [k*(b-k)*x/((a-1+j)*(a+j)),
                     -(a+k)*(a+b+k)*x/((a+j)*(a+1+j))]:
            d=1/nz(1+coef*d); c=nz(1+coef/c)
            mult=d*c
            y*=mult
        if abs(mult-1)<3e-14:
            return y
    raise ValueError("incomplete beta failed to converge")

def ibeta(a,b,x):
    if x<=0: return 0.0
    if x>=1: return 1.0
    factor=math.exp(math.lgamma(a+b)-math.lgamma(a)-math.lgamma(b)+a*math.log(x)+b*math.log1p(-x))
    v=factor*cf(a,b,x)/a if x<(a+1)/(a+b+2) else 1-factor*cf(b,a,1-x)/b
    return max(0.0,min(1.0,v))

def probability(t,df):
    require(math.isfinite(t) and df>0 and math.isfinite(df),"unstable t statistic")
    return ibeta(df/2,0.5,df/(df+t*t))

def critical(conf,df):
    a,b=0.0,1.0
    while probability(b,df)>1-conf:
        b*=2
        require(b<1e9,"extreme interval probability")
    for _ in range(84):
        m=(a+b)/2
        if probability(m,df)>1-conf:
            a=m
        else:
            b=m
    return (a+b)/2

def describe(a):
    if not a: return {"n":0}
    return {"n":len(a),"mean":statistics.fmean(a),"median":statistics.median(a),
            "sd":statistics.stdev(a) if len(a)>1 else None,"min":min(a),"max":max(a)}

def infer(x,y,method,conf):
    n,m=len(x),len(y)
    require(n>0 and m>0,"both levels need observations")
    require(method in ("welch","paired_t","sign","permutation","fisher"),"unsupported method")
    require(all(math.isfinite(v) for v in x+y),"nonfinite input")
    paired=method in ("paired_t","sign")
    require(not paired or n==m,"unmatched pairs")
    diff=[a-b for a,b in zip(x,y)] if paired else []
    delta=statistics.fmean(diff) if paired else math.fsum([statistics.fmean(x),-statistics.fmean(y)])
    require(math.isfinite(delta),"effect cannot be represented")
    r={"effect":delta,"estimand":"mean(level 1) minus mean(level 2)","ci":None,"confidence":None,
       "method":method,"level1":describe(x),"level2":describe(y),"sidedness":"two-sided"}
    if method in ("paired_t","welch"):
        require(n>1 and m>1,"at least two independent units per comparison arm or two complete pairs")
        if paired:
            se=statistics.stdev(diff)/math.sqrt(n)
            df=n-1
            r["estimand"]="mean of within-pair differences"
        else:
            a=statistics.variance(x)/n; b=statistics.variance(y)/m
            require(a+b>0,"zero combined sampling variance")
            se=math.sqrt(a+b)
            df=1/((a/(a+b))**2/(n-1)+(b/(a+b))**2/(m-1))
        require(se>0 and math.isfinite(se),"zero or invalid standard error")
        t=delta/se
        q=critical(conf,df)
        r.update(se=se,df=df,statistic=t,p=probability(t,df),confidence=conf,ci=[delta-q*se,delta+q*se])
    elif method=="sign":
        pos=sum(v>0 for v in diff); neg=sum(v<0 for v in diff)
        total=pos+neg
        require(total>0,"every pair tied")
        k=min(pos,neg)
        if total<=512:
            p=min(1,2*sum(math.comb(total,i) for i in range(k+1))/(1<<total))
        else:
            p=min(1,2*ibeta(total-k,k+1,0.5))
        r.update(effect=(pos-neg)/total,estimand="positive minus negative fraction among non-tied pairs",
                 p=p,positive=pos,negative=neg,ties=n-total,median_difference=statistics.median(diff))
    elif method=="permutation":
        pool=x+y; ways=math.comb(n+m,n)
        require(ways<=200000,"exact enumeration too large; choose a justified design")
        ge=0
        for combo in itertools.combinations(range(n+m),n):
            left=set(combo)
            val=statistics.fmean(pool[i] for i in left)-statistics.fmean(v for i,v in enumerate(pool) if i not in left)
            ge+=abs(val)>=abs(delta) or math.isclose(abs(val),abs(delta),rel_tol=1e-12,abs_tol=0)
        r.update(permutations=ways,extreme=ge,p=ge/ways)
    elif method=="fisher":
        require(all(v in (0,1) for v in x+y),"Fisher requires binary 0/1 observations")
        a=int(sum(x)); c=int(sum(y)); s=a+c
        require(0<s<n+m,"no variation in binary outcome")
        require(n+m<=10000,"use a specialized exact package for larger contingency tables")
        def weight(k):
            return math.comb(n,k)*math.comb(m,s-k)
        w=weight(a)
        numer=sum(j for j in (weight(i) for i in range(max(0,s-m),min(n,s)+1)) if j<=w)
        r.update(estimand="risk difference (level 1 minus level 2)",table=[[a,n-a],[c,m-c]],
                 p=numer/math.comb(n+m,s))
    return r

def adjust(rows,method):
    require(method in ("holm","bh","none"),"use holm, bh, or none")
    by=defaultdict(list)
    for row in rows:
        by[row["family"]].append(row)
    for family,items in by.items():
        ranked=sorted([r for r in items if "p" in r],key=lambda r:r["p"])
        m=len(items)
        work=list(enumerate(ranked))
        if method=="bh": work.reverse()
        prev=1 if method=="bh" else 0
        for j,r in work:
            p=r["p"]
            q=max(prev,(m-j)*p) if method=="holm" else min(prev,m*p/(j+1)) if method=="bh" else p
            prev=min(1,q)
            r["p_adjusted"]=prev
            r["family_size"]=m
            r["correction"]=method

def run(root,cfg,out):
    if cfg.get("mode","contrast")!="contrast":
        from survey import survey
        return survey(root,cfg,out,(ibeta,probability,critical,infer,adjust))
    rows,meta=table(root,cfg["source"])
    idcol=cfg["id"]; gcol=cfg["group"]
    lev=cfg["levels"]; tests=cfg["comparisons"]
    require(isinstance(lev,list) and len(lev)==2 and all(isinstance(v,str) and canonical(v)==v and v for v in lev) and len(set(lev))==2,"supply two distinct group labels in direction order")
    require(isinstance(tests,list) and tests and len({s["name"] for s in tests})==len(tests),"unique comparison names required")
    require(idcol!=gcol,"identifier and group are distinct")
    needcols(meta,[idcol,gcol])
    confidence=float(numeric(cfg.get("confidence","0.95")))
    require(0.5<confidence<1,"confidence must be between 0.5 and 1")
    missing={canonical(v) for v in cfg.get("missing",[""])}|{""}
    require("0" not in missing,"zero is a measurement, recode explicit sentinel codes upstream")
    output=[]; ledger=[]; warnings=[]; refmeta=None
    if cfg.get("reference"):
        reference,refmeta=table(root,cfg["reference"])
        fields=[idcol,gcol]+[s["value"] for s in tests]
        needcols(meta,fields); needcols(refmeta,fields)
        def indexed(seq):
            def token(v):
                if canonical(v) in missing: return "NA"
                try: return fmt(numeric(v))
                except ValueError: return "text:"+canonical(v)
            return Counter(tuple([canonical(row[idcol]),canonical(row[gcol])]+[token(row[c]) for c in fields[2:]]) for row in seq)
        a,b=indexed(rows),indexed(reference)
        if a!=b:
            write_text(out/"discrepancies.json",dump({"source_only":list((a-b).elements()),"reference_only":list((b-a).elements())}))
            return {"status":"needs_review","input":info(meta),"reference":info(refmeta),"warnings":["sources disagree by identity or value; inference withheld"]}
    for spec in tests:
        name=spec["name"]; val=spec["value"]; method=spec["test"]; family=spec.get("family","main")
        result={"name":name,"family":family,"unit":spec.get("unit",""),"levels":lev,"method":method}
        output.append(result)
        entries=[]; seen=defaultdict(list); parsed={}; floatmap={}
        try:
            needcols(meta,[val])
            require(val not in (idcol,gcol),"invalid outcome column")
            for i,row in enumerate(rows):
                ident=canonical(row[idcol]); group=canonical(row[gcol]); raw=canonical(row[val])
                entry={"analysis":name,"source_row":pos(meta,i),"id":ident,"group":group,"raw":row[val],"disposition":"candidate"}
                entries.append(entry); ledger.append(entry)
                if group not in lev:
                    entry["disposition"]="other_level" if group else "missing_level"
                    continue
                if not ident:
                    entry["disposition"]="missing_id"
                    continue
                key=(ident,group)
                seen[key].append(entry)
                if raw in missing:
                    entry["disposition"]="missing_outcome"
                    continue
                try:
                    exact=numeric(raw)
                    z=float(exact)
                    require(math.isfinite(z) and (z!=0 or exact==0),"float range")
                    require(z not in floatmap or floatmap[z]==exact,"resolution loss")
                    floatmap[z]=exact
                    parsed[key]=z
                except (ValueError,OverflowError):
                    entry["disposition"]="invalid_or_lost_precision"
            candidates=set(parsed)
            for key,group in seen.items():
                if len(group)>1:
                    for entry in group:
                        entry["disposition"]="duplicate_id_level"
                    candidates.discard(key)
            require(not any(e["disposition"] in ("duplicate_id_level","invalid_or_lost_precision","missing_id","missing_level") for e in entries),"resolve identifiers, duplicates and invalid outcomes before inference")
            sets=[{k for k,g in candidates if g==level} for level in lev]
            if method in ("paired_t","sign"):
                matched=sorted(sets[0]&sets[1]); ids=[matched,matched]
            else:
                require(not {a for a,b in seen if b==lev[0]}.intersection({a for a,b in seen if b==lev[1]}),"IDs repeated across independent groups; inspect the pairing design")
                ids=[sorted(s) for s in sets]
            chosen={(key,group) for group,groupids in zip(lev,ids) for key in groupids}
            for entry in entries:
                if entry["disposition"]=="candidate":
                    entry["disposition"]="included" if (entry["id"],entry["group"]) in chosen else "unpaired"
            x,y=[[parsed[(key,group)] for key in groupids] for group,groupids in zip(lev,ids)]
            result.update(infer(x,y,method,confidence))
        except (ValueError,ArithmeticError,statistics.StatisticsError) as err:
            result["withheld"]=str(err)
            warnings.append(name+" | "+str(err))
            for entry in entries:
                if entry["disposition"]=="candidate":
                    entry["disposition"]="pending_review"
        result["rows_by_reason"]=dict(Counter(e["disposition"] for e in entries))
    adjust(output,cfg.get("adjust","holm"))
    write_csv(out/"observations.csv",ledger,["analysis","source_row","id","group","raw","disposition"])
    restored=read_csv(out/"observations.csv")
    for result in output:
        if "p" not in result:
            continue
        chosen=[e for e in restored if e["analysis"]==result["name"] and e["disposition"]=="included"]
        for i,group in enumerate(lev,1):
            require(sum(e["group"]==group for e in chosen)==result["level"+str(i)]["n"],"group size drift")
    write_text(out/"estimates.json",dump(output))
    header=["# 两组比较","",f"比较方向为 {lev[0]} 减 {lev[1]}。按独立标识符计数，缺测不补零。各区间为未做多重校正的双侧区间。",""]
    for r in output:
        header+=["## "+r["name"],""]
        if "withheld" in r:
            header+=["暂不推断。"+r["withheld"],""]
            continue
        ci=r["ci"]
        interval=(f"{r['confidence']:.1%} 区间 [{ci[0]:.8g}, {ci[1]:.8g}]" if ci else "该方法未提供区间")
        header+=[f"{r['method']}，两组有效样本数分别为 {r['level1']['n']} 和 {r['level2']['n']}。",f"{r['estimand']} = {r['effect']:.8g} {r['unit'] if r['method'] not in ('sign','fisher') else ''}，{interval}。",f"双侧 p = {r['p']:.8g}，{r['correction']} 处理后为 {r['p_adjusted']:.8g}。校正族 {r['family']} 共预设 {r['family_size']} 项。",""]
    header+=["检验依赖指定设计和独立性假设。选择性缺失或未处理的聚类会影响解释。结果不能单独支持因果推断。"]
    write_text(out/"interpretation.md","\n".join(header)+"\n")
    return {"status":"needs_review" if warnings else "ok","input":info(meta),"reference":info(refmeta) if refmeta else None,
            "tested":sum("p" in r for r in output),"planned":len(output),"warnings":warnings}

if __name__=="__main__":
    main(run,EXAMPLE,"Audit denominators and estimate pre-specified two-group comparisons")
