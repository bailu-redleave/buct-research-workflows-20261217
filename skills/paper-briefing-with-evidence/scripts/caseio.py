"""Small, side-effect free input adapters and a write-once case runner. Python 3.9+."""
import sys
sys.dont_write_bytecode = True
import argparse, csv, hashlib, io, json, math, os, re, sqlite3, tempfile, unicodedata
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path

def require(x, message):
    if not x:
        raise ValueError(message)

def unique(pairs):
    out = {}
    for k, v in pairs:
        require(k not in out, "duplicate JSON field: " + str(k))
        out[k] = v
    return out

def bad(x):
    raise ValueError("invalid numeric constant: " + str(x))

def checked_float(s):
    x = float(s)
    if not math.isfinite(x):
        bad(s)
    return x

def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique,
                      parse_float=checked_float, parse_constant=bad)

def plain(x):
    if isinstance(x, Decimal):
        require(x.is_finite(), "non-finite decimal")
        return fmt(x)
    if isinstance(x, Path):
        return x.name
    if isinstance(x, (set, frozenset)):
        return sorted(x)
    raise TypeError("not JSON data: " + type(x).__name__)

def dump(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, allow_nan=False,
                      default=plain, indent=2) + "\n"

def fmt(v):
    if v == 0:
        return "0"
    s = format(v, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s

def numeric(v):
    if isinstance(v, bool) or v is None:
        raise ValueError("not a number")
    s = str(v).strip().replace("−", "-")
    require(re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", s), "invalid number")
    try:
        q = Decimal(s)
    except InvalidOperation as e:
        raise ValueError("invalid decimal") from e
    require(q.is_finite() and abs(q.as_tuple().exponent) <= 600 and len(q.as_tuple().digits) <= 600, "number out of range")
    return q

def canonical(x, fold=False):
    v = unicodedata.normalize("NFC", "" if x is None else str(x)).strip()
    return v.casefold() if fold else v

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda:f.read(1024*1024), b""):
            h.update(b)
    return h.hexdigest()

def child(root, name):
    require(isinstance(name, str) and name.strip(), "missing relative input name")
    root = Path(root).resolve()
    q = (root / name).resolve()
    require(q != root and root in q.parents and q.is_file(), "input outside case or missing: " + str(name))
    return q

def unpack_rows(rows, start=2):
    it = iter(rows)
    heads = next(it, None)
    require(heads, "missing header")
    cols = [canonical(v) for v in heads]
    require(all(cols) and len(cols) == len(set(cols)), "empty or repeated column")
    data = []
    for index, values in enumerate(it, start):
        values = list(values)
        if not values:
            values = [""] * len(cols)
        require(len(cols) == len(values), "row width mismatch at record " + str(index))
        data.append({c: "" if v is None else str(v) for c, v in zip(cols, values)})
    return cols, data

def table(root, spec):
    spec = {"file":spec} if isinstance(spec,str) else spec
    file = child(root, spec["file"])
    ext = file.suffix.lower()
    meta = {"name":spec["file"], "sha256":sha(file)}
    if ext in (".csv",".tsv",".txt"):
        raw = file.read_bytes()
        enc = spec.get("encoding", "utf-8-sig")
        if "encoding" not in spec and raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            enc = "utf-16"
        sep = spec.get("delimiter", "\t" if ext == ".tsv" else ",")
        require(sep in ("\t", ",", ";", "|"), "set one supported delimiter")
        text = raw.decode(enc, errors="strict")
        require("\x00" not in text, "check input encoding")
        stream = csv.reader(io.StringIO(text,newline=""), delimiter=sep, strict=True)
        lines = []
        def physical():
            while True:
                pos = stream.line_num + 1
                v = next(stream, None)
                if v is None:
                    return
                lines.append(pos)
                yield v
        cols,data = unpack_rows(physical())
        meta.update(encoding=enc, delimiter=sep, positions=lines[1:])
    elif ext in (".db", ".sqlite", ".sqlite3"):
        db = sqlite3.connect(file.as_uri()+"?mode=ro", uri=True, timeout=2)
        try:
            db.execute("PRAGMA query_only = ON")
            names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'") if not r[0].startswith("sqlite_")}
            name = spec.get("table")
            require(name in names, "choose a physical database table: " + ", ".join(sorted(names)[:12]))
            cur = db.execute('SELECT * FROM "' + name.replace('"','""') + '"')
            cols,data = unpack_rows(([col[0] for col in cur.description], *cur.fetchall()))
            meta.update(table=name)
        finally:
            db.close()
    elif ext == ".xlsx":
        try:
            import openpyxl
        except ImportError as e:
            raise ValueError("XLSX requires openpyxl or a lossless UTF-8 CSV export") from e
        wb = openpyxl.load_workbook(file, read_only=True, data_only=False, keep_links=False)
        try:
            name = spec.get("sheet",wb.sheetnames[0] if len(wb.sheetnames)==1 else None)
            require(name in wb.sheetnames,"choose one worksheet")
            sheet = wb[name]
            def values():
                for line in sheet.iter_rows():
                    require(all(c.data_type not in ("f","e") for c in line),"formula or error cell must be resolved upstream")
                    yield [c.value.isoformat() if hasattr(c.value, "isoformat") else c.value for c in line]
            cols,data=unpack_rows(values())
            meta["sheet"]=name
        finally:
            wb.close()
    elif ext == ".json":
        items=read_json(file)
        require(isinstance(items,list) and items and all(isinstance(r, dict) for r in items), "need a nonempty JSON row array")
        cols=list(items[0])
        require(all(set(r)==set(cols) and all(isinstance(v,(str,int,float,type(None))) and not isinstance(v,bool) for v in r.values()) for r in items),"heterogeneous or nested row")
        cols,data=unpack_rows([cols]+[[r[c] for c in cols] for r in items])
    else:
        raise ValueError("expected CSV, TSV, JSON rows, XLSX or SQLite")
    meta.update(rows=len(data),columns=cols)
    return data,meta

def pos(meta,i):
    return meta["positions"][i] if "positions" in meta else i+2

def info(meta):
    return {k:v for k,v in meta.items() if k!="positions"}

def needcols(meta,names):
    missing=[str(x) for x in names if x not in meta["columns"]]
    require(not missing,"missing columns: "+", ".join(missing))

def write_text(path,s):
    with Path(path).open("x",encoding="utf-8",newline="\n") as f:
        f.write(s)

def write_csv(path,rows,cols):
    with Path(path).open("x",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=cols,lineterminator="\n",extrasaction="raise")
        w.writeheader()
        for row in rows:
            w.writerow({k:(fmt(v) if isinstance(v,Decimal) else v) for k,v in row.items()})

def read_csv(path):
    with Path(path).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f,strict=True))

def manifest(out):
    return [{"file":p.relative_to(out).as_posix(),"bytes":p.stat().st_size,"sha256":sha(p)}
            for p in sorted(out.rglob("*")) if p.is_file() and p!=out/"audit.json"]

def verify_manifest(out):
    out=Path(out)
    d=read_json(out/"audit.json")
    require(d["files"]==manifest(out),"output file set or digest changed")
    return d

def execute(run,source,rules,out):
    source=Path(source).resolve()
    require(source.is_dir(),"input must be a directory")
    cfg=read_json(rules)
    require(isinstance(cfg,dict),"rules must be an object")
    out=Path(out).resolve()
    require(not out.exists(),"choose a fresh output directory")
    out.mkdir(parents=True, exist_ok=False)
    try:
        with localcontext() as ctx:
            ctx.prec=1300
            result=run(source,cfg,out)
        require(result.get("status") in ("ok","partial","needs_review"),"invalid internal status")
        write_text(out/"rules.json",dump(cfg))
        result.update(rule_sha256=sha(rules), runtime=sys.version.split()[0], files=manifest(out))
        write_text(out/"audit.json",dump(result))
        return verify_manifest(out)
    except Exception as e:
        if not (out/"failure.json").exists():
            write_text(out/"failure.json",dump({"status":"incomplete","failure":type(e).__name__,"detail":str(e)[:800]}))
        raise

def main(run, sample, title):
    parser=argparse.ArgumentParser(description=title)
    sub=parser.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("init",help="write a worked example config to a fresh file")
    a.add_argument("rules",type=Path)
    a=sub.add_parser("build",help="write evidence and artifacts to a new directory")
    a.add_argument("source",type=Path)
    a.add_argument("rules",type=Path)
    a.add_argument("output",type=Path)
    a=sub.add_parser("verify",help="validate file list and SHA-256 after delivery")
    a.add_argument("output",type=Path)
    arg=parser.parse_args()
    try:
        if arg.cmd=="init":
            write_text(arg.rules,dump(sample))
            print("Example only. Read the case and adapt all field names, units and constraints.")
            return
        d=execute(run,arg.source,arg.rules,arg.output) if arg.cmd=="build" else verify_manifest(arg.output)
        print(d["status"],len(d["files"]),"artifacts. Read audit.json and verify against the case contract.")
        for s in d.get("warnings",[])[:6]:
            print(str(s)[:240])
    except Exception as e:
        print(type(e).__name__+": "+str(e)[:600], file=sys.stderr)
        raise SystemExit(2)
