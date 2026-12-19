from tracks import *
from math import cos,pi
from scipy.signal import butter,sosfilt
def ramp(a,b):
 v=np.clip((np.arange(R*40)/R-a)/(b-a),0,1)
 return (v*v*(3-2*v))[:,None]
def db(n):return 10**(n/20)
song=resample_poly(read(1147)[:R*50],59,60,axis=0)
music=song[:40*R]*(1-ramp(7.88,8.02))+song[8*R:48*R]*ramp(7.88,8.02)
muted=sosfilt(butter(2,1450,fs=R,output='sos'),music,axis=0)
m=ramp(0,2.4)*ramp(25.99,25.1)+ramp(27.71,28.12)
music=(music*m+muted*(1-m))*db(-4.5)*(.7+.3*m)
music*=1-.29*ramp(7.46,7.94)*ramp(8.4,8.02)
music*=ramp(0,.06)*ramp(40,38.51)
foley=np.zeros_like(music)
def fx(i,t,level=-14,speed=1,pan=0,peak=None):
 a=read(i)
 if peak is None:peak=np.argmax(np.abs(a[:,0]))/R
 a=resample_poly(a,100,round(speed*100),axis=0)
 p=round((t-peak/speed)*R)
 if p<0:a=a[-p:];p=0
 a=a[:len(foley)-p]
 foley[p:p+len(a)]+=a*db(level)*np.sqrt([1-pan,1+pan])
fx(1133,.34,-14)
fx(2384,1.04,-22,1.17,.24)
fx(1489,2.63,-14,1.25)
for i,t in enumerate([3.17,4.16,5.32,6.33]):fx([1104,1530,1104,2380][i],t,-17,1.19-i*.09)
fx(2604,6.36,-18,1.36)
fx(1492,8.79,-10,.96)
fx(1489,10.84,-15,1.21)
fx(1113,12.04,-9)
fx(2380,12.56,-17,1.16,-.26)
fx(2605,13.28,-18,1.06,.26)
fx(275,13.76,-10,1.05,.22)
for i in range(5):fx(2541,14.36+.176*i,-17,.97+.046*i,(i-2)*.21)
fx(1490,16.16,-16,1.21,-.29)
fx(1489,18.62,-12,.92,.4)
fx(2380,19.85,-17,.91,-.28)
for i,t in enumerate([20.53,21.22,22.4,23.65]):fx([1104,2384,1530,1104][i],t,-19,.93+i*.08,-.4+i*.28)
fx(2604,23.1,-19,1.09,.23)
fx(1490,25.23,-13,1.4)
for i in range(5):fx([2541,2533,2541,2541,2533][i],26.04+i*.25,-9,[1.08,1,.94,1.04,1.09][i],(i-2)*.06)
fx(1113,27.75,-11);fx(2542,27.86,-8,.94)
fx(1492,28.41,-12,1.2)
fx(2604,29.14,-17,1.01)
for i in range(6):fx([2384,1104,1530][i%3],30.19+i*.21,-18,1+i*.06,.42*cos(i*pi/3))
fx(1489,31.95,-13,1.22)
fx(1133,32.55,-12,.96)
fx(2380,33.63,-16,.87)
fx(2605,34.45,-19,.85)
fx(1490,36.98,-14,.94)
fx(1530,37.53,-19,1.07)
mix=music+foley
mix=np.tanh(mix*1.4);mix*=.88/np.max(np.abs(mix))
wavfile.write('mix.wav',R,np.int16(mix*32767))

