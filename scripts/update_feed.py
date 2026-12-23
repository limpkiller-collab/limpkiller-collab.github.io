# 대시보드 홈 공개 업데이트 피드(feed.json)를 생성한다.
# 로컬(02-projects) 또는 원격 HTTPS(--remote, GitHub Actions) 양쪽에서 동일하게 동작한다.
# 개인 금융·건강 수치는 절대 포함하지 않는다.
import argparse, datetime, hashlib, json, pathlib, re, subprocess, urllib.request

H = pathlib.Path(__file__).parent
MARKET_BASE = 'https://limpkiller-collab.github.io/earnings-briefing/'
ARCHIVE_BASE = 'https://limpkiller-collab.github.io/knowledge-archive/'
REALESTATE_URL = 'https://limpkiller-collab.github.io/realestate-web/'
RE_API = 'https://script.google.com/macros/s/AKfycbzIZg3r3531wxSjnIDr4WhQpyYyjP0KMV_09DonXWykKP92HEE4cFnss0fZniivEVp38g/exec?v=summary'


def local_projects_root():
    # .../02-projects/[2026-12]대시보드 홈/output/운영소스/home/update_feed.py
    if len(H.parents) >= 4 and H.parents[3].name == '02-projects':
        return H.parents[3]
    return None


def fetch_text(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(url, headers={'User-Agent': 'DashHomeFeed/1.0'})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode('utf-8')


def load_prev_items(out_path: pathlib.Path, cat: str):
    if not out_path.exists():
        return []
    try:
        old = json.loads(out_path.read_text(encoding='utf-8'))
        return [x for x in old.get('items', []) if x.get('cat') == cat]
    except Exception:
        return []


def extract_js_array(html_text: str, var_name: str):
    """HTML 안의 JS 배열 리터럴(const/let/var NAME = [...];)을 node로 JSON 변환한다."""
    m = re.search(rf'(?:const|let|var)\s+{re.escape(var_name)}\s*=\s*\[', html_text)
    if not m:
        return []
    i = m.end() - 1
    depth, in_str, esc = 0, None, False
    for j in range(i, len(html_text)):
        ch = html_text[j]
        if in_str:
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == in_str:
                in_str = None
        else:
            if ch in ('"', "'", '`'):
                in_str = ch
            elif ch == '[':
                depth += 1
            elif ch == ']':
                depth -= 1
                if depth == 0:
                    arr_src = html_text[i:j + 1]
                    proc = subprocess.run(
                        ['node', '-e', 'const fs=require("fs");const s=fs.readFileSync(0,"utf8");const v=Function("return ("+s+")")();process.stdout.write(JSON.stringify(v));'],
                        input=arr_src, text=True, capture_output=True, check=True
                    )
                    return json.loads(proc.stdout)
    return []


def norm_date(val: str) -> str:
    if not val:
        return ''
    s = str(val).strip().replace('.', '-').replace('/', '-')
    m = re.match(r'(\d{4})-(\d{1,2})-(\d{1,2})', s)
    if not m:
        return ''
    return f'{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}'


def load_market_html(remote: bool) -> str:
    root = local_projects_root()
    local_p = (root / '[2026-08]마켓브리핑' / 'output' / 'index.html') if root else None
    if not remote and local_p and local_p.exists():
        return local_p.read_text(encoding='utf-8')
    try:
        return fetch_text(MARKET_BASE + 'index.html')
    except Exception:
        return ''


def load_archive_html(remote: bool) -> str:
    root = local_projects_root()
    local_p = (root / '[2026-04]지식 Archive' / 'output' / '운영소스' / 'knowledge-archive' / 'index.html') if root else None
    if not remote and local_p and local_p.exists():
        return local_p.read_text(encoding='utf-8')
    try:
        return fetch_text(ARCHIVE_BASE + 'index.html')
    except Exception:
        return ''


def load_archive_scraps(remote: bool):
    root = local_projects_root()
    local_p = (root / '[2026-04]지식 Archive' / 'output' / '운영소스' / 'knowledge-archive' / 'scraps.json') if root else None
    raw = ''
    if not remote and local_p and local_p.exists():
        raw = local_p.read_text(encoding='utf-8')
    else:
        try:
            raw = fetch_text(ARCHIVE_BASE + 'scraps.json')
        except Exception:
            return []
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def load_market_items(remote: bool, out_path: pathlib.Path):
    txt = load_market_html(remote)
    if not txt:
        return load_prev_items(out_path, 'invest')[:12]
    items = []

    for r in extract_js_array(txt, 'MOVERS_DB')[:4]:
        d = norm_date(r.get('date') or r.get('created'))
        chg = r.get('chg')
        tone = 'up' if isinstance(chg, (int, float)) and chg > 0 else ('down' if isinstance(chg, (int, float)) and chg < 0 else 'info')
        asset = r.get('asset', '')
        chg_label = r.get('chg_label', '')
        price_label = r.get('price_label', '')
        cause = r.get('cause', '')
        title = f"{asset} {chg_label}" + (f" ({price_label})" if price_label else '') + (f" · {cause}" if cause else '')
        items.append({
            'id': f"mover:{asset}:{d}",
            'source': 'market',
            'tag': '급등락',
            'cat': 'invest',
            'date': d,
            'title': title.strip(),
            'summary': (r.get('oneliner') or '').strip(),
            'tone': tone,
            'url': MARKET_BASE + r['file'] if r.get('file') else MARKET_BASE,
        })

    for r in extract_js_array(txt, 'REPORTS_DB')[:3]:
        d = norm_date(r.get('report_date') or r.get('created'))
        v = str(r.get('verdict', '')).upper()
        tone = 'up' if v == 'BEAT' else ('down' if v == 'MISS' else 'info')
        verdict_ko = {'BEAT': '서프라이즈', 'MISS': '하회', 'MIXED': '혼조', 'PREVIEW': '프리뷰'}.get(v, v)
        title = f"{r.get('ticker', '')} {r.get('quarter', '')} 실적" + (f" · {verdict_ko}" if verdict_ko else '')
        items.append({
            'id': f"earn:{r.get('ticker','')}:{r.get('quarter','')}:{d}",
            'source': 'market',
            'tag': '실적',
            'cat': 'invest',
            'date': d,
            'title': ' '.join(title.split()),
            'summary': (r.get('oneliner') or '').strip(),
            'tone': tone,
            'url': MARKET_BASE + r['file'] if r.get('file') else MARKET_BASE,
        })

    for r in extract_js_array(txt, 'MACRO_REPORTS_DB')[:3]:
        d = norm_date(r.get('report_date') or r.get('created'))
        vlabel = r.get('vlabel') or ''
        title = f"{r.get('name', '')} {r.get('period', '')}" + (f" · {vlabel}" if vlabel else '')
        items.append({
            'id': f"macro:{r.get('id','')}:{d}",
            'source': 'market',
            'tag': '경제지표',
            'cat': 'invest',
            'date': d,
            'title': ' '.join(title.split()),
            'summary': (r.get('oneliner') or '').strip(),
            'tone': 'info',
            'url': MARKET_BASE + r['file'] if r.get('file') else MARKET_BASE,
        })

    for r in extract_js_array(txt, 'WEEKLY_REPORTS_DB')[:1]:
        d = norm_date(r.get('created'))
        v = str(r.get('verdict', '')).upper()
        tone = 'up' if v == 'UP' else ('down' if v == 'DOWN' else 'info')
        title = f"위클리 {r.get('week', '')} · {r.get('title', '')}".strip(' ·')
        items.append({
            'id': f"weekly:{r.get('week','')}:{d}",
            'source': 'market',
            'tag': '위클리',
            'cat': 'invest',
            'date': d,
            'title': title,
            'summary': (r.get('oneliner') or '').strip(),
            'tone': tone,
            'url': MARKET_BASE + r['file'] if r.get('file') else MARKET_BASE,
        })

    for r in extract_js_array(txt, 'GURU_DB')[:1]:
        d = norm_date(r.get('updated') or r.get('created') or r.get('date'))
        scls = str(r.get('scls', '')).upper()
        tone = 'up' if scls == 'UP' else ('down' if scls == 'DOWN' else 'info')
        title = f"{r.get('name', '')} · {r.get('topic', '')}".strip(' ·')
        items.append({
            'id': f"guru:{r.get('id','')}:{d}",
            'source': 'market',
            'tag': '구루',
            'cat': 'invest',
            'date': d,
            'title': title,
            'summary': (r.get('oneliner') or '').strip(),
            'tone': tone,
            'url': MARKET_BASE + r['file'] if r.get('file') else MARKET_BASE,
        })

    return [x for x in items if x['date'] and x['title']]


def load_realestate_items(re_json_path: str, out_path: pathlib.Path):
    data = None
    if re_json_path and pathlib.Path(re_json_path).exists():
        data = json.loads(pathlib.Path(re_json_path).read_text(encoding='utf-8'))
    else:
        try:
            data = json.loads(fetch_text(RE_API, timeout=20))
        except Exception:
            data = None
    if not data or not isinstance(data.get('changes'), list):
        return load_prev_items(out_path, 'realestate')[:5]

    gen = norm_date(data.get('generated'))
    base_m = str(data.get('baseMonth') or '')
    base_fmt = f"{base_m[:4]}.{base_m[4:]}" if len(base_m) == 6 else base_m
    latest_c = data.get('latestContract') or ''
    sub_meta = f"기준월 {base_fmt}" + (f" · 최근 실거래 {latest_c}" if latest_c else '')

    items = []
    for c in data['changes'][:5]:
        text = (c.get('text') or '').strip()
        if not text:
            continue
        tone = 'info'
        m_arrow = re.search(r'(\d+(?:\.\d+)?)%\s*→\s*(\d+(?:\.\d+)?)%', text)
        if m_arrow:
            tone = 'up' if float(m_arrow.group(2)) > float(m_arrow.group(1)) else 'down'
        elif '+' in text or '상승' in text:
            tone = 'up'
        elif '-' in text or '하락' in text:
            tone = 'down'
        key = c.get('id') or c.get('gu') or str(c.get('rank', ''))
        items.append({
            # 수치가 바뀌면 id가 바뀌어 다시 '안 읽음'이 된다
            'id': f"re:{c.get('type','')}:{key}:{base_m}:"
                  + hashlib.sha1(f"{text}|{c.get('from')}|{c.get('to')}".encode()).hexdigest()[:8],
            'source': 'realestate',
            'tag': '부동산',
            'cat': 'realestate',
            # 날짜는 계산일이 아니라 실거래일(신고가는 그 계약일, 나머지는 최근 계약일)
            'date': norm_date(c.get('date') or latest_c) or gen,
            'title': text,
            'summary': sub_meta,
            'tone': tone,
            'url': REALESTATE_URL,
        })
    return items


def load_archive_items(remote: bool, out_path: pathlib.Path):
    scraps = load_archive_scraps(remote)
    txt = load_archive_html(remote)
    legacy = extract_js_array(txt, 'KNOWLEDGE_DB') if txt else []
    if not scraps and not legacy:
        return load_prev_items(out_path, 'knowledge')[:3]

    by_id = {}
    for r in legacy:
        rid = str(r.get('id') or '').strip()
        if rid:
            by_id[rid] = r
    for r in scraps:
        rid = str(r.get('id') or '').strip()
        if rid:
            by_id[rid] = r

    rows = list(by_id.values())
    rows.sort(key=lambda r: (norm_date(r.get('date')), str(r.get('id') or '')), reverse=True)
    items = []
    for r in rows[:3]:
        d = norm_date(r.get('date'))
        title = (r.get('title') or '').strip()
        if not d or not title:
            continue
        tags = r.get('tags') or []
        summary = (r.get('summary') or r.get('source') or (' · '.join(tags[:3]) if tags else '')).strip()
        items.append({
            'id': f"arch:{r.get('id','')}:{d}",
            'source': 'archive',
            'tag': '아카이브',
            'cat': 'knowledge',
            'date': d,
            'title': title,
            'summary': summary,
            'tone': 'info',
            'url': ARCHIVE_BASE + r['file'] if r.get('file') else ARCHIVE_BASE,
        })
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--remote', action='store_true', help='로컬 파일 대신 공개 HTTPS 주소에서 수집')
    ap.add_argument('--out', default='', help='출력 feed.json 경로(기본: 스크립트와 같은 폴더)')
    ap.add_argument('--re-json', default='', help='미리 받아둔 부동산 summary JSON 경로(선택)')
    args = ap.parse_args()

    out_path = pathlib.Path(args.out) if args.out else (H / 'feed.json')
    market = load_market_items(args.remote, out_path)
    realestate = load_realestate_items(args.re_json, out_path)
    archive = load_archive_items(args.remote, out_path)

    seen, merged = set(), []
    for item in market[:12] + realestate[:5] + archive[:3]:
        if item['id'] in seen:
            continue
        seen.add(item['id'])
        merged.append(item)

    by_date = {}
    for item in merged:
        by_date.setdefault(item['date'], []).append(item)
    ordered = []
    for d in sorted(by_date.keys(), reverse=True):
        day_items = by_date[d]
        inv = [x for x in day_items if x['cat'] == 'invest']
        re_ = [x for x in day_items if x['cat'] == 'realestate']
        oth = [x for x in day_items if x['cat'] not in ('invest', 'realestate')]
        while inv or re_:
            ordered.extend(inv[:2]); inv = inv[2:]
            ordered.extend(re_[:2]); re_ = re_[2:]
        ordered.extend(oth)
    merged = ordered

    latest_by_app = {}
    for item in merged:
        src = item['source']
        if src not in latest_by_app:
            latest_by_app[src] = {'date': item['date'], 'tag': item['tag']}

    counts = {
        'invest': sum(1 for x in merged if x['cat'] == 'invest'),
        'realestate': sum(1 for x in merged if x['cat'] == 'realestate'),
        'knowledge': sum(1 for x in merged if x['cat'] == 'knowledge'),
    }

    # 항목 변화가 없으면 기존 updated 시각 유지(불필요한 빈 커밋 방지)
    prev_updated = None
    if out_path.exists():
        try:
            old = json.loads(out_path.read_text(encoding='utf-8'))
            if old.get('items') == merged and old.get('latestByApp') == latest_by_app:
                prev_updated = old.get('updated')
        except Exception:
            pass

    now_kst = prev_updated or datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec='seconds')
    payload = {
        'updated': now_kst,
        'counts': counts,
        'latestByApp': latest_by_app,
        'items': merged,
    }
    raw = json.dumps(payload, ensure_ascii=False, indent=1)
    assert '@' not in raw, 'unexpected email-like string in public feed.json'
    out_path.write_text(raw, encoding='utf-8')
    print(f"ok {out_path.name}: {len(merged)} items ({len(raw.encode('utf-8'))} bytes), counts={counts}, changed={prev_updated is None}")


if __name__ == '__main__':
    main()
