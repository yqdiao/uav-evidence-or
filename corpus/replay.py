"""Re-extract and reconcile every new snapshot without network access."""
import sys
from pathlib import Path

from build_helpers import extract
import csv,hashlib
from opencc import OpenCC
import re
cc=OpenCC('t2s')
n=0
for row in csv.DictReader(open('corpus/v1/documents.csv',encoding='utf-8-sig')):
 if row['match']=='prior_catalog':continue
 title,pub,publisher,body=extract(Path(row['html']))
 title,body,publisher=[s.replace("\r\n","\n").replace("\r","\n") for s in (title,body,publisher)]
 expected=Path(row['text']).read_text().strip()
 if (body!=expected or row['title']!=title or row['publisher']!=publisher or
     pub[:16].replace(' ','T')!=row['published'][:16] or
     hashlib.sha256(re.sub(r'[\W_]+','',cc.convert(body).lower()).encode()).hexdigest()!=row['normalized_hash']):
  raise ValueError(row['doc_id'])
 n+=1
print('New HTML extractions verified:',n)
