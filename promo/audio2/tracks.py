import os,subprocess as sp, numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly
from functools import lru_cache
os.chdir(os.path.dirname(os.path.abspath(__file__)))
R=48000
@lru_cache(None)
def read(i):
 a=np.frombuffer(sp.check_output(['ffmpeg','-loglevel','error','-i',str(i)+'.mp3','-ar',str(R),'-ac','2','-f','f32le','-']),'<f4').reshape(-1,2)
 return a/np.max(np.abs(a))
if __name__=='__main__':
 for i in [1113,275,2533,2541,2542,2380,1530,1104,1489,1490,1492,2605,1133,2384,2604]:
  a=read(i);print(i,round(len(a)/R,2),round(abs(a[:,0]).argmax()/R,3),''.join(' .-+#'[int(min(4,np.max(abs(j))*5))] for j in np.array_split(a,48)))
 a=read(1147)
 print('music',len(a)/R)
