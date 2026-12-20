#!/usr/bin/env python3
"""대시보드 홈 회귀 방지 가드(CI · 로컬 배포 공용).
v2 레이아웃·피드·아이콘·보안 제약을 검증하며, 하나라도 어긋나면 0이 아닌 코드로 종료해 배포를 차단한다.
"""
import json, pathlib, sys

ROOT = pathlib.Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent
if not (ROOT / 'index.html').exists() and (ROOT.parent / 'index.html').exists():
    ROOT = ROOT.parent

errors = []


def check(cond, msg):
    if not cond:
        errors.append(msg)


idx_path = ROOT / 'index.html'
check(idx_path.exists(), 'index.html 없음')
html = idx_path.read_text(encoding='utf-8') if idx_path.exists() else ''

# 1. 필수 v2 구조·피드·아이콘·CSP 마커
required_markers = [
    ('<!-- dashhome-v2', 'v2 버전 마커 누락(구버전 index.html 덮어쓰기 의심)'),
    ('id="pinned"', '상단 고정(#pinned) 영역 누락'),
    ('id="feed"', '2단계 업데이트 피드(#feed) 영역 누락'),
    ('id="groups"', '목적별 그룹(#groups) 영역 누락'),
    ('주식 포트폴리오', '카드명 "주식 포트폴리오" 누락'),
    ("feed.json", 'feed.json 로딩 코드 누락'),
    ("connect-src 'self'", "CSP connect-src 'self' 누락"),
    ('href="favicon-32.png"', 'favicon-32.png 링크 누락'),
    ('href="icon-180.png"', 'apple-touch-icon 링크 누락'),
    ('dashhome-auth.limpkiller.workers.dev/go/', 'auth-worker(/go/) 보안 SSO 진입 링크 누락'),
]
for marker, msg in required_markers:
    check(marker in html, msg)

# 2. 금지 회귀 마커 (구버전 v1·이모지·서버 호출)
forbidden_markers = [
    ('🏠', '삭제된 🏠 이모지가 index.html에 다시 포함됨'),
    ('핵심 고정', '제거된 "핵심 고정" 라벨이 index.html에 다시 포함됨'),
    ('ZONES={frequent:', '구버전 v1 빈도 기반(ZONES=frequent) 코드로 롤백됨'),
    ('google.script', '정적 홈에 google.script 서버 호출이 포함됨'),
    ('issueAll', '정적 홈에 issueAll 호출이 포함됨'),
]
for marker, msg in forbidden_markers:
    check(marker not in html, msg)

# 3. cards.json 정합성 검증
cards_path = ROOT / 'cards.json'
check(cards_path.exists(), 'cards.json 없음')
if cards_path.exists():
    cfg = json.loads(cards_path.read_text(encoding='utf-8'))
    cards = cfg.get('cards', [])
    groups = {g['id'] for g in cfg.get('groups', [])}
    check(len(cards) >= 15, f'카드 수가 15개 미만으로 줄어듦({len(cards)}개) — 누락 의심')
    ids = [c['id'] for c in cards]
    check(len(ids) == len(set(ids)), 'cards.json에 중복 카드 id 존재')
    by_id = {c['id']: c for c in cards}
    check(by_id.get('port', {}).get('name') == '주식 포트폴리오', 'port 카드 이름이 "주식 포트폴리오"가 아님')
    check(by_id.get('port', {}).get('group') == 'pinned' and by_id.get('asset', {}).get('group') == 'pinned',
          'port·asset이 pinned 그룹이 아님')
    for c in cards:
        check(c['group'] == 'pinned' or c['group'] in groups, f"알 수 없는 그룹: {c['id']} -> {c['group']}")
        check(f'"id": "{c["id"]}"' in html or f"'id': '{c['id']}'" in html or f'"id":"{c["id"]}"' in html,
              f"cards.json의 카드({c['id']})가 index.html에 반영되지 않음")

# 4. 필수 정적 파일·매니페스트·피드 검증
for fname, min_bytes in [
    ('manifest.webmanifest', 100),
    ('favicon-32.png', 500),
    ('icon-180.png', 5000),
    ('icon-192.png', 5000),
    ('icon-512.png', 10000),
    ('feed.json', 200),
]:
    p = ROOT / fname
    check(p.exists() and p.stat().st_size >= min_bytes, f'필수 파일 누락 또는 손상: {fname}')

mf_path = ROOT / 'manifest.webmanifest'
if mf_path.exists():
    mf = json.loads(mf_path.read_text(encoding='utf-8'))
    check(mf.get('theme_color') == '#0d1420', f"manifest theme_color 불일치: {mf.get('theme_color')}")

feed_path = ROOT / 'feed.json'
if feed_path.exists():
    raw_feed = feed_path.read_text(encoding='utf-8')
    check('@' not in raw_feed, 'feed.json에 이메일 유사 문자열(@) 포함됨')
    fd = json.loads(raw_feed)
    check(isinstance(fd.get('items'), list) and len(fd['items']) > 0, 'feed.json items가 비어 있음')

if errors:
    print('❌ DashHome 회귀 가드 실패:')
    for e in errors:
        print('  -', e)
    sys.exit(1)

print(f'✅ DashHome 회귀 가드 통과 ({ROOT.name}: cards={len(cards)}, feed={len(fd["items"])}건)')
