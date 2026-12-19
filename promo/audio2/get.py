from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor
import subprocess as s,os
def page(cat):
 p=cat+'.html'
 if not os.path.exists(p):s.run(['curl','-Ls','https://mixkit.co/free-sound-effects/'+cat+'/','-o',p])
 soup=BeautifulSoup(open(p,encoding='utf8'),'html.parser')
 print(cat,[(el['data-audio-player-item-id-value'],el.find_next('h2').get_text(strip=True)) for el in soup.select('[data-audio-player-preview-url-value]')][:16])
with ThreadPoolExecutor(7) as pool:list(pool.map(page,'music keyboard mouse click woosh whoosh paper camera'.split()))
