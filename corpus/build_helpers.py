from bs4 import BeautifulSoup
def extract(f):
 s=BeautifulSoup(f.read_bytes().decode('utf-8'),'lxml')
 if f.name.startswith('gcs'):
  section=s.select_one('.langInfo')
  return (section.select_one('h1').get_text(strip=True),section.select_one('.bctDate').get_text(strip=True),section.select_one('.dateNSourceContainer .cell').get_text(strip=True),section.select_one('.baseContent.NEWS').get_text('\n',strip=True))
 section=s.select_one('section.news-details')
 return (section.h1.get_text(strip=True),section.select_one('time[datetime]')['datetime'],section.select_one('aside dd').get_text(strip=True),section.article.get_text('\n',strip=True).replace('\n查看圖庫','').strip())
