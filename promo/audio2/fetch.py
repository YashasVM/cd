from concurrent.futures import ThreadPoolExecutor
import subprocess as s
def get(i):
 u=f'https://assets.mixkit.co/music/{i}/{i}.mp3' if i in ('1147','983','1077') else f'https://assets.mixkit.co/active_storage/sfx/{i}/{i}-preview.mp3'
 s.run(['curl','-fsSL',u,'-o',i+'.mp3'])
with ThreadPoolExecutor(8) as pool:list(pool.map(get,'1147 983 1077 1113 275 2533 2541 2542 2380 1530 1104 1489 1490 1492 2605 1133 2384 2604'.split()))
