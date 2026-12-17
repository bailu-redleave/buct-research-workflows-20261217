"""Optional reproducibility check using independent statistical functions."""
import sys
sys.dont_write_bytecode=True
try:
    import numpy as np
    from scipy import stats
except ImportError as exc:
    raise SystemExit("Install NumPy and SciPy 1.16+ to run this optional comparison") from exc

def compare(a,b,tol=6e-9):
    if not np.allclose(a,b,rtol=tol,atol=tol,equal_nan=False):
        raise ValueError((a,b))

def grid():

    from run import infer
    from survey import omnibus
    from run import ibeta
    r=np.random.default_rng(392855);res=[];cnt=0
    for k in range(100):
        a=r.normal(size=3+k%17);b=r.normal(loc=k%7/9,scale=.2+k%5,size=4+k%23)
        c=r.normal(size=len(a))
        for mode,u,v,reference in [('welch',a,b,stats.ttest_ind(a,b,equal_var=False)),('paired_t',a,c,stats.ttest_rel(a,c))]:
            got=infer(u.tolist(),v.tolist(),mode,.95)
            compare([got["statistic"],got["df"],got["p"],*got["ci"]],[reference.statistic,reference.df,reference.pvalue,*reference.confidence_interval()])
            res.append(abs(got["p"]-reference.pvalue));cnt+=1
        o=omnibus([v.tolist() for v in (a,b,c)],ibeta)
        f=stats.f_oneway(a,b,c,equal_var=False);compare([o["F"],o["p"]],[f.statistic,f.pvalue]);cnt+=1
        u,v=r.integers(1,30,size=2);w,z=r.integers(1,30,size=2)
        fr=infer([1]*u+[0]*v,[1]*w+[0]*z,"fisher",.95);compare(fr["p"],stats.fisher_exact([[u,v],[w,z]]).pvalue);cnt+=1
    print("SciPy reference comparisons",cnt,"max |Δp| (two t families)",max(res))

if __name__=="__main__":
    import argparse
    argparse.ArgumentParser(description=__doc__).parse_args()
    grid()
