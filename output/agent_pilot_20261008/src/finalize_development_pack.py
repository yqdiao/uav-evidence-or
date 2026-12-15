"""Extract observed article containers and audit local sources without API calls."""
import hashlib
import json
from pathlib import Path
from bs4 import BeautifulSoup

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / 'data'
manifest = json.loads((DATA / 'source_manifest.json').read_text())
events = {e['event_id']: e for e in json.loads((DATA / 'development_events.json').read_text())['events']}
corpus = []
for source in manifest:
    if source['archive_status'] != 'downloaded':
        continue
    raw = (BASE / source['raw_file']).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == source['html_sha256']
    soup = BeautifulSoup(raw, 'html.parser')
    selector = 'div.newscontent' if source['source_id'] == 'SAOLA_SPORTS' else 'section.news-details article'
    node = soup.select_one(selector)
    if node is None:
        raise ValueError('Missing observed article selector: ' + source['source_id'])
    text = '\n'.join(line.strip() for line in node.get_text('\n').splitlines() if line.strip())
    assert len(text) > 100
    path = DATA / 'text' / (source['source_id'] + '.article.txt')
    path.write_text(text + '\n')
    corpus.append({
        'source_id': source['source_id'], 'event_id': source['event_id'],
        'url': source['url'], 'title': source['title'], 'publisher': source['publisher'],
        'published_lower': source['published_lower'], 'published_upper': source['published_upper'],
        'body_update_time': source.get('body_update_time'),
        'T0_proposed': events[source['event_id']]['T0_proposed'],
        'retrieved_at_utc': source['retrieved_at_utc'],
        'raw_sha256': source['html_sha256'],
        'article_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
        'article_selector': selector, 'text': text,
        'historical_version_verified': False, 'human_reference_status': 'not_annotated',
        'split': 'development_only', 'status': 'draft_retrospective_corpus_pending_human_review',
        'reported_time_screen': source['reported_time_screen']
    })
(DATA / 'development_corpus.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in corpus))
checks = {'archived_source_count': len(corpus), 'raw_hashes_verified': True,
          'unique_source_ids': len({r['source_id'] for r in corpus}) == len(corpus),
          'reported_times_within_proposed_cutoffs': all(r['reported_time_screen'] == 'within_proposed_cutoff' for r in corpus),
          'human_gold_labels': 0, 'historical_as_issued_versions_verified': 0,
          'formal_experiment_ready': False,
          'outstanding': ['human annotation and adjudication', 'candidate site eligibility register', 'gazetteer matching', 'task conversion rules', 'chronological wind split and mission-window alignment']}
(BASE / 'results/development_pack_checks.json').write_text(json.dumps(checks, ensure_ascii=False, indent=2) + '\n')
print(json.dumps(checks, ensure_ascii=False, indent=2))
