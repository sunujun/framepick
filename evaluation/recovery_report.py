"""Read only completed, independently verified MLflow runs. Generate a local overview."""
from html import escape
from evaluation.verify_recovery import ROOT, WORK, read, verify


def metric(label, key, decimal="%", fraction=None):
    def cell(m):
        value=m[key]
        caption=f'{m[fraction[0]]} / {m[fraction[1]]}' if fraction else ''
        if value is None:
            return "산출 불가"
        number=value/1000 if decimal=='초' else value
        return f'<strong>{number:.2f}{decimal}</strong> <small>{caption}</small>'
    return label,cell


COLUMNS=[
    metric("결함 탐지율","recall",fraction=("tp","positives")),
    metric("오탐률","fpr",fraction=("fp","negatives")),
    metric("재현 성공률","reproduction_rate",fraction=("verified","generated")),
    metric("미판정률","unresolved_rate",fraction=("unresolved","count")),
    metric("검증 시간","total_ms","초"),
    metric("재실행 포함","end_to_end_ms","초")]


def block(index,source,label,note):
    key=(WORK/source).read_text().strip()
    audit=verify(key)
    report=read(ROOT/".local/journeys"/key/"report.json")
    rows=report["cases"]
    projects=list(dict.fromkeys(r["project"] for r in rows))
    metrics=audit["summary"]
    chosen=next((r for r in rows if (r.get("regression") or {}).get("verified")),
                next((r for r in rows if r.get("regression")),rows[0]))
    href='http://127.0.0.1:4699/journeys.html?run='+key+'&amp;case='
    recoveries=[r for r in rows if r["agent"].get("retries")]
    decided=[r for r in recoveries if r["agent"]["reached"] and r["agent"]["defect"] is not None]
    keyboard=[r for r in rows if r["agent"].get("keyboard") and r["agent"]["route"]
              and all(a.startswith("key:") for a in r["agent"]["route"])]
    judged=sum(r["agent"]["reached"] and r["agent"]["defect"] is not None for r in keyboard)
    extra=f'<a href="{href}{decided[0]["id"]}">재탐색 사례 ↗</a>' if decided else ''
    table='<tr><th>방식</th>'+''.join(f'<th>{title}</th>' for title,_ in COLUMNS)+'</tr>'
    for method,title in (("previous","기존"),("agent","개선")):
        table+='<tr><th>'+title+'</th>'+''.join(f'<td data-title="{name}">{fmt(metrics[method])}</td>'
                                               for name,fmt in COLUMNS)+'</tr>'
    return f'''<section><header><h2><em>0{index}</em>{label}</h2><b>{len(projects)}개 프로젝트 · {len(rows)}건</b></header>
    <p>{escape(" · ".join(projects))}</p><table>{table}</table>
    <p class="note">{note}</p><footer>재시도 {len(recoveries)}건 중 판정 {len(decided)}건　·　키보드 전용 {len(keyboard)}건 중 판정 {judged}건
    <nav>{extra}<a href="{href}{chosen['id']}">Framepick에서 보기 ↗</a><a href="{escape(report["mlflow"])}">MLflow ↗</a></nav></footer></section>'''


def main():
    items=[
        ("id","목적 불일치 재탐색과 화면 대조","메뉴가 화면에 남은 결함을 재현했다. 경로를 잘못 고른 경고도 생성한 테스트 수에 포함했다."),
        ("id-qrs","키보드 이동과 링크 선택 구분","목적지 링크를 선택해야 하는 검사에서 Escape로 끝낸 경로를 제외하고 다시 탐색했다. 키보드 전용 6건은 모두 보류됐다."),
        ("id-tu","키보드 이동 순서 검증","본문으로 연결되는 바로가기 링크가 있어도 목적지를 인식하지 못해 수정된 버전에서도 경고가 났다."),
        ("id-tu-repeat","같은 8건 재검사 · 개발용","키 입력 순서와 링크 목적지 확인 방식을 수정한 뒤 양쪽을 다시 실행했다. 이 결과는 처음 보는 프로젝트의 점수에 포함하지 않았다.")]
    sections=''.join(block(i,*item) for i,item in enumerate(items,1))
    markup='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta name="referrer" content="no-referrer"><title>Framepick · 탐색 검증 기록</title><style>
    body{margin:0;background:#f6f7fa;color:#202132;font:15px/1.6 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo",sans-serif;word-break:keep-all}
    main{max-width:1110px;margin:auto;padding:38px 5%}h1,h2,p{margin:0}h1{font-size:clamp(26px,4vw,36px);letter-spacing:-.04em}h2{font-size:20px}
    em,a,.brand{font-weight:650;color:#5442b7;font-style:normal;text-decoration:none}a:hover{text-decoration:underline}em{margin-right:12px}
    p,small,footer,b{color:#555968}small{display:block;font-size:12px}p{margin:5px 0 13px}section{margin:19px 0;background:white;border:1px solid #dfe0e9;border-radius:14px;padding:24px}
    table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}tr{border-top:1px solid #e8e8ef}th,td{padding:9px;text-align:right}th{font-size:13px;color:#535464}
    th:first-child{text-align:left}tr:last-child{background:#f3f2ff;color:#4a36b0}header,footer,nav{display:flex;align-items:center;justify-content:space-between;gap:8px 18px;flex-wrap:wrap}
    footer,b{font-size:13px}.note{margin-top:15px;color:#24243b}footer{border-top:1px solid #ecebf3;padding-top:12px}a:focus-visible{outline:2px solid #5442b7}
    @media(max-width:740px){main{padding:22px 4%}section{padding:16px}h2{font-size:17px}tr:first-child{display:none}tr{display:grid;grid-template-columns:repeat(2,1fr)}th{grid-column:1/-1}td,th{padding:6px;text-align:left}td:before{content:attr(data-title);display:block;font-size:12px;color:#595969}nav{gap:12px}small{display:inline}}
    </style><main><div class="brand">Framepick　 /　 로컬 실험</div><h1>AI가 찾은 경로로 결함을 재현할 수 있었을까?</h1>
    <p>처음 평가한 11개 프로젝트에서 44건을 검사했다. 각 단계의 개선 버전이 달라 점수를 합산하지 않았다. 마지막 표는 같은 프로젝트를 재검사한 결과다.</p>'''
    markup+=sections+'''<p>기존 방식은 매번 목적 검증까지만 수행했다. 결함 탐지율과 오탐률의 분모는 전체 결함과 전체 정상 사례다. 미판정은 정상에 포함하지 않는다. 재현 성공은 생성한 테스트 중 기준 경로를 따르고 수정 전 실패와 수정 후 통과가 모두 확인된 경우다. 시간은 각 방식 한 번의 누적 측정값이다.</p></main></html>'''
    (WORK/"report.html").write_text(markup,encoding='utf-8')


if __name__=="__main__":
    main()
