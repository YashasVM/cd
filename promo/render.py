import cv2 as c, numpy as np, subprocess as sp, sys, os, math
from PIL import Image,ImageDraw,ImageFont
from functools import lru_cache
os.chdir(os.path.dirname(os.path.abspath(__file__)))
c.setNumThreads(2)
W,H=1920,1080
black=(19,18,16); white=(255,255,250); paper=(234,236,231); orange=(249,128,62)
def read(p):return c.imread(p)[:,:,::-1].copy()
def size(a,w,h):return c.resize(a,(max(1,round(w)),max(1,round(h))))
def bg(col=paper):return np.full((H,W,3),col,np.uint8)
def sat(x):return max(0,min(1,x))
def e(t,a,b):
 x=sat((t-a)/(b-a));return x*x*x*(10+x*(6*x-15))
def mix(a,b,x):return a+(b-a)*x
def fade(a,b,x):return c.addWeighted(a,1-x,b,x,0)
def zoom(a,z,x=960,y=540):
 return c.warpAffine(a,np.float32([[z,0,960-x*z],[0,z,540-y*z]]),(W,H),borderMode=c.BORDER_REPLICATE)
def paste(a,b,x=960,y=540,alpha=1):
 h,w=b.shape[:2];l=round(x-w/2);u=round(y-h/2)
 i,j=max(0,-l),max(0,-u);k,m=min(w,W-l),min(h,H-u)
 if k<=i or m<=j:return
 dst=a[u+j:u+m,l+i:l+k];src=b[j:m,i:k]
 if np.isscalar(alpha):
  if alpha==1:dst[:]=src
  else:c.addWeighted(dst,1-alpha,src,alpha,0,dst)
 else:
  f=alpha[j:m,i:k,None];dst[:]=dst+(src.astype('f')-dst)*f
@lru_cache(120)
def mask(s,n,font):
 f=ImageFont.truetype('C:/Windows/Fonts/'+font+'.ttf',n)
 x,y,w,h=f.getbbox(s);im=Image.new('L',(w-x+6,h-y+6));ImageDraw.Draw(im).text((3-x,3-y),s,font=f,fill=255)
 return np.asarray(im).astype('f')/255
def txt(a,s,n,x=960,y=540,col=black,op=1,font='arial',scale=1):
 if not s or op<=0:return
 m=mask(s,n,font)
 if scale!=1:m=size(m,m.shape[1]*scale,m.shape[0]*scale)
 paste(a,np.broadcast_to(np.uint8(col),(*m.shape,3)),x,y,m*op)
def corners(a,w,h,col=black,d=18):
 for k in [-1,1]:
  for j in [-1,1]:
   x,y=round(960+k*w),round(540+j*h);c.rectangle(a,(x-d//2,y-d//2),(x+d//2,y+d//2),col,-1)
def card(a,b,x,y,w,angle=0,rot=0):
 h=w*1.38;u=w*.5*math.cos(angle);v=h*.5;d=math.sin(angle)*.19
 p=np.float32([[-u,-v*(1-d)],[u,-v*(1+d)],[u,v*(1+d)],[-u,v*(1-d)]])
 p=p@np.float32([[math.cos(rot),math.sin(rot)],[-math.sin(rot),math.cos(rot)]])+[x,y]
 l,t=np.floor(p.min(0)).astype(int);r,q=np.ceil(p.max(0)).astype(int)
 if r<=l or q<=t:return
 mat=c.getPerspectiveTransform(np.float32([[0,0],[b.shape[1],0],[b.shape[1],b.shape[0]],[0,b.shape[0]]]),np.float32(p-[l,t]))
 im=c.warpPerspective(b,mat,(r-l,q-t),borderMode=c.BORDER_REPLICATE)
 m=c.fillConvexPoly(np.zeros(im.shape[:2],'uint8'),np.int32(p-[l,t]),255,c.LINE_AA)
 paste(a,im,(r+l)/2,(t+q)/2,m.astype('f')/255)
sky=size(read('sky.png'),W,H);room=size(read('room.png'),W,H)
sheet=read('photos.png');h,w=sheet.shape[:2]
pics=[sheet[round(i*h/2)+8:round((i+1)*h/2)-8,round(j*w/3)+8:round((j+1)*w/3)-8].copy() for i in range(2) for j in range(3)]
logo=read('../public/icon-512.png')[135:363,85:425]
Y,X=np.mgrid[0:135,0:240].astype('f');X=X/240;Y=Y/135
rng=np.random.default_rng(5);noise=rng.normal(0,3,(H,W)).astype('int16')
def wash(t):
 p=np.stack([np.sin(X*5+t*1.7+Y*2),np.cos(5*X-Y*4+t),np.sin(5*Y-t*2+X*3)],2)
 a=np.array([230,101,140])+p*[25,46,90]
 f=np.clip((Y-.16+.13*p[:,:,0])*1.6,0,1)[:,:,None]
 return size(np.uint8(np.clip(paper*(1-f)+a*f,0,255)),W,H)
def cursor(a,x,y):
 pts=np.int32([[0,0],[2,59],[17,45],[29,69],[40,63],[28,40],[50,38]])+[int(x),int(y)]
 pts=pts.astype('int32');c.polylines(a,[pts],True,white,7,c.LINE_AA);c.fillPoly(a,[pts],black,c.LINE_AA)
portrait=size(pics[0],108,164).astype('f')
sil=c.GaussianBlur(np.clip((portrait[:,:,0]-portrait[:,:,2]+45)/60,0,1),(0,0),3)
tiles=rng.random((45,80))*.135+np.linspace(0,.16,80)[None,:]+np.linspace(0,.42,45)[:,None]
palette=np.uint8([[147,133,247],[221,102,181],[254,149,111],[255,220,138],[166,134,247]])
def thermal(v):
 v=np.mod(v,4);i=v.astype('int32');f=(v-i)[...,None];return np.uint8(palette[i]*(1-f)+palette[i+1]*f)
def frame(t):
 if t<3.12:
  a=thermal(3.1-2.75*Y+.44*np.sin(t*2+X*3)+t*.74)
  q=int(63+t*4);m=sil[:135,:,None]*np.clip(np.arange(108)[None,:,None]/25,0,1)**1.5
  b=thermal(1.1+np.sin(X[:,:108]*9+t*3)+Y[:,:108]*2+portrait[:135,:,0]/215)
  a[:,q:q+108]=a[:,q:q+108]*(1-m)+b*m
  a=size(c.GaussianBlur(a,(0,0),2.1),W,H)
  a=fade(a,bg((92,25,117)),.21)
  txt(a,'Six photos. One trip.',82,960,540,white,e(t,.45,1.15),scale=1+.025*t)
  if t>2.22:
   wipe=c.resize(np.uint8(tiles<t-2.22),(W,H),interpolation=c.INTER_NEAREST)
   a[wipe>0]=paper
  return a
 if t<6.45:
  a=bg();v=e(t,3.1,3.62);k=e(t,4,4.46);j=e(t,5,5.38)
  corners(a,300+380*v-300*j,174+18*v)
  s='One code.' if t<4.1 else 'One code. All six.' if t<5.14 else 'Introducing'
  op=v*(1-e(t,3.96,4.1)) if t<4.1 else e(t,4.1,4.32)*(1-e(t,5,5.14)) if t<5.14 else e(t,5.14,5.45)*(1-e(t,5.83,6.15))
  txt(a,'{  '+s+'  }',77,960,540,black,op)
  if t>5.7:
   w=round(94*e(t,5.7,5.98)+1826*e(t,6,6.45)**3)
   if w>1:paste(a,size(room,w,w*9/16))
  return a
 if t<14.94:
  a=zoom(sky,1.09+.025*math.sin(t),960+46*math.sin(t),540)
  strength=.18*(1-e(t,11.25,11.58))
  paste(a,size(logo,1060,711),960,495,size((logo[:,:,0]>100).astype('f'),1060,711)*strength)
  panel=a[454:626,552:1368]
  panel[:]=fade(c.blur(panel,(65,65)),np.full_like(panel,(242,252,248)),.77)
  c.rectangle(a,(552,454),(1368,626),white,3)
  if t<11.35:
   txt(a,'Send files',60,840,540)
   c.circle(a,(1274,540),52,orange,-1,c.LINE_AA)
   c.arrowedLine(a,(1274,565),(1274,517),black,5,c.LINE_AA,tipLength=.45)
   if t>9.8:
    p=e(t,9.8,11.2);x=1500-500*p;y=999-452*p-125*math.sin(p*3.14)
    for i in range(3):
     card(a,pics[2-i],x+i*36,y+i*6,148*(1-.72*e(t,11.15,11.35)),0,(i-1)*.16)
    cursor(a,x+53,y+51)
  else:
   txt(a,'Receive',46,704,540)
   n=min(5,int(max(0,t-11.44)*5))
   for i,ch in enumerate('48216'):
    x=865+73*i
    if i<n:txt(a,ch,81,x,540)
    elif i==n:c.line(a,(x,501),(x,579),black,4)
    else:c.line(a,(x-17,576),(x+17,576),(141,163,170),3)
   c.circle(a,(1274,540),51-8*int(14.48<t<14.62),orange,-1,c.LINE_AA)
   c.arrowedLine(a,(1248,540),(1300,540),black,5,c.LINE_AA,tipLength=.45)
   if t>13.6:
    v=e(t,13.6,14.5);cursor(a,1550-276*v,826-286*v)
  if t<9.84:
   r=room.copy();r[273:613,639:1280]=size(a,641,340)
   p=e(t,8.77,9.84);z=1+.18*e(t,6.45,9)+1.99*p
   a=zoom(r,z,960,540-97*min(1,(z-1)*.9+p))
   if t<7.98:
    f=thermal(c.cvtColor(size(a,480,270),c.COLOR_RGB2GRAY).astype('f')/88+t*1.5)
    a=fade(a,size(f,W,H),e(t,7.98,6.6))
  else:
   p=e(t,11.2,11.79)*(1-e(t,12.82,13.68))
   a=zoom(a,1+3.12*p,960+p*(-30+97*e(t,11.5,12.55)),540)
   if t<10.18:a=zoom(a,1+.055*e(t,10.18,9.84))
   if t>14.55:a=fade(a,bg(),e(t,14.55,14.94))
  return a
 if t<18.85:
  a=bg();p=e(t,15.17,15.88);q=e(t,17.58,18.04)
  if q<1:
   txt(a,'Sending 6 photos',76,960,540-223*p,black,(1-q)*e(t,14.88,15.22))
   for i in range(6):
    f=e(t,15.24+i*.255,15.73+i*.255)
    if f>0:
     x=555+i*162;y=540+76*(1-f)
     card(a,pics[i],x,y,round(142*f*(1-q))+1,.92*(1-f))
   v=sat((t-15.36)/2.28)
   if p and q<.9:
    c.line(a,(483,734),(1437,734),(211,213,209),5)
    c.line(a,(483,734),(483+round(954*v),734),orange,6)
    txt(a,str(round(100*v))+'%',39,960,801,black,p*(1-q))
  if q:a=fade(a,bg(),q)
  if t>17.58:
   for i in range(6):
    for j in range(9):
     u=e(t,17.58+j*.024,18.46+j*.024)
     x=555+162*i+115*math.sin(j*3+i)*math.sin(u*math.pi)
     y=450+j*23+480*math.sin(u*math.pi)*math.cos(i*4+j)
     c.circle(a,(round(x),round(y)),round(18*math.sin(u*math.pi)),[orange,(180,128,217),(240,105,133)][j%3],-1,c.LINE_AA)
   txt(a,'Received',78,960,540,black,q*(1-e(t,18.47,18.83)))
  return a
 if t<24.95:
  a=bg();p=e(t,18.76,19.18);f=e(t,20.52,22.08);g=e(t,22.37,23.53)
  txt(a,'You send.',72,345,540,black,g)
  txt(a,'They get it.',72,1575,540,black,g)
  phase=6*e(t,19.19,22.9)+.15*math.sin(t*2)
  items=[]
  for i in range(6):
   u=(i-phase+3)%6-3
   ang=u*math.pi/3
   z=math.cos(ang)
   x=960+math.sin(ang)*mix(55,720,f)*(1-.76*g)
   y=540+math.sin(2*ang)*100*f*(1-g)
   w=(505-130*f+15*g)*(1+.29*z)*p
   items.append((z,i,x,y,w,ang))
  for z,i,x,y,w,ang in sorted(items):
   if w>2:card(a,pics[i],x,y,w,.85*math.sin(ang),.045*math.sin(ang+t))
  if t>24.1:
   v=e(t,24.1,24.95);a=fade(size(size(a,round(1920/(1+v*90)),round(1080/(1+v*90))),W,H),wash(t),v)
  return a
 a=wash(t);p=e(t,24.95,25.53);q=e(t,26.84,27.46)
 if t<27.46:
  corners(a,240+p*408,78,black,13)
  txt(a,'Share files with five digits.',77,960,540,black,p*(1-q))
 if q:
  a=fade(a,bg(tuple(map(int,logo[0,0]))),q)
  paste(a,size(logo,420*q,282*q),960,477,q)
  txt(a,'cd.yash0.in',65,960,710,(235,216,185),e(t,27.35,27.85))
 return a
if __name__=='__main__':
 if 'test' in sys.argv:
  times=[1.6,3.8,4.7,5.6,6.8,8.7,9.55,10.7,11.9,12.7,14.4,16.8,18.2,19.6,21.9,23.9,26,28]
  c.imwrite('check.jpg',np.vstack([np.hstack([size(frame(t),400,225) for t in times[i:i+3]]) for i in range(0,len(times),3)])[:,:,::-1])
 else:
  enc=sp.Popen(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1920x1080','-r','25','-i','-','-i','sound.wav','-c:v','libx264','-preset','veryfast','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart','-c:a','aac','-b:a','256k','CD.mp4'],stdin=sp.PIPE)
  for i in range(738):
   a=frame(i/25)
   if i<78 or 161<i<371 or 622<i<685:
    n=np.roll(noise,13*i,0)
    for j in range(3):a[:,:,j]=c.add(a[:,:,j],n,dtype=c.CV_8U)
   enc.stdin.write(a.tobytes())
  enc.stdin.close();sys.exit(enc.wait())

