"""Archive a small official development corpus; creates no human gold labels."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import csv
import hashlib
import json
from pathlib import Path
import ssl
import urllib.request
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
import certifi

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / 'data'
for folder in ('raw', 'text', 'annotations'):
    (DATA / folder).mkdir(parents=True, exist_ok=True)

EVENTS = [
    {'event_id': 'DEV_SAOLA_2023', 'storm_name': 'SAOLA', 'storm_id': '2023234N18128', 'catalog_event_id': '2023-03', 'T0_proposed': '2023-09-03T08:00:00+08:00', 'selection_reason': 'Official storm summary, forecast and named facility closure/reopening records; development selection before any R/S/M scoring.'},
    {'event_id': 'DEV_YAGI_2024', 'storm_name': 'YAGI', 'storm_id': '2024244N09137', 'catalog_event_id': '2024-03', 'T0_proposed': '2024-09-06T15:15:00+08:00', 'selection_reason': 'Official storm summary and forecast; useful for sparse incident reports, aggregate counts, forecast status and time-version checks.'}
]
SOURCES = [
    {'source_id': 'SAOLA_SUMMARY', 'event_id': 'DEV_SAOLA_2023', 'url': 'https://www.gov.mo/zh-hant/news/1008284/?noredirect=zh_hant', 'title': '熱帶氣旋“蘇拉”工作總結', 'publisher': '民防行動中心', 'published_lower': '2023-09-02T18:29:00+08:00', 'published_upper': '2023-09-02T18:29:59+08:00', 'precision': 'minute'},
    {'source_id': 'SAOLA_FORECAST', 'event_id': 'DEV_SAOLA_2023', 'url': 'https://www.gcs.gov.mo/news/detail/zh-hans/N23IB1O3F3', 'title': '受热带气旋「苏拉」影响可能发布之警告（更新时间：2023-09-02 11:00）', 'publisher': '地球物理气象局', 'published_lower': '2023-09-02T11:05:00+08:00', 'published_upper': '2023-09-02T11:05:59+08:00', 'precision': 'minute', 'body_update_time': '2023-09-02T11:00:00+08:00'},
    {'source_id': 'SAOLA_SPORTS', 'event_id': 'DEV_SAOLA_2023', 'url': 'https://www.sport.gov.mo/zh/news/id/4895', 'title': '颱風後體育局大部分體育設施已於今日（9月2日）開放 氹仔中央公園泳池及路環小型賽車場暫停對外開放', 'publisher': '體育局', 'published_lower': '2023-09-02T00:00:00+08:00', 'published_upper': '2023-09-02T23:59:59.999999+08:00', 'precision': 'date'},
    {'source_id': 'YAGI_SUMMARY', 'event_id': 'DEV_YAGI_2024', 'url': 'https://www.gov.mo/zh-hant/news/1089791/', 'title': '熱帶氣旋“摩羯”工作總結', 'publisher': '民防行動中心', 'published_lower': '2024-09-06T15:12:00+08:00', 'published_upper': '2024-09-06T15:12:59+08:00', 'precision': 'minute'},
    {'source_id': 'YAGI_FORECAST', 'event_id': 'DEV_YAGI_2024', 'url': 'https://www.gov.mo/zh-hant/news/1089676/', 'title': '受熱帶氣旋「摩羯」影響可能發佈之警告（更新時間：2024-09-06 00:10）', 'publisher': '地球物理氣象局', 'published_lower': '2024-09-05T23:58:00+08:00', 'published_upper': '2024-09-05T23:58:59+08:00', 'precision': 'minute', 'body_update_time': '2024-09-06T00:10:00+08:00', 'version_note': 'Body update time is later than displayed publication timestamp; use the later bound for the time screen. Historical version availability is still unverified.'}
]


def archive(source):
    out = dict(source)
    out.update({'timezone': 'Asia/Macau', 'historical_version_verified': False, 'human_review_status': 'pending', 'use': 'development_only_retrospective_reconstruction'})
    source_id = source['source_id']
    html_file = DATA / 'raw' / (source_id + '.html')
    meta_file = DATA / 'raw' / (source_id + '.metadata.json')
    if meta_file.exists():
        return json.loads(meta_file.read_text())
    try:
        req = urllib.request.Request(source['url'], headers={'User-Agent': 'MacauResearchPilot/0.1 (public academic document archival)'})
        with urllib.request.urlopen(req, context=ssl.create_default_context(cafile=certifi.where()), timeout=20) as response:
            final_url = response.geturl()
            host = urlsplit(final_url).hostname or ''
            if not (host == 'gov.mo' or host.endswith('.gov.mo')):
                raise ValueError('Unexpected non-government redirect.')
            raw = response.read(5_000_001)
            if len(raw) > 5_000_000:
                raise ValueError('Document exceeds archival size guard.')
            content_type = response.headers.get('Content-Type', '')
        retrieved = datetime.now(timezone.utc).isoformat()
        soup = BeautifulSoup(raw, 'html.parser')
        for tag in soup(['script', 'style', 'noscript']):
            tag.decompose()
        visible = '\n'.join(line.strip() for line in soup.get_text('\n').splitlines() if line.strip())
        required = '摩羯' if source_id.startswith('YAGI') else ('蘇拉', '苏拉')
        found = required in visible if isinstance(required, str) else any(s in visible for s in required)
        if not found or len(visible) < 150:
            raise ValueError('Downloaded page lacks expected event text; do not admit it as the article.')
        html_file.write_bytes(raw)
        text_file = DATA / 'text' / (source_id + '.txt')
        text_file.write_text(visible + '\n')
        out.update({'archive_status': 'downloaded', 'retrieved_at_utc': retrieved, 'final_url': final_url,
            'content_type': content_type, 'html_sha256': hashlib.sha256(raw).hexdigest(),
            'text_sha256': hashlib.sha256(text_file.read_bytes()).hexdigest(),
            'raw_file': str(html_file.relative_to(BASE)), 'text_file': str(text_file.relative_to(BASE)),
            'text_extraction': 'Whole-page visible text; navigation and related links retained. Article body boundary must be reviewed before model input.'})
        t0 = datetime.fromisoformat(next(e['T0_proposed'] for e in EVENTS if e['event_id'] == source['event_id']))
        latest = max(datetime.fromisoformat(source['published_upper']), datetime.fromisoformat(source.get('body_update_time', source['published_upper'])))
        out['reported_time_screen'] = 'within_proposed_cutoff' if latest <= t0 else 'after_proposed_cutoff'
        out['admission_status'] = 'pending_article_boundary_and_version_review'
    except Exception as exc:
        out.update({'archive_status': 'failed', 'error_type': type(exc).__name__, 'error': str(exc)[:300], 'admission_status': 'not_admitted'})
    meta_file.write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n')
    return out


def blank_template(filename, fields, rows=None):
    path = DATA / 'annotations' / filename
    if path.exists():
        return
    with path.open('w', newline='', encoding='utf-8-sig') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows or [])


def main():
    (DATA / 'development_events.json').write_text(json.dumps({'status': 'DRAFT_NOT_FROZEN', 'events': EVENTS, 'gold_reference_status': 'not_created', 'candidate_site_register_status': 'not_created', 'chronological_wind_split_status': 'pending', 'note': 'Existing closest-approach +6h to +30h wind windows must be realigned to each proposed decision and mission horizon before decision evaluation.'}, ensure_ascii=False, indent=2) + '\n')
    with ThreadPoolExecutor(max_workers=3) as pool:
        archived = list(pool.map(archive, SOURCES))
    (DATA / 'source_manifest.json').write_text(json.dumps(archived, ensure_ascii=False, indent=2) + '\n')
    fields = ['event_id','source_id','record_id','annotator_id','evidence_start','evidence_end','evidence_quote','place_mention','event_status','event_time','feature_id','geometry_type','latitude','longitude','coordinate_source','task_eligibility','mandatory','unresolved_reason','review_notes']
    blank_template('annotator_A.csv', fields)
    blank_template('annotator_B.csv', fields)
    blank_template('adjudication.csv', ['record_id','annotator_A_record','annotator_B_record','disagreement','adjudicator_id','final_decision','supporting_evidence','unresolved_reason'])
    blank_template('candidate_sites.csv', ['event_id','site_id','site_name','latitude','longitude','geometry_source','eligibility_yes_no_unknown','eligibility_rule','eligibility_evidence_url','evidence_quote','valid_at_T0','reviewer_id','notes'])
    blank_template('source_review.csv', ['event_id','source_id','reviewer_id','article_start','article_end','published_time_verified','body_update_time_verified','historical_version_evidence','admission_decision','notes'], [{'event_id': s['event_id'],'source_id': s['source_id']} for s in SOURCES])
    print(json.dumps({'sources':len(archived),'downloaded':sum(s['archive_status']=='downloaded' for s in archived),'failed':[{'id':s['source_id'],'error':s.get('error')} for s in archived if s['archive_status']!='downloaded'],'human_gold_labels_created':0,'paid_api_calls':0},ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
