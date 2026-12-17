"""Profiles and contrasts for multiple independent groups or continuous predictors."""
import sys
sys.dont_write_bytecode=True
import math, statistics
from collections import Counter,defaultdict
from caseio import table,info,needcols,pos,canonical,numeric,fmt,require,write_text,write_csv,read_csv,dump

def quantile(xs,p):
    i=(len(xs)-1)*p
    j=math.floor(i); d=i-j
    return xs[j] if d==0 else math.fsum([xs[j]*(1-d),xs[j+1]*d])

def profile(a):
    if not a:return {"n":0}
    x=sorted(a)
    q1,med,q3=[quantile(x,k) for k in (.25,.5,.75)]
    lo=q1-1.5*(q3-q1);hi=q3+1.5*(q3-q1)
    r=dict(n=len(x),mean=statistics.fmean(x),median=med,q1=q1,q3=q3,min=x[0],max=x[-1],
           sd=statistics.stdev(x) if len(x)>1 else None,fences=[lo,hi],outside_fences=sum(y<lo or y>hi for y in x))
    if 3<=len(x)<=5000 and x[0]!=x[-1]:
        try:
            from scipy.stats import shapiro
            test=shapiro(x)
            if math.isfinite(test.pvalue):
                r["shapiro_p"]=float(test.pvalue)
        except (ValueError,ImportError,OverflowError):pass
    return r

def omnibus(groups,beta):
    k=len(groups); n=sum(map(len,groups))
    require(k>=2 and min(map(len,groups))>1,"each independent group needs two identified observations")
    variances=[statistics.variance(g) for g in groups]
    require(min(variances)>0,"no Welch F with a constant group")
    w=[len(g)/s for g,s in zip(groups,variances)]
    total=math.fsum(w)
    means=list(map(statistics.fmean,groups))
    center=math.fsum(mu*(v/total) for mu,v in zip(means,w))
    correction=math.fsum((1-v/total)**2/(len(g)-1) for v,g in zip(w,groups))/(k*k-1)
    num=math.fsum(v*(mu-center)**2 for v,mu in zip(w,means))/(k-1)
    F=num/(1+2*(k-2)*correction);df1=k-1;df2=1/(3*correction)
    p=beta(df2/2,df1/2,df2/(df2+df1*F))
    full=[x for g in groups for x in g]
    grand=statistics.fmean(full)
    eta=math.fsum(len(g)*(a-grand)**2 for a,g in zip(means,groups))/math.fsum((x-grand)**2 for x in full)
    result=dict(method="Welch one-way F",F=F,df1=df1,df2=df2,p=p,n=n,descriptive_eta_squared=eta,
                effect_note="ordinary sample between/total sum of squares, not a Welch-adjusted effect")
    try:
        from scipy.stats import levene
        dev=[]
        for a in groups:
            med=statistics.median(a)
            dev.append([abs(x-med) for x in a])
        if any(max(z)!=min(z) for z in dev):
            test=levene(*groups,center="median")
            if math.isfinite(test.pvalue):result["brown_forsythe_p"]=float(test.pvalue)
    except (ValueError,ImportError,OverflowError):pass
    return result

def linear(pairs,conf,probability,critical):
    n=len(pairs);require(n>=3,"at least three distinct independent units are required")
    x,y=map(list,zip(*pairs))
    xbar,ybar=map(statistics.fmean,(x,y))
    u=[a-xbar for a in x];v=[b-ybar for b in y]
    xx=math.fsum(z*z for z in u);yy=math.fsum(z*z for z in v)
    require(xx>0 and yy>0,"constant predictor or response")
    cross=math.fsum(a*b for a,b in zip(u,v))
    b=cross/xx;a=ybar-b*xbar;r=cross/(math.sqrt(xx)*math.sqrt(yy))
    residuals=[q-b*p for p,q in zip(u,v)]
    sse=math.fsum(z*z for z in residuals)
    r=max(-1,min(1,r))
    result={"method":"unweighted OLS, intercept","n":n,"slope":b,"intercept":a,"pearson_r":r,
            "r_squared":r*r,"df":n-2,"residuals":profile(residuals),"confidence":conf}
    if sse<=yy*1e-28:
        result["uncertainty"]="near-exact fit, no classical test reported"
    else:
        se=math.sqrt(sse/(n-2)/xx);h=critical(conf,n-2)*se
        result.update(se=se,ci=[b-h,b+h],p=probability(b/se,n-2))
    return result

def survey(root,cfg,out,api):
    beta,probability,critical,infer,adjust=api
    data,meta=table(root,cfg["source"])
    ident=cfg.get("id");group=cfg.get("group");predictor=cfg.get("x")
    mode=cfg["mode"];metrics=cfg["outcomes"]
    require(mode in ("profile","omnibus","linear"),"choose profile, omnibus or linear")
    require(mode!="omnibus" or group,"select a grouping field")
    require(mode!="linear" or predictor and not group,"supply one predictor and no grouping field")
    require(isinstance(metrics,list) and metrics and all(isinstance(c,str) and c for c in metrics) and len(set(metrics))==len(metrics),"unique outcome list")
    base=[k for k in (ident,group,predictor) if k]
    require(len(base+metrics)==len(set(base+metrics)),"distinct role columns needed")
    needcols(meta,base+metrics)
    missing={canonical(q) for q in cfg.get("missing",["","NA"])}|{""}
    require("0" not in missing,"clarify null versus zero before proceeding")
    conf=float(numeric(cfg.get("confidence",.95)));require(.5<conf<1,"invalid confidence")
    if not ident and mode!="profile":require(cfg.get("rows_are_independent") is True,"supply an ID or explicitly confirm independent records")
    idcounts=Counter(canonical(r[ident]) for r in data) if ident else {}
    if cfg.get("reference"):
        ref,refmeta=table(root,cfg["reference"]);needcols(refmeta,base+metrics)
        def normalize(value):
            if canonical(value) in missing:return "null"
            try:return fmt(numeric(value))
            except ValueError:return "text:"+canonical(value)
        def idx(rows):
            return Counter(tuple([canonical(r[k]) for k in (ident,group) if k]+[normalize(r[k]) for k in ([predictor] if predictor else [])+metrics]) for r in rows)
        a,b=idx(data),idx(ref)
        if a!=b:
            write_text(out/"discrepancies.json",dump({"source_only":list((a-b).elements()),"reference_only":list((b-a).elements())}))
            return {"status":"needs_review","input":info(meta),"reference":info(refmeta),"warnings":["resolve source differences before analysis"]}
    results=[];ledger=[];problems=[];contrasts=[];primary=[]
    units=cfg.get("units",{})
    for column in metrics:
        entries=[];by=defaultdict(list);pairs=[];seen=defaultdict(dict)
        r=dict(outcome=column,unit=units.get(column,""),mode=mode,groups={},family="planned outcomes")
        results.append(r)
        def value(k,row):
            raw=canonical(row[k]);d=numeric(raw);z=float(d)
            require(math.isfinite(z) and (z!=0 or d==0) and seen[k].get(z,d)==d,"value outside float resolution")
            seen[k][z]=d;return z
        for i,row in enumerate(data):
            key=canonical(row[ident]) if ident else str(pos(meta,i))
            label=canonical(row[group]) if group else "all"
            e={"outcome":column,"id":key,"group":label,"source_row":pos(meta,i),
               "raw":row[column],"x":row[predictor] if predictor else "","disposition":"included","outside_fence":""}
            entries.append(e);ledger.append(e)
            if ident and (not key or idcounts[key]!=1):e["disposition"]="unresolved_id"
            elif group and label in missing:e["disposition"]="missing_group"
            elif canonical(row[column]) in missing:e["disposition"]="missing_outcome"
            elif predictor and canonical(row[predictor]) in missing:e["disposition"]="missing_predictor"
            else:
                try:
                    y=value(column,row)
                    if predictor:pairs.append((value(predictor,row),y))
                    by[label].append(y)
                except (ValueError,ArithmeticError):e["disposition"]="invalid_numeric"
        states=dict(Counter(e["disposition"] for e in entries));r["rows_by_reason"]=states
        r["groups"]={g:profile(a) for g,a in sorted(by.items())}
        for e in entries:
            if e["disposition"]=="included":
                a,b=r["groups"][e["group"]]["fences"]
                e["outside_fence"]=int(not (a<=float(numeric(e["raw"]))<=b))
        try:
            require(by,"no retained records")
            require(not set(states)&{"invalid_numeric","unresolved_id"},"resolve record identities and invalid values")
            if mode=="linear":
                r.update(linear(pairs,conf,probability,critical));r["x"]=predictor
                if "uncertainty" in r:problems.append(column+" | "+r["uncertainty"])
            if mode=="omnibus":
                order=cfg.get("order",sorted(by))
                require(isinstance(order,list) and set(order)==set(by) and len(order)==len(by),"order must list all observed nonempty groups once")
                r["order"]=order;r.update(omnibus([by[k] for k in order],beta))
                if cfg.get("pairwise",False):
                    require(len(order)<=24,"reduce contrasts to pre-specified pairs")
                    for j,a in enumerate(order):
                        for b in order[j+1:]:
                            contrasts.append(dict(outcome=column,levels=[a,b],family=column,unit=r["unit"],**infer(by[a],by[b],"welch",conf)))
        except (ValueError,ArithmeticError) as e:
            r["withheld"]=str(e);problems.append(column+" | "+str(e))
        if mode!="profile":primary.append(r)
    method=cfg.get("adjust","holm")
    adjust(primary,method);adjust(contrasts,method)
    schema=["outcome","id","group","source_row","raw","x","disposition","outside_fence"]
    write_csv(out/"observations.csv",ledger,schema)
    reread=read_csv(out/"observations.csv")
    require(len(reread)==len(data)*len(metrics),"ledger incomplete")
    write_text(out/"estimates.json",dump(results));write_text(out/"contrasts.json",dump(contrasts))
    report=["# 分析记录","",f"共 {len(data)} 条记录。按指标分别取有效观测，四分位数按线性插值计算。围栏外的值只标记，不自动删除。",""]
    for r in results:
        label=r["outcome"];report.extend(["## "+label+" "+r["unit"],""])
        for g,s in r["groups"].items():
            assert_count=sum(q["outcome"]==label and q["group"]==g and q["disposition"]=="included" for q in reread)
            require(assert_count==s["n"],"group count changed on readback")
            report.append(f"- {g}，n={s['n']}，均值 {s['mean']:.8g}，中位数 {s['median']:.8g}，四分位区间 [{s['q1']:.8g}, {s['q3']:.8g}]，围栏外 {s['outside_fences']} 条。")
        if "withheld" in r:report.append("暂缓推断。"+r["withheld"])
        if "F" in r:report.append(f"\nWelch F({r['df1']}, {r['df2']:.6g}) = {r['F']:.8g}。总体比较不能直接指明哪两组有差异。")
        if "slope" in r:report.append(f"\n{r['x']} 每增加一个单位，拟合均值变化 {r['slope']:.8g}，R² = {r['r_squared']:.8g}。")
        if "ci" in r:
            report.append(f"\n斜率的 {r['confidence']:.1%} 未校正区间为 [{r['ci'][0]:.8g}, {r['ci'][1]:.8g}]。")
        if "p" in r:report.append(f"\n原始 p = {r['p']:.8g}，按 {method} 校正后为 {r['p_adjusted']:.8g}。")
        report.append("")
    if contrasts:report.append("组间比较另见 contrasts.json。每项指标下的比较单独校正，各区间为未校正区间。")
    report.append("观测独立性须由采样设计支持。相关和线性拟合不构成因果证据。")
    write_text(out/"interpretation.md","\n".join(report)+"\n")
    return {"status":"needs_review" if problems else "ok","warnings":problems,"input":info(meta),"outcomes":metrics,
            "reference":info(refmeta) if cfg.get("reference") else None,"contrasts":len(contrasts),"mode":mode}
