"""Offline, audit-gated report for paired functional QA. No product imports."""
import base64
import json
import math
import re
from collections import Counter
from html import escape
from pathlib import Path

from evaluation.verify_functional import verify

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'artifacts/functional'
CASES = WORK / 'holdout'
LABELS = {'form':'폼 입력', 'filter':'필터', 'data':'데이터 변경', 'async':'비동기 로딩'}
METHODS = {'previous':'기존', 'agent':'신규'}
RATES = [
    ('결함 탐지율', 'tp', 'positives'), ('오탐률', 'fp', 'negatives'),
    ('회귀 테스트 재현 성공률', 'verified', 'generated'),
    ('미판정률', 'unresolved', 'count'),
    ('자동 복구 성공률', 'recovery_successes', 'retry_count')
]
TIMES = [('화면당 평균', 'mean_ms'), ('전체 검사', 'total_ms'),
         ('테스트 생성·재실행 포함', 'end_to_end_ms')]
GAPS = ['검사 중단', '계획을 확정하지 못함', '조작 기록 없음', '기준과 다른 조작', '조작 후 판단 보류']
FILTERS = {'verified':'재현 성공', 'both':'전후 모두 정답', 'fp':'수정본 오탐', 'unknown':'미판정 포함', 'css':'CSS 필터 결함'}


def read(path):
    return json.loads(path.read_bytes())


def get_report(dev):
    audit = verify(dev=dev)
    report = read(ROOT/'.local/journeys'/audit['id']/'report.json')
    assert report['summary'] == audit['summary']
    return report


def link(key):
    assert re.fullmatch('[0-9]{8}-[0-9]{6}-[a-f0-9]{8}',key)
    return 'http://127.0.0.1:4699/journeys.html?run=' + key + '&amp;case='


def gap(row, method, refs):
    d = row[method]
    expected = refs[row['version']]['events' if method=='agent' else 'trace']
    if d.get('error'): return GAPS[0]
    if method=='agent' and not d.get('plan'): return GAPS[1]
    if not d['route']: return GAPS[2]
    if d['route'] != expected: return GAPS[3]
    return GAPS[4]


def metrics(pairs, method, refs):
    rows = [r for pair in pairs for r in pair]
    items = [r[method] for r in rows]
    test = 'previous_regression' if method=='previous' else 'regression'
    tests = [r[test] for r in rows if r.get(test)]
    retries = [r for r in rows if r[method].get('retries')]
    gaps = Counter(gap(r,method,refs) for r in rows if r[method]['defect'] is None)
    times = sorted(d['ms'] for d in items)
    return dict(
        count=len(rows), positives=len(pairs), negatives=len(pairs),
        tp=sum(a[method]['defect'] is True for a,b in pairs),
        fp=sum(b[method]['raw'] is True for a,b in pairs),
        tn=sum(b[method]['defect'] is False for a,b in pairs),
        off_route_fp=sum(b[method]['raw'] is True and not b[method]['reached'] for a,b in pairs),
        both=sum(a[method]['defect'] is True and b[method]['defect'] is False for a,b in pairs),
        double=sum(a[method]['defect'] is True and b[method]['defect'] is True for a,b in pairs),
        generated=len(tests), verified=sum(t['verified'] for t in tests),
        unresolved=sum(gaps.values()), gaps=dict(gaps), retry_count=len(retries),
        recovery_successes=sum(r[method]['reached'] and r[method]['defect'] is r['truth'] for r in retries),
        avg_excluding_load_ms=round(sum(times)/len(times),2),
        p95_excluding_load_ms=times[math.ceil(.95*len(times))-1])


def label(r, method):
    d = r[method]
    if d['defect'] is None:
        if d['raw']: return '미판정 · 경로 밖 경고' if r['truth'] else '오탐 · 미판정'
        return '미판정'
    if d['defect']: return '탐지' if r['truth'] else '오탐'
    return '놓침' if r['truth'] else '정상 판정'


def card_part(row, base):
    data = []
    for m,name in METHODS.items():
        d = row[m]
        meta = row.get('regression' if m=='agent' else 'previous_regression')
        detail = ''
        if meta:
            outcome = {'red':'실패','green':'통과','error':'실행 오류'}
            result = '재현 성공' if meta['verified'] else '재현 조건 미충족'
            detail = f'<small>{result} · 수정 전 {outcome[meta["before"]["status"]]} / 수정 후 {outcome[meta["after"]["status"]]}</small>'
        data.append(f'<p><b>{name} · {label(row,m)} · {d["ms"]/1000:.2f}초</b><br>{escape(d["reason"])}{detail}</p>')
    image = base64.b64encode((CASES/'shots'/(row['version']+'.jpg')).read_bytes()).decode()
    text = '수정 전' if row['truth'] else '수정 후'
    return f"""<section><h4>{text}</h4><a href="{base+row['id']}">검사 경로 보기 ↗</a>
<p class="evidence">{escape(row['evidence'])}</p><img loading="lazy" alt="{text} 독립 재현 화면" src="data:image/jpeg;base64,{image}">{''.join(data)}</section>"""


def cards(pairs, css, base):
    output, counts = [], Counter()
    for a,b in pairs:
        tags = []
        if a.get('regression',{}).get('verified'): tags.append('verified')
        if a['agent']['defect'] is True and b['agent']['defect'] is False: tags.append('both')
        if b['agent']['raw'] is True: tags.append('fp')
        if any(r['agent']['defect'] is None for r in (a,b)): tags.append('unknown')
        why = css.get(a['scenario'])
        if why: tags.append('css')
        counts.update(tags)
        note = '<p class="note">'+escape(why)+'</p>' if why else ''
        category = a['category']
        output.append(f"""<details data-c="{category}" data-type="{' '.join(tags)}"><summary>
<span><small>{escape(a['project'])}　/　{LABELS[category]}</small><strong>{escape(a['title'])}</strong></span>
<span>{label(a,'agent')} → {label(b,'agent')}</span></summary>
<div class="info"><p lang="en">{escape(a['goal'])}</p><a rel="noreferrer" href="{escape(a['source'])}">원본 수정 내역 ↗</a>{note}
<div class="pair">{card_part(a,base)}{card_part(b,base)}</div></div></details>""")
    options = ''.join(f'<option value="{k}">{v} {counts[k]}</option>' for k,v in FILTERS.items())
    return ''.join(output),options


def table(summary, stats):
    lines = []
    for title,x,y in RATES:
        cells = []
        for m in METHODS:
            n,d = stats[m][x],stats[m][y]
            rate = f'{n/d:.2%}' if d else '산출 불가'
            cells.append(f'<td><b>{rate}</b> <small>{n} / {d}</small></td>')
        lines.append('<tr><th>'+title+'</th>'+''.join(cells)+'</tr>')
    for title,key in TIMES:
        lines.append('<tr><th>'+title+'</th>'+''.join(f'<td><b>{summary[m][key]/1000:.2f}초</b></td>' for m in METHODS)+'</tr>')
    return ''.join(lines)


def domains(stats):
    rows = []
    for k,name in {**LABELS,'css':'CSS 필터 결함','other':'나머지 전체','common':'기존 조작 범위','extended':'추가 조작 필요'}.items():
        for m,label_ in METHODS.items():
            v = stats[k][m]
            title = f'<th rowspan="2">{name}<small>{v["positives"]}쌍</small></th>' if m=='previous' else ''
            values = ''.join(f'<td>{v[x]}/{v[y]}</td>' if v[y] else '<td>—</td>' for _,x,y in RATES)
            rows.append(f'<tr class="{m}">{title}<td>{label_}</td>{values}<td>{v["avg_excluding_load_ms"]/1000:.2f}초</td></tr>')
    return ''.join(rows)


def examples(report, base):
    # Post-run observations live in the report only. No feedback path into the runner.
    if report['id'] != '20261228-105702-65a66e07':
        return ''
    samples = [
        ('aw-pictogram','before','탐지', 'Kampanya를 검색하면 카드 한 개만 남아야 합니다. 실제로 보이는 카드는 수정 전 12개, 수정 후 1개였습니다.'),
        ('aw-insider','after','기대 결과를 반대로 해석', '거래가 0건이면 빈 결과 안내가 보여야 합니다. AI가 안내 문구도 없어야 한다고 계획해 두 버전 모두 반대로 판정했습니다.'),
        ('aw-hy','before','다른 버튼을 클릭', 'AI가 특정 분류 대신 전체 버튼을 골랐습니다. 4개라는 숫자는 일치했지만 기준 조작과 달라 미판정으로 남겼습니다.'),
        ('savory-options','after','버튼 문구를 놓친 오탐', 'English Breakfast는 입력형 버튼의 value에 표시됩니다. Playwright 검사 코드가 본문 텍스트에서만 이 문구를 찾아 수정본에도 경고했습니다.'),
        ('hot-menu','after','재현 12건과 전후 정답 11건이 다른 이유', '음료 메뉴의 결함 버전에서 만든 테스트는 수정본에서 통과했습니다. 수정본을 처음부터 새로 검사했을 때는 AI가 기대 조건을 정하지 못해 미판정으로 남았습니다.'),
        ('aw-gevix','before','판정은 맞았지만 집계가 틀린 경우', '필터 뒤 2개만 남아야 할 글이 기준 검사에서는 8개, 새 검사에서는 7개로 집계됐습니다. 결함은 탐지했지만 실제 글 수는 맞지 않았습니다.')
    ]
    out = ['<h2>실행 기록에서 확인한 사례</h2>']
    for sid,build,heading,detail in samples:
        row = next(r for r in report['cases'] if r['scenario']==sid and r['build']==build)
        out.append(f'<p><a href="{base+row["id"]}">{heading} ↗</a>　{detail}</p>')
    return ''.join(out)


def render(report, dev):
    provenance = read(WORK/'sources.json')
    css = {s['id']:s['reason'] for s in read(WORK/'css-families.json')}
    refs = {r['version']:r for r in read(CASES/'reference.json')}
    rows = report['cases']
    pairs = list(zip(rows[::2],rows[1::2],strict=True))
    assert [a['scenario'] for a,b in pairs] == [r['id'] for r in provenance['eligible']]
    assert all(a['truth'] and not b['truth'] and a['scenario']==b['scenario'] for a,b in pairs)
    assert len(dev['cases'])==72 and set(refs).isdisjoint(r['version'] for r in dev['cases'])
    groups = {c:[p for p in pairs if p[0]['category']==c] for c in LABELS}
    groups.update(all=pairs,css=[p for p in pairs if p[0]['scenario'] in css],
                  other=[p for p in pairs if p[0]['scenario'] not in css])
    def common(pair):
        return not any(s.startswith('["ref-') for row in pair for s in refs[row['version']]['trace'])
    groups['common'] = [p for p in pairs if common(p)]
    groups['extended'] = [p for p in pairs if not common(p)]
    assert len(groups['css'])==len(css)==7
    stats = {k:{m:metrics(s,m,refs) for m in METHODS} for k,s in groups.items()}
    full = stats['all']
    for m,d in full.items():
        ref = report['summary'][m]
        for k in d.keys() & ref.keys():
            assert d[k]==ref[k],(k,m,d[k],ref[k])
    probes = [row['agent'] for row in rows if row['agent'].get('retries')]
    retry = dict(
        count=len(probes),
        same_reason=sum(x['retries'][0]['reason']==x['review']['reason'] for x in probes),
        unresolved=sum(x['defect'] is None for x in probes),
        after_first_ms=round(sum(x['ms']-x['retries'][0]['initial_ms'] for x in probes),2),
        all_planning_ms=round(sum(row['agent'].get('planning_ms',0) for row in rows),2))
    stats['retry_diagnostics'] = retry
    base = link(report['id'])
    filters = ''.join(f'<button data-c="{c}" aria-pressed="{str(c=="all").lower()}">{title} {len(groups[c])}</button>'
                    for c,title in {'all':'전체',**LABELS}.items())
    body, options = cards(pairs,css,base)
    gaps = ''.join('<tr><th>'+name+'</th>'+''.join(f'<td>{d["gaps"].get(name,0)}건</td>' for d in full.values())+'</tr>' for name in GAPS)
    a,b = full['previous'],full['agent']
    d = dev['summary']['agent']
    fields = dict(EXAMPLES=examples(report,base), ROWS=table(report['summary'],full), DOMAINS=domains(stats), CARDS=body, OPTIONS=options,
        LINK=base+'001', DEVLINK=link(dev['id'])+'001', TRACK=escape(report['mlflow']), COUNT=len(pairs), BUILDS=len(rows),
        BEFORE=a['both'], BOTH=b['both'], CLEARS=b['tn'], TP=b['tp'], FP=b['fp'], VERIFIED=b['verified'],
        RETRY=retry['count'], SAME=retry['same_reason'], LEFT=retry['unresolved'],
        COMBINED=f"{retry['after_first_ms']/1000:.2f}", PLAN=f"{retry['all_planning_ms']/1000:.2f}",
        PREOFF=a['off_route_fp'], OFF=b['off_route_fp'], PREDOUBLE=a['double'], DOUBLE=b['double'],
        DEVTP=d['tp'], DEVFP=d['fp'], DEVUN=d['unresolved'], DEVGEN=d['generated'], DEVOK=d['verified'],
        COMMON=len(groups['common']), EXT=len(groups['extended']),
        PRECOMMON=stats['common']['previous']['tp'], NOWCOMMON=stats['common']['agent']['tp'],
        COMMONOK=stats['common']['agent']['verified'], EXTOK=stats['extended']['agent']['verified'],
        CSS=len(css), REST=len(groups['other']), PREOTHER=stats['other']['previous']['tp'],
        OTHER=stats['other']['agent']['tp'], PRIOR=provenance['prior_ids'], ID=report['id'],
        PIN=report['protocol']['runner_sha256'], GAPS=gaps, FILTERS=filters)
    template = (ROOT/'evaluation/functional_template.html').read_text()
    html = re.sub('@@([A-Z]+)@@', lambda x:str(fields[x[1]]),template)
    (WORK/'report.html').write_text(html)
    (WORK/'breakdown.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2,allow_nan=False))
    return full


if __name__=='__main__':
    print(json.dumps(render(get_report(False), get_report(True)),indent=2,ensure_ascii=False))
