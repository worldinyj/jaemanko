#!/usr/bin/env python3
"""Offline metadata triage, not OCR or historical identity proof. Python 3 stdlib."""
import argparse, csv, hashlib, json, re, unicodedata
from pathlib import Path
from collections import Counter

GROUPS = {
    "target": ["고재만","高在萬","高在万","高再萬","高再万","Ko Jae Man","Ko Chae Man","Koh Jae Man","Go Jae Man"],
    "network": ["김두석","金斗石","金田斗石","박인순","김두리","김점용","강판례","김야모","金也模","최달석","崔達碩","김수용","김수영","金秀榮","김인식","서고분","조복희","박열순","김의순","고권식","한상동","韓尙東","한상동","韓尚東","주남선","朱南善","최덕지","崔德支","태매시","太邁施","Maysie Tait","M G Tait"],
    "region": ["통영","統營","統営","용남","龍南","장평","長坪","고성","固城","마산","馬山","부산","釜山","진주","晋州","晉州","경상남도","慶尚南道","Tongyeong","Tongyong","T'ongyong","Pusan","Busan","Masan","Chinju","Jinju","Kyongsang"],
    "religion": ["신사참배","신사불참배","신사참배거부","神社參拜","神社参拝","神社不参拝","神社不參拜","기독교","基督教","基督敎","耶蘇教","耶蘇敎","장로교","長老教","선교사","宣教師","shrine worship","shrine refusal","Christian","Presbyterian","Australian mission"],
    "custody": ["사상범","思想犯","치안유지법","治安維持法","미결수","未決囚","未決","경찰서","警察署","형무소","刑務所","감옥","監獄","구치감","拘置監","유치장","留置場","검사국","檢事局","検事局","예심","豫審","予審","재감인명부","在監人名簿","종결신분장보존부","재소자인명부","출감","出監","석방","釋放","釈放","사법","司法","判決","판결","고등계","高等係","detention","prison","political prisoner"],
    "postwar": ["신사참배피해","피해조사","1952","昭和27","昭和二十七"]
}
SEARCH_FIELDS = ["문서명","자료명","원문명","시기","발신자","발신지","수신자","키워드","검색어","기타사항"]
def norm(value):
    return re.sub(r"[\s·・,.'’\-_/]+", "", unicodedata.normalize("NFKC", str(value or "")).casefold())
def read_csv(path):
    for encoding in ("utf-8-sig","cp949","euc-kr"):
        try:
            with path.open(encoding=encoding,newline="") as file:
                reader=csv.DictReader(file)
                fields=[(x or "").strip() for x in (reader.fieldnames or [])]
                reader.fieldnames=fields
                rows=list(reader)
            if "관리번호" not in fields or not {"문서명","자료명","원문명"}.intersection(fields):
                raise ValueError("Not the expected document catalog: "+str(fields))
            return fields,rows,encoding
        except UnicodeDecodeError:
            continue
    raise ValueError("Unsupported encoding")
def classify(row):
    # Match within fields, never across field boundaries.
    fields=[norm(row.get(k)) for k in SEARCH_FIELDS]
    hits={k:[t for t in dict.fromkeys(v) if any(norm(t) in field for field in fields)] for k,v in GROUPS.items()}
    years=set()
    for field in ("시기","문서명","원문명","기타사항"):
        raw=str(row.get(field) or "")
        years.update(int(y) for y in re.findall(r"(?<!\d)(18\d{2}|19\d{2}|20\d{2})(?!\d)",raw))
        years.update(1925+int(y) for y in re.findall(r"(?:昭和|소화|쇼와)\s*([0-9]{1,2})(?!\d)",raw) if 1<=int(y)<=64)
    era="target_year_hint" if years.intersection(range(1938,1946)) else ("1952_hint" if 1952 in years else ("other_year_hint" if years else "unknown"))
    # Date hints are not verified document dates; no date exclusion.
    if hits["target"]: priority="A"
    elif hits["network"]: priority="B"
    elif hits["region"] and (hits["religion"] or hits["custody"]): priority="C"
    elif hits["religion"] or hits["custody"] or hits["region"]: priority="D"
    else: return None
    score=20*bool(hits["target"])+10*bool(hits["network"])+5*bool(hits["region"])+5*bool(hits["religion"])+5*bool(hits["custody"])+3*(era=="target_year_hint")
    return dict(priority=priority,score=score,year_hint=era,matched_terms=json.dumps({k:v for k,v in hits.items() if v},ensure_ascii=False))
def main():
    p=argparse.ArgumentParser()
    p.add_argument("catalog",type=Path)
    p.add_argument("--out",type=Path,default=Path("microfilm_results"))
    p.add_argument("--expected-rows",type=int,default=17874)
    args=p.parse_args()
    fields,rows,encoding=read_csv(args.catalog)
    args.out.mkdir(parents=True,exist_ok=True)
    found=[]
    # Retain all matches with source row; repeated IDs may represent distinct records.
    for index,row in enumerate(rows,2):
        hit=classify(row)
        if hit:
            found.append({"source_row":index,**hit,**row})
    found.sort(key=lambda r:(r["priority"],-r["score"],r["source_row"]))
    columns=["source_row","priority","score","year_hint","matched_terms"]+fields
    with (args.out/"candidates.csv").open("w",encoding="utf-8-sig",newline="") as file:
        writer=csv.DictWriter(file,fieldnames=columns,extrasaction="ignore")
        writer.writeheader();writer.writerows(found)
    summary={"source_file":args.catalog.name,"sha256":hashlib.sha256(args.catalog.read_bytes()).hexdigest(),"encoding":encoding,"rows":len(rows),"expected_rows":args.expected_rows,"row_count_matches":len(rows)==args.expected_rows,"fields":fields,"candidates":len(found),"priority_counts":dict(Counter(r["priority"] for r in found)),"year_hint_counts":dict(Counter(r["year_hint"] for r in found)),"distinct_nonempty_candidate_ids":len({r["관리번호"] for r in found if r.get("관리번호")}),"limitations":"Metadata only; names may be homonyms; unknown years retained; no OCR; human document review required."}
    (args.out/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=="__main__":
    main()
