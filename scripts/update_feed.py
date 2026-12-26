# 대시보드 홈 공개 업데이트 피드(feed.json)를 생성한다.
# 로컬(02-projects) 또는 원격 HTTPS(--remote, GitHub Actions) 양쪽에서 동일하게 동작한다.
# 개인 금융·건강 수치는 절대 포함하지 않는다.
import argparse, datetime, hashlib, html, json, pathlib, re, subprocess, urllib.parse, urllib.request

H = pathlib.Path(__file__).parent
MARKET_BASE = 'https://limpkiller-collab.github.io/earnings-briefing/'
ARCHIVE_BASE = 'https://limpkiller-collab.github.io/knowledge-archive/'
REALESTATE_URL = 'https://limpkiller-collab.github.io/realestate-web/'
RE_API = 'https://script.google.com/macros/s/AKfycbzIZg3r3531wxSjnIDr4WhQpyYyjP0KMV_09DonXWykKP92HEE4cFnss0fZniivEVp38g/exec?v=summary'


def local_projects_root():
    # .../02-projects/<대시보드 홈 폴더>/output/운영소스/home/update_feed.py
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


# ---------------------------------------------------------------------------
# 새 홈(스레드형)용 posts · todos · sources. 위 items 는 이전 홈으로 되돌릴 때를 위해 그대로 둔다.
# 날짜는 모두 절대 날짜(KST)로 넣고 "오늘/어제/D-day" 계산은 화면이 한다.
# ---------------------------------------------------------------------------
KST = datetime.timezone(datetime.timedelta(hours=9))
SHELF_API = 'https://script.google.com/macros/s/AKfycbwFI9WzWEei_HaDzSQzoxD1Hh7QrBPyov8S3DH5NcwBBfTkoFfUMAvupGHh23rsAYpfAQ/exec'
PODCAST_BASE = 'https://limpkiller-collab.github.io/podcast-record/'
LIBRARY_URL = 'https://limpkiller-collab.github.io/library-theater/'
TRAVEL_BASE = 'https://limpkiller-collab.github.io/travel/'
KEEP_DAYS = 30
EMAIL_RE = re.compile(r'[\w.+-]+@[\w-]+\.[\w.]+')


def today_kst():
    return datetime.datetime.now(KST).date()


def days_from_today(d: str) -> int:
    return (datetime.date.fromisoformat(d) - today_kst()).days


def recent(d: str, days: int = KEEP_DAYS) -> bool:
    return bool(d) and -days <= days_from_today(d) <= 0


def clean(v) -> str:
    return EMAIL_RE.sub('', html.unescape(str(v or ''))).strip()


def abs_url(base: str, path) -> str:
    return base + urllib.parse.quote(str(path), safe='/?=&%') if path else base


def short_hash(v) -> str:
    return hashlib.sha1(json.dumps(v, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:8]


def market_posts(txt: str):
    out = []
    by_day = {}
    for r in extract_js_array(txt, 'MOVERS_DB'):
        d = norm_date(r.get('created') or r.get('date'))
        if recent(d):
            by_day.setdefault(d, []).append(r)
    for d, rows in by_day.items():
        lst = []
        for r in rows:
            name = r.get('asset') if r.get('kind') == 'stock' and not str(r.get('asset')).isdigit() else r.get('name')
            chg = clean(r.get('chg_label'))
            if '~' in chg:  # "3종목 -3.3 ~ -5.2%"는 카드에서 잘린다. 다른 묶음 항목처럼 가장 큰 값만 쓴다
                chg = f"{r.get('chg') or 0:+.2f}%"
            lst.append({'t': clean(name), 'n': clean(r.get('name')), 'c': r.get('chg') or 0, 'cl': chg,
                        'p': clean(r.get('price_label')), 'w': clean(re.sub(r'\s*\(📎[^)]*\)', '', r.get('cause') or '')),
                        's': r.get('spark') or [], 'o': clean(r.get('oneliner')), 'u': abs_url(MARKET_BASE, r.get('file'))})
        stocks = [r for r in rows if r.get('kind') == 'stock']
        big = any(abs(r.get('chg') or 0) >= 10 for r in rows if r.get('kind') in ('stock', 'market'))
        if len(rows) == 1:
            title = f"{lst[0]['n']} {lst[0]['cl']}"
        elif len(stocks) == len(rows):
            ups = sum(1 for r in stocks if (r.get('chg') or 0) > 0)
            verb = '크게 올랐어요' if ups == len(stocks) else '크게 내렸어요' if ups == 0 else '크게 움직였어요'
            title = f'보유 종목 {len(stocks)}개가 {verb}'
        else:
            title = '시장과 보유 종목이 크게 움직였어요'
        out.append({'id': f'mv:{d}', 'app': 'market', 'cat': 'invest', 'ev': 1 if not big else 0, 'date': d, 'when': '급등락',
                    'imp': 3 if big else 2, 't': title, 'u': MARKET_BASE + '#movers', 'go': '급등락 모두', 'kind': 'movers', 'list': lst,
                    **({'why': '보유 종목이 10% 넘게 움직였어요'} if big else {})})

    tags = {'BEAT': ('예상 상회', 'u'), 'MISS': ('예상 하회', 'd'), 'MIXED': ('혼조', ''), 'PREV': ('프리뷰', '')}
    for r in extract_js_array(txt, 'REPORTS_DB'):
        d = norm_date(r.get('created') or r.get('report_date'))
        if not recent(d):
            continue
        v = str(r.get('verdict') or '').upper()
        tag, tone = tags.get(v, (v, ''))
        prev = v == 'PREV'
        out.append({'id': f"earn:{r.get('ticker')}:{r.get('quarter')}:{v}", 'app': 'market', 'cat': 'invest', 'ev': 2, 'date': d,
                    'when': '실적 프리뷰' if prev else '실적', 'imp': 2 if prev else 3, 'tag': tag, 'tone': tone, 'tk': r.get('ticker'),
                    't': clean(f"{r.get('company')} {r.get('quarter')}"), 's': clean(r.get('oneliner')), 'u': abs_url(MARKET_BASE, r.get('file')),
                    'go': '실적 읽기', 'kind': 'earn', **({} if prev else {'why': '보유 종목 실적 발표'})})

    for r in extract_js_array(txt, 'MACRO_REPORTS_DB'):
        d = norm_date(r.get('created') or r.get('report_date'))
        if not recent(d):
            continue
        sp = r.get('surprise') or {}
        out.append({'id': f"macro:{r.get('id')}:{r.get('period')}", 'app': 'market', 'cat': 'invest', 'ev': 3, 'date': d, 'when': '경제지표',
                    'imp': 2 if (r.get('tier') or 1) >= 3 else 1, 't': clean(f"{r.get('name')} {r.get('period')}: {r.get('vlabel')}"),
                    's': clean(r.get('oneliner')), 'u': abs_url(MARKET_BASE, r.get('file')), 'kind': 'macro', 'vl': clean(r.get('vlabel')),
                    'sp': clean(sp.get('text')), 'tone': {'up': 'u', 'down': 'd'}.get(sp.get('cls'), '')})

    for r in extract_js_array(txt, 'WEEKLY_REPORTS_DB'):
        d = norm_date(r.get('created'))
        if not recent(d):
            continue
        wk = re.search(r'(\d+주차)', r.get('week') or '')
        one = clean(r.get('oneliner'))
        week_part = one[one.find('주간 성적'):] if '주간 성적' in one else one  # 긴 글은 하루 등락이 먼저 나온다
        idx = lambda n: (re.search(n + r'\S{0,2} ([+-][\d.]+%)', week_part) or [None, ''])[1]
        out.append({'id': f"wk:{r.get('week')}", 'app': 'market', 'cat': 'invest', 'ev': 4, 'date': d, 'when': f"{wk.group(1) if wk else ''} 위클리".strip(),
                    'imp': 2, 'tag': clean(r.get('vlabel')), 'tone': {'UP': 'u', 'DOWN': 'd'}.get(r.get('verdict'), ''), 't': clean(r.get('title')),
                    's': one if len(one) <= 220 else one[:200].rsplit('.', 1)[0] + '.', 'u': abs_url(MARKET_BASE, r.get('file')), 'go': '위클리 읽기', 'kind': 'weekly',
                    'sp': idx('S&P 500'), 'nd': idx('나스닥')})

    kinds = {'invest': '투자', 'asset': '가계·자산'}
    for r in extract_js_array(txt, 'MONTHLY_DB'):
        d = norm_date(r.get('created'))
        if recent(d):
            out.append({'id': f"mon:{r.get('id')}", 'app': 'market', 'cat': 'invest', 'ev': 4, 'date': d, 'when': '월간리뷰', 'imp': 2,
                        't': clean(f"{r.get('month')} {kinds.get(r.get('kind'), '')} 월간리뷰"), 's': '비밀번호로 잠긴 보고서예요.',
                        'u': abs_url(MARKET_BASE, r.get('file')), 'go': '월간리뷰 열기'})
    for r in extract_js_array(txt, 'GURU_DB'):
        d = norm_date(r.get('updated') or r.get('created'))
        if recent(d):
            out.append({'id': f"guru:{r.get('id')}:{d}", 'app': 'market', 'cat': 'invest', 'ev': 4, 'date': d, 'when': '구루 전망', 'imp': 2,
                        't': clean(f"{r.get('name')}: {r.get('topic')}"), 's': clean(r.get('oneliner')), 'u': abs_url(MARKET_BASE, r.get('file'))})
    return out


def market_todos(txt: str):
    out, groups = [], {}
    for r in extract_js_array(txt, 'MACRO_UPCOMING_DB'):
        d = norm_date(r.get('date'))
        n = days_from_today(d) if d else -1
        # 중요 지표(tier 3)는 30일, 그다음(tier 2)은 7일 안의 것만 올린다
        if 0 <= n <= (30 if r.get('tier') == 3 else 7 if r.get('tier') == 2 else -1):
            groups.setdefault((d, r.get('utc') or r.get('id')), []).append(r)
    for (d, _), rows in groups.items():
        utc = rows[0].get('utc')
        tm = ''
        if utc:
            k = datetime.datetime.strptime(utc, '%Y%m%dT%H%M%SZ').replace(tzinfo=datetime.timezone.utc).astimezone(KST)
            d, tm = k.date().isoformat(), k.strftime('%H:%M')
        names = '·'.join(clean(r.get('short') or r.get('name')) for r in rows)
        out.append({'id': f"macro:{'+'.join(r['id'] for r in rows)}:{d}", 'app': 'market', 'type': '경제지표 일정', 'date': d, 'time': tm,
                    't': f"미국 {names} 발표 확인" + ('(예상일)' if any(r.get('estimated') for r in rows) else ''), 'ref': f"macro:{rows[0]['id']}:"})
    for r in extract_js_array(txt, 'UPCOMING_DB'):
        d = norm_date(r.get('date'))
        if d and 0 <= days_from_today(d) <= 45:
            out.append({'id': f"earn:{r.get('ticker')}:{d}", 'app': 'market', 'type': '실적 일정', 'date': d, 'time': '',
                        't': f"{clean(r.get('name'))} 실적 발표 확인" + ('(예상일)' if r.get('estimated') else ''), 'ref': f"earn:{r.get('ticker')}:"})
    return out


def realestate_posts(data: dict, prev_posts):
    names, lst = {'volume': '거래량', 'upRatio': '상승 거래 비중'}, []
    eok = lambda v: f'{v / 10000:.2f}억'
    for c in data.get('changes', [])[:5]:
        text, a, b, ty = clean(c.get('text')), c.get('from'), c.get('to'), c.get('type')
        if not text or not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
            continue
        head = re.split(r' (?:거래량|상승 거래 비중|중위가|신고가)', text)[0]
        if ty == 'volume':
            row = {'t': f'{head} 거래량', 'd': f'{b - a:+,.0f}건', 'al': f'{a:,.0f}건', 'bl': f'{b:,.0f}건'}
        elif ty == 'upRatio':
            row = {'t': f'{head} 상승 거래 비중', 'd': f'{(b - a) * 100:+.2f}%p', 'al': f'{a * 100:.2f}%', 'bl': f'{b * 100:.2f}%'}
        elif ty in ('price', 'newHigh') and a:
            row = {'t': head, 'd': f"{'신고가' if ty == 'newHigh' else '중위가'} {(b / a - 1) * 100:+.2f}%", 'al': eok(a), 'bl': eok(b)}
        else:
            continue
        lst.append({**row, 'a': a, 'b': b})
    if not lst:
        return []
    m = str(data.get('baseMonth') or '')
    pid = f're:{m}:{short_hash(lst)}'
    # 내용이 그대로면 처음 올라온 날짜를 유지한다(매일 새 소식으로 보이지 않게)
    old = next((p for p in prev_posts if p.get('id') == pid), None)
    latest = norm_date(data.get('latestContract'))
    return [{'id': pid, 'app': 'realestate', 'cat': 'home', 'ev': 0, 'date': old['date'] if old else today_kst().isoformat(), 'when': '지표 계산',
             'imp': 3, 't': f'많이 바뀐 곳 {len(lst)}곳',
             's': f'{m[:4]}년 {int(m[4:])}월 신고분 기준이에요. 가격은 최근 3개월과 직전 3개월의 중위가를 비교했어요.' if len(m) == 6 else '',
             'why': f'최근 실거래 {int(latest[5:7])}.{latest[8:]}' if latest else '', 'u': REALESTATE_URL, 'kind': 'compare', 'list': lst}]


def deal_posts(data: dict):
    """그날 처음 확인한 실거래를 하루 한 글로 묶는다. 단지마다 카드 한 장."""
    eok = lambda v: f'{v / 10000:.2f}'.rstrip('0').rstrip('.') + '억'
    md = lambda d: f'{int(d[5:7])}.{int(d[8:10])}'

    def diff(v):
        a = abs(v)
        return '같은 값' if not v else ('+' if v > 0 else '△') + (eok(a) if a >= 10000 else f'{a:,.0f}만')

    out = []
    for day in (data.get('deals') or [])[:7]:
        lst = []
        for c in day['list'][:20]:
            rows = [{'m': f"{r['a']}㎡", 'f': f"{r['f']}층", 'p': eok(r['p']), 'd': md(r['d']), 'hi': 1 if r['hi'] else 0, 'dr': 1 if r['dr'] else 0,
                     'df': None if r['pv'] is None else r['p'] - r['pv'], 'dl': '' if r['pv'] is None else diff(r['p'] - r['pv']),
                     'pv': '' if r['pv'] is None else f"{md(r['pd'])} {eok(r['pv'])}"} for r in c['rows']]
            lst.append({'t': clean(c['name']), 'g': clean(c['group']), 'n': c['n'], 'r': rows, 's': c['pts']})
        if not lst:
            continue
        more, high = len(day['list']) - len(lst), sum(r['hi'] for c in lst for r in c['r'])
        note = ' · '.join(x for x in (f'신고가 {high}건' if high else '', f'많은 순으로 {len(lst)}개 단지만 담았어요' if more > 0 else '') if x)
        out.append({'id': f"rd:{day['date']}", 'app': 'realestate', 'cat': 'home', 'ev': 2, 'date': day['date'], 'when': '새 실거래', 'imp': 2,
                    't': f"{len(day['list'])}개 단지에서 새 실거래 {day['n']}건", 's': note, 'why': '', 'u': REALESTATE_URL, 'kind': 'deals', 'list': lst})
    return out


def ask_posts(data: dict, now=None):
    """토요일 호가 수집을 지난주와 비교한다. 다 모이기 전에는 그날 저녁(19:30)까지 기다렸다가 모인 만큼 올린다."""
    a, now = data.get('asks'), now or datetime.datetime.now(KST)
    if not a or not a['list'] or not a['prev'] or (now.date() - datetime.date.fromisoformat(a['date'])).days > 7:
        return []
    if a['done'] < a['total'] and now < datetime.datetime.fromisoformat(a['date'] + 'T19:30:00').replace(tzinfo=KST):
        return []
    eok = lambda v: f'{v / 10000:.2f}억'
    lst = [{'t': f"{clean(c['name'])} {clean(c['k'])}", 'd': f"최저 호가 {(c['b'] / c['a'] - 1) * 100:+.2f}%", 'al': eok(c['a']), 'bl': eok(c['b']), 'a': c['a'], 'b': c['b']} for c in a['list']]
    cover = f"{a['done']}곳" if a['done'] >= a['total'] else f"{a['total']}곳 중 {a['done']}곳"
    p = datetime.date.fromisoformat(a['prev'])
    return [{'id': f"ra:{a['date']}", 'app': 'realestate', 'cat': 'home', 'ev': 3, 'date': a['date'], 'when': '주간 호가', 'imp': 2,
             't': f"최저 호가가 내린 단지 {a['down']}곳, 오른 단지 {a['up']}곳",
             's': f"주요 단지 {cover}의 매매 호가를 {p.month}월 {p.day}일과 비교했어요. 단지마다 가장 크게 바뀐 평형 하나예요.",
             'why': '', 'u': REALESTATE_URL, 'kind': 'compare', 'list': lst}]


def archive_posts(scraps, prev_posts=()):
    """이미 올린 묶음은 id 를 지키고, 그 뒤에 온 카드만 새 글로 낸다. 읽은 카드가 다시 안 읽음이 되지 않게 하려는 것이다."""
    by_day, old = {}, {}
    for r in scraps:
        d = norm_date(r.get('date'))
        if recent(d) and clean(r.get('title')):
            by_day.setdefault(d, []).append(
                {'t': clean(r['title']), 's': clean(r.get('summary')), 'i': '/knowledge-archive/' + urllib.parse.quote(r['cover']) if r.get('cover') else '',
                 'u': abs_url(ARCHIVE_BASE, r.get('file'))})
    for p in prev_posts:
        if p.get('app') == 'archive':
            old.setdefault(p.get('date'), []).append((p['id'], {it.get('u') for it in p.get('list') or [p]}))
    out = []
    for d, rows in by_day.items():
        groups = []
        for pid, urls in old.get(d, []):
            groups.append((pid, [r for r in rows if r['u'] in urls]))
            rows = [r for r in rows if r['u'] not in urls]
        if rows:
            groups.insert(0, ('arc:' + rows[0]['u'].rsplit('/', 1)[-1].removesuffix('.html'), rows))
        for pid, lst in groups:
            if not lst:
                continue
            p = {'app': 'archive', 'cat': 'know', 'ev': 0, 'date': d, 'when': '새 카드', 'imp': 2, 'go': '아카이브', 'id': pid}
            if len(lst) == 1:
                p.update({'t': lst[0]['t'], 's': lst[0]['s'], 'u': lst[0]['u'], 'go': '카드 열기'})
                if lst[0]['i']:
                    p.update({'kind': 'photo', 'i': lst[0]['i']})
            else:
                p.update({'t': f'새로 담은 지식 카드 {len(lst)}장', 'u': ARCHIVE_BASE, 'kind': 'covers', 'list': lst})
            out.append(p)
    return out


def podcast_posts(eps):
    out = []
    for r in eps:
        d, link = norm_date(r.get('date')), str(r.get('link') or '')
        if not recent(d) or not link.startswith('https://'):
            continue
        full, show = clean(r.get('title')), clean(r.get('show')) or '팟캐스트'
        mins = re.search(r'(\d+)분', full)
        out.append({'id': 'pod:' + (link.rsplit('/', 1)[-1] if '/episode/' in link else short_hash([d, full])), 'app': 'podcast', 'cat': 'know', 'ev': 0,
                    'date': d, 'when': show, 'imp': 2, 't': full.split(': ', 1)[-1], 's': clean(r.get('summary')), 'u': link, 'go': 'Spotify에서 듣기',
                    'ep': {'s': show, 't': full, 'u': link, 'len': f'{mins.group(1)}분' if mins else ''}})
    return out


def recommend_posts(rows):
    by_day = {}
    for r in rows:
        d = norm_date(r.get('recommendedDate'))
        if recent(d):
            by_day.setdefault(d, []).append(r)
    out = []
    for d, rs in by_day.items():
        def pick(kind):
            res = []
            for r in rs:
                if r.get('type') != kind:
                    continue
                img = str(r.get('imageUrl') or '')
                res.append({'t': clean(r.get('title')), 'r': re.sub(r'\s*\([^)]*\)', '', clean(r.get('rating')).split(' · ')[0]),
                            'i': '/library-theater/' + urllib.parse.quote(img) if img.startswith('assets/') else '',
                            'u': r.get('sourceUrl') if str(r.get('sourceUrl') or '').startswith('http') else LIBRARY_URL})
            return res
        mo, bk = pick('movie'), pick('book')
        parts = ([f'볼거리 {len(mo)}편'] if mo else []) + ([f'읽을거리 {len(bk)}권'] if bk else [])
        if parts:
            sep = '과 ' if len(parts) == 2 else ''
            out.append({'id': f'rec:{d}:{len(mo)}:{len(bk)}', 'app': 'recommend', 'cat': 'know', 'ev': 0, 'date': d, 'when': '주말 추천', 'imp': 2,
                        't': f'이번 주말 {sep.join(parts)}', 'u': LIBRARY_URL, 'kind': 'shelf', 'go': '서재와 극장 열기', 'mo': mo, 'bk': bk})
    return out


def recommend_todos():
    """다음 추천 할 일. 뮤즈의 고정 일정(금 영화, 토 책)으로 계산한다."""
    out, now = [], today_kst()
    for wd, kind, tm, t in ((4, 'm', '08:00', '넷플릭스 영화 3편'), (5, 'b', '10:00', 'sam 무제한 책 3권')):
        d = now + datetime.timedelta(days=(wd - now.weekday()) % 7)
        out.append({'id': f'rec:{d}:{kind}', 'app': 'recommend', 'type': '추천 공개', 'date': d.isoformat(),
                    'time': tm, 't': f'{t} 추천 확인', 'ref': 'rec:'})
    return out


def travel_rows(page: str):
    page = re.sub(r'/\*.*?\*/', '', page, flags=re.S)  # 주석 속 작성 예시(가상 일정)를 실제 여행으로 읽지 않는다
    return [{'id': a, 't': b, 'start': c, 'end': d} for a, b, c, d in
            re.findall(r"\{id:'([^']+)',title:'([^']+)'.{0,200}?start:'(\d{4}-\d\d-\d\d)',end:'(\d{4}-\d\d-\d\d)'", page, re.S)]


def md_ko(d: str) -> str:
    return f'{int(d[5:7])}월 {int(d[8:])}일'


def travel_posts(rows):
    return [{'id': f"trip:{r['id']}", 'app': 'travel', 'cat': 'life', 'ev': 0, 'date': r['end'], 'when': '여행 기록', 'imp': 1,
             't': f"{clean(r['t'])} 여행 기록", 's': f"{md_ko(r['start'])}부터 {md_ko(r['end'])}까지 다녀온 여행이에요.", 'u': TRAVEL_BASE}
            for r in rows if recent(r['end'])]


def travel_todos(rows):
    return [{'id': f"trip:{r['id']}:{r['start']}", 'app': 'travel', 'type': '여행 출발', 'date': r['start'], 'time': '', 't': f"{clean(r['t'])} 여행 출발"}
            for r in rows if 0 <= days_from_today(r['start']) <= 60]


def need(v, what):
    if not v:
        raise ValueError(f'{what} 비어 있음')
    return v


def build_posts(prev: dict):
    """원본마다 따로 수집한다. 하나가 실패하면 그 원본만 이전 값을 유지하고 sources 에 실패로 남긴다."""
    prev_posts, prev_todos, prev_src = prev.get('posts') or [], prev.get('todos') or [], prev.get('sources') or {}
    now = datetime.datetime.now(KST).isoformat(timespec='seconds')

    def market():
        txt = fetch_text(MARKET_BASE + 'index.html')
        need(extract_js_array(txt, 'MOVERS_DB'), 'MOVERS_DB')
        return market_posts(txt), market_todos(txt)

    def realestate():
        d = json.loads(fetch_text(RE_API, 40))
        need(isinstance(d.get('changes'), list), 'changes')
        return realestate_posts(d, prev_posts) + deal_posts(d) + ask_posts(d), []

    def archive():
        return archive_posts(need(json.loads(fetch_text(ARCHIVE_BASE + 'scraps.json')), 'scraps'), prev_posts), []

    def podcast():
        return podcast_posts(need(json.loads(fetch_text(SHELF_API + '?sheet=episodes', 40)), 'episodes')), []

    def recommend():
        rows = need(json.loads(fetch_text(SHELF_API + '?sheet=recommendations', 40)), 'recommendations')
        return recommend_posts(rows), recommend_todos()

    def travel():
        rows = need(travel_rows(fetch_text(TRAVEL_BASE + 'index.html')), 'TRIPS')
        return travel_posts(rows), travel_todos(rows)

    posts, todos, sources = [], [], {}
    for app, fn in (('market', market), ('realestate', realestate), ('archive', archive), ('podcast', podcast), ('recommend', recommend), ('travel', travel)):
        try:
            ps, ts = fn()
            sources[app] = {'ok': True, 'at': now}
        except Exception as e:
            print(f'warn {app}: {type(e).__name__} {str(e)[:120]}')
            ps = [p for p in prev_posts if p.get('app') == app]
            ts = [t for t in prev_todos if t.get('app') == app]
            sources[app] = {'ok': False, 'at': (prev_src.get(app) or {}).get('at', '')}
        posts += ps
        todos += ts
        sources[app]['latest'] = max((p['date'] for p in ps), default='')
    posts.sort(key=lambda p: (p['date'], p['imp']), reverse=True)
    todos.sort(key=lambda t: (t['date'], t.get('time') or ''))
    return posts, todos, sources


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
    try:
        prev = json.loads(out_path.read_text(encoding='utf-8'))
    except Exception:
        prev = {}
    posts, todos, sources = build_posts(prev)
    payload = {
        'checked': datetime.datetime.now(KST).isoformat(timespec='seconds'),
        'sources': sources,
        'todos': todos,
        'posts': posts,
        'updated': now_kst,
        'counts': counts,
        'latestByApp': latest_by_app,
        'items': merged,
    }
    raw = json.dumps(payload, ensure_ascii=False, indent=1)
    raw = EMAIL_RE.sub('', raw)
    json.loads(raw)
    out_path.write_text(raw, encoding='utf-8')
    print(f"ok {out_path.name}: {len(merged)} items ({len(raw.encode('utf-8'))} bytes), counts={counts}, posts={len(posts)}, todos={len(todos)}, failed={[k for k, v in sources.items() if not v['ok']]}")


if __name__ == '__main__':
    main()
