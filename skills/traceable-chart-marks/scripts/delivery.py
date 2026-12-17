"""Read a supplied case contract and audit a proposed result against actual artifacts."""
import sys
sys.dont_write_bytecode = True
import json, re, argparse, csv, sqlite3, shutil, tempfile, zipfile, hashlib
from pathlib import Path
from caseio import read_json, require, write_text, dump, sha

def inspect_file(path):
    result={"bytes":path.stat().st_size,"sha256":sha(path)}
    suffix=path.suffix.lower()
    try:
        if suffix in (".sqlite",".sqlite3",".db"):
            con=sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=3)
            try:
                con.execute("PRAGMA query_only=ON")
                result["tables"]={}
                for name, in con.execute("select name from sqlite_master where type='table' order by name limit 40"):
                    if name.startswith("sqlite_"):continue
                    key='"'+name.replace('"','""')+'"'
                    cols=con.execute('select * from '+key+' limit 0').description
                    result["tables"][name]=[r[0] for r in cols]
            finally: con.close()
        elif suffix in (".csv",".tsv",".txt",".md",".json",".yml",".yaml"):
            with path.open("rb") as f:buf=f.read(8192)
            for enc in (["utf-16"] if buf.startswith((b"\xff\xfe",b"\xfe\xff")) else ["utf-8-sig","gb18030"]):
                try:
                    import codecs
                    content=codecs.getincrementaldecoder(enc)("strict").decode(buf,final=False)
                    result["encoding_candidate"]=enc
                    result["head"]=content[:900]
                    break
                except UnicodeError:continue
        elif suffix==".pptx":
            with zipfile.ZipFile(path) as deck:
                result["slides"]=sum(bool(re.fullmatch(r"ppt/slides/slide\d+\.xml",k)) for k in deck.namelist())
                result["media"]=sum(k.startswith("ppt/media/") for k in deck.namelist())
        elif suffix in (".png",".jpg",".jpeg",".tif",".tiff"):
            try:
                from PIL import Image
                with Image.open(path) as im:result.update(pixels=list(im.size),mode=im.mode)
            except ImportError:pass
    except (OSError,ValueError,sqlite3.Error,zipfile.BadZipFile) as e:
        result["inspection_issue"]=str(e)[:145]
    return result

def declared(contract):
    """Only expand explicit top-level field declarations. Never invent status values."""
    if isinstance(contract,list):
        return [e if isinstance(e,str) else e.get("name",e.get("field")) for e in contract if isinstance(e,(str,dict))]
    if not isinstance(contract,dict):return []
    for name in ("required","required_fields","required_keys","fields","output_fields","result_fields"):
        value=contract.get(name)
        if isinstance(value,list):return declared(value)
        if isinstance(value,dict):return list(value)
    for key in ("result_json","result.json","schema","result_schema"):
        if isinstance(contract.get(key),dict):return declared(contract[key])
    if isinstance(contract.get("properties"),dict):return []
    ignored={"optional","optional_fields","files","artifacts","output_files","constraints","notes","description","instructions","additionalProperties","type","properties","version","$schema","examples","example","allowed_status","required_files","required_artifacts"}
    return [k for k in contract if k not in ignored]

def scan(root,dest):
    case=read_json(root/"case.json")
    require("case_id" in case and "output_contract" in case,"inspect the case by hand; case_id or output_contract not found")
    spec=case["output_contract"];keys=[k for k in declared(spec) if isinstance(k,str) and k]
    entries={p.relative_to(root).as_posix():inspect_file(p) for p in sorted(root.rglob("*")) if p.is_file() and not p.is_symlink() and root.resolve() in p.resolve().parents}
    inventory={"case_id":case["case_id"],"output_contract":spec,"candidate_fields":keys,"input":entries}
    write_text(dest,dump(inventory))
    print("case",str(case["case_id"])[:100],"|",len(entries),"files | read the entire contract from",dest.name)
    print("candidate fields",", ".join(keys)[:680])
    for n in list(entries)[:16]:
        e=entries[n];print(n,e["bytes"],str(e.get("pixels",e.get("tables",e.get("head",""))))[:115].replace("\n"," "))

def exact(a,b):
    if type(a) is not type(b):return False
    if isinstance(a,dict):return a.keys()==b.keys() and all(exact(a[k],b[k]) for k in a)
    if isinstance(a,list):return len(a)==len(b) and all(exact(x,y) for x,y in zip(a,b))
    return a==b

def schema_check(value,schema,path="result"):
    if not isinstance(schema,dict):return
    kinds={"string":str,"array":list,"object":dict,"boolean":bool,"number":(int,float),"integer":int,"null":type(None)}
    typ=schema.get("type",[])
    if isinstance(typ,str):typ=[typ]
    if isinstance(typ,list) and typ and all(k in kinds for k in typ):
        require(any((isinstance(value,kinds[k]) and not (isinstance(value,bool) and k in ("number","integer"))) for k in typ),path+" has wrong type")
    if isinstance(schema.get("enum"),list):
        require(any(exact(value,x) for x in schema["enum"]),path+" not in enum")
    if "const" in schema:require(exact(value,schema["const"]),path+" differs from constant")
    if isinstance(value,dict):
        req=schema.get("required",[])
        if isinstance(req,list):require(all(k in value for k in req if isinstance(k,str)),path+" missing nested keys")
        props=schema.get("properties",{})
        if isinstance(props,dict):
            if schema.get("additionalProperties") is False:require(set(value)<=set(props),path+" undeclared field")
            for k in value.keys()&props.keys():schema_check(value[k],props[k],path+"."+k)
    if isinstance(value,list):
        require(len(value)>=schema.get("minItems",0),path+" array too short")
        for i,v in enumerate(value):schema_check(v,schema.get("items"),path+"["+str(i)+"]")
    if isinstance(value,str):
        require(len(value)>=schema.get("minLength",0),path+" string too short")
    if isinstance(value,(int,float)) and not isinstance(value,bool):
        if "minimum" in schema:require(value>=schema["minimum"],path+" below minimum")
        if "maximum" in schema:require(value<=schema["maximum"],path+" above maximum")

def confirm(case_path,result_path,out,required):
    case=read_json(case_path);actual=read_json(result_path)
    require(isinstance(actual,dict) and "case_id" in actual and exact(case["case_id"],actual["case_id"]),"case_id mismatch")
    spec=case["output_contract"]
    missing=[k for k in declared(spec) if k and k not in actual]
    require(not missing,"review missing contract keys: "+str(missing))
    schema=spec
    if isinstance(spec,dict):
        for key in ("result_json","result.json","schema","result_schema"):
            if isinstance(spec.get(key),dict):schema=spec[key];break
    schema_check(actual,schema)
    if isinstance(schema,dict) and not ("properties" in schema or "required" in schema):
        for k in actual.keys()&schema.keys():
            if isinstance(schema[k],dict):schema_check(actual[k],schema[k],k)
    require(not re.search(r'\b(?:UNFILLED|TBD|TODO_FILL)\b',dump(actual)),"unresolved text in result")
    checked={}
    for k in required:
        p=(out/k).resolve()
        require(out.resolve() in p.parents and p.is_file() and p.stat().st_size>0,"missing/empty artifact "+k)
        checked[k]=sha(p)
    return {"case_id":actual["case_id"],"fields":len(actual),"files_checked":checked,"result_sha256":sha(result_path)}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sp=p.add_subparsers(required=True,dest="mode")
    a=sp.add_parser("scan");a.add_argument("input",type=Path);a.add_argument("inventory",type=Path)
    a=sp.add_parser("check");a.add_argument("case",type=Path);a.add_argument("result",type=Path);a.add_argument("output",type=Path);a.add_argument("--file",action="append",default=[])
    args=p.parse_args()
    try:
        if args.mode=="scan":scan(args.input,args.inventory)
        else:
            result=confirm(args.case,args.result,args.output,args.file)
            print("case",result["case_id"],"fields",result["fields"],"file checks",len(result["files_checked"]),"sha256",result["result_sha256"])
            print("Check the original contract manually for narrative rules, conditional fields, and semantics.")
    except Exception as e:
        print(type(e).__name__,str(e)[:640],file=sys.stderr)
        sys.exit(2)

if __name__=="__main__":main()
