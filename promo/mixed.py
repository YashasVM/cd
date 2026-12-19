from render import *
import moderngl as gl
from math import sin,cos,pi,exp
ctx=gl.create_standalone_context()
@lru_cache(120)
def mask(s,n,font):
 f=ImageFont.truetype('SpaceGrotesk.ttf',n)
 f.set_variation_by_axes([430 if s=='CD' else 580 if font=='arialbd' else 470])
 gap=-n*(.063 if s=='CD' else .034)
 widths=[f.getlength(ch)+gap for ch in s]
 im=Image.new('L',(round(sum(widths)+n),n*2))
 d=ImageDraw.Draw(im);x=n*.2
 for ch,w in zip(s,widths):
  d.text((x,n*.05),ch,font=f,fill=255);x+=w
 x,y,b,r=im.getbbox()
 return np.asarray(im.crop((x-3,y-3,b+3,r+3))).astype('f')/255
V="""#version 330
in vec2 xy;out vec2 uv;
uniform vec3 center,angles;uniform vec2 dims;
void main(){
uv=xy+.5;vec2 u=xy*dims;
vec3 s=sin(angles),c=cos(angles);
vec3 p=vec3(u.x*c.y,u.y,u.x*s.y);
p.yz=mat2(c.x,s.x,-s.x,c.x)*p.yz;
p.xy=mat2(c.z,s.z,-s.z,c.z)*p.xy;
p+=center;float d=1.-p.z/1650.;
gl_Position=vec4(p.x/960.,p.y/540.,0,d);
}"""
F="""#version 330
in vec2 uv;out vec4 color;uniform sampler2D tex;
uniform float now,blendSky;uniform vec4 tint;uniform vec2 dims;uniform vec3 opts;
float hash(vec2 p){return fract(52.982*fract(dot(p,vec2(.06711056,.00583715))));}
void main(){
vec4 v=texture(tex,uv);
if(opts.z< -1.){
 float t=now;vec2 p=uv;
 if(opts.z< -3.5){
  // A moving wash of window light across the desk, with highlights on the glass.
  float night=step(4.5,-opts.z);
  float beam=p.x+p.y*.41-.78-.51*sin(t*1.23);
  float light=exp(-beam*beam*19.)+.6*exp(-pow(abs(beam-.25)*15.,2.));
  float water=sin(165.*p.y+5.*t+7.*sin(20.*p.x+t))*sin(71.*p.x-3.*t);
  v.rgb*=.91+.13*light;
  v.rgb+=vec3(.108,.067,.036)*light;
  v.rgb+=vec3(.04,.064,.072)*water*(1.-night)*smoothstep(.38,.44,p.y)*(1.-smoothstep(.5,.53,p.y));
  float lamp=length((p-vec2(.839,.432))*vec2(1.6,1.));
  v.rgb+=night*vec3(.25,.11,.015)*exp(-lamp*6.)*(.54+.46*sin(t*3.));
  vec2 cell=floor(p*vec2(100.,66.));
  float lit=step(.82,hash(cell))*smoothstep(.45,1.,sin(2.5*t+hash(cell)*71.));
  v.rgb+=night*vec3(.4,.23,.09)*lit*(1.-smoothstep(.22,.36,p.y))*smoothstep(.14,.2,p.y);
 }else{
  // Silk bands on the two desktops, flowing continuously between them.
  float night=blendSky;
  vec2 q=p*vec2(1.55,1.);
  q.x+=.18*t;
  float a=.48+.25*sin(q.x*3.1-t*1.34)+.115*sin(5.*q.x+t*.63);
  float b=.64+.22*sin(q.x*3.7+t*.5)+.15*cos(q.x*2.1-t);
  vec3 top=mix(vec3(.14,.57,1.),vec3(.27,.13,.61),night);
  vec3 mid=mix(vec3(.41,.92,.96),vec3(1.,.43,.56),night);
  vec3 low=mix(vec3(.23,.32,.95),vec3(.97,.28,.14),night);
  vec3 col=mix(top,mid,smoothstep(-.56,.14,p.y-a));
  float y=p.y-a;
  col=mix(col,low,.74*smoothstep(-.005,.006,y)*exp(-4.*abs(y)));
  col+=.21*exp(-13.*abs(y+.09));
  float f=p.y-b;
  col=mix(col,mix(low,mid,.75),smoothstep(-.02,.015,f));
  col=mix(col,top,.84*smoothstep(.0,.46,f));
  col+=vec3(.32,.24,.18)*exp(-24.*abs(f-.01));
  float band=p.y-.87-.22*sin(q.x*3.5-t*1.44);
  col=mix(col,mix(vec3(.84,.98,1.),vec3(1.,.73,.35),night),.85*smoothstep(-.015,.1,band));
  col+=.033*(hash(gl_FragCoord.xy)-.5);
  v.rgb=col;
 }
}else if(opts.z>1.5){
float t=opts.z-10.;vec2 p=uv;
float k=.46+.34*sin(p.x*4.+t*.68+p.y*2.)+.18*cos(p.y*5.-t+.4*p.x);
vec3 h=mix(vec3(.99,.44,.18),vec3(.72,.41,.98),smoothstep(.12,.84,k));
h=mix(h,vec3(1.,.21,.37),smoothstep(.55,1.1,p.x+.19*sin(t+p.y*5.)));
v.rgb=mix(vec3(.97,.94,.88),h,smoothstep(.09,.96,p.y+.17*sin(p.x*6.+t)))+.027*(hash(gl_FragCoord.xy)-.5);
}else if(opts.z>0.)v.rgb+=opts.z*pow(max(0.,1.-abs(uv.x-.35+uv.y*.25)),4.);
if(opts.x>0.){
vec2 q=abs((uv-.5)*dims)-.5*dims+opts.x+opts.y;
float dist=length(max(q,0.))+min(max(q.x,q.y),0.)-opts.x;
float aa=max(fwidth(dist)*.65,opts.y*1.5);
v.a*=1.-smoothstep(-aa,aa,dist);
}
color=v*tint;
}"""
prog=ctx.program(vertex_shader=V,fragment_shader=F)
vao=ctx.simple_vertex_array(prog,ctx.buffer(np.float32([-.5,-.5,.5,-.5,-.5,.5,.5,.5]).tobytes()),'xy')
ctx.enable(gl.BLEND);ctx.blend_func=gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA
def texture(a):
 a=np.ascontiguousarray(a);tx=ctx.texture((a.shape[1],a.shape[0]),a.shape[2],a.tobytes(),alignment=1)
 tx.repeat_x=tx.repeat_y=False;tx.build_mipmaps();tx.filter=(gl.LINEAR_MIPMAP_LINEAR,gl.LINEAR);return tx
flat=texture(np.full((1,1,3),255,'uint8'))
def quad(tx,x=960,y=540,w=1920,h=1080,z=0,rx=0,ry=0,r=0,col=white,op=1,rad=0,blur=0,shine=0):
 if op<=0 or w<.05 or h<.05:return
 if tx is studio:shine=-4
 if tx is mac:shine=-5
 if tx is sea or tx is sunset:shine=-2
 tx.use();prog['center'].value=x-960,y-540,z;prog['angles'].value=rx,ry,r
 prog['dims'].value=w,h;prog['opts'].value=rad,blur,shine
 prog['tint'].value=col[0]/255,col[1]/255,col[2]/255,min(1,op)
 vao.render(gl.TRIANGLE_STRIP)
def box(x,y,w,h,col,rad=0,op=1,blur=0,**kw):quad(flat,x,y,w,h,col=col,rad=rad,op=op,blur=blur,**kw)
def grad(t,op=1):quad(flat,shine=10+t,op=op)
@lru_cache(None)
def glyph(s,font,n):
 m=mask(s,n,font);return texture(np.dstack((np.full((*m.shape,3),255,'uint8'),np.uint8(m*255))))
def typeat(s,x,y,sz,col=black,op=1,font='arial',**kw):
 tx=glyph(s,font,360 if s=='CD' else 156)
 f=sz/(360 if s=='CD' else 156)
 quad(tx,x,y,tx.width*f,tx.height*f,col=col,op=op,**kw)
def pop(t,a,d=.55):
 u=max(0,(t-a)/d);return 1-exp(-6*u)*(cos(8*u)+.65*sin(8*u))
def curve(t,a,b):return .5-.5*cos(pi*sat((t-a)/(b-a)))
def point(x,y,s=1,r=0):
 quad(ptr,x+23*s,y+33*s,77*s,96*s,r=r)
def printpic(i,x,y,w,rx=0,ry=0,r=0,z=0,op=1,shadow=.23):
 if w<1:return
 k=dict(rx=rx,ry=ry,r=r,z=z)
 if shadow:box(x+.015*w,y+.065*w,w*1.18,w*1.54,(31,17,25),.065*w,shadow*op,.08*w,**k)
 b=.89+.11*cos(ry)
 quad(prints[i],x,y,w,w*1.37,rad=w*.036,op=op,col=(255*b,255*b,255*b),shine=.13*abs(sin(ry)),**k)
ptrimg=Image.new('RGBA',(308,384));dr=ImageDraw.Draw(ptrimg)
p=[(12,12),(16,73),(31,58),(45,85),(57,79),(43,53),(65,52),(12,12)]
p=[(i*4,j*4) for i,j in p];dr.polygon(p,(20,18,18,255));dr.line(p,fill='white',width=15,joint='curve')
ptr=texture(np.array(ptrimg))
formats=['JPG','MP4','WAV','PDF','ZIP','XLSX','PY','SVG']
def artwork(i):
 im=Image.new('RGB',(500,685),['#fff6ec','#252129','#c1acf9','#ff633b','#ffd36a','#b1edbd','#202435','#85daff'][i])
 d=ImageDraw.Draw(im)
 ink='#191921' if i not in [1,6] else '#fffffa'
 def text(s,x,y,n,color=ink):
  ft=ImageFont.truetype('SpaceGrotesk.ttf',n);ft.set_variation_by_axes([650])
  d.text((x,y),s,font=ft,fill=color,anchor='mm')
 if i<2:
  im.paste(Image.fromarray(size(pics[[0,3][i]],464,510)),(18,18))
  if i:
   d.ellipse((173,196,327,350),fill='white');d.polygon([(232,232),(232,314),(294,273)],fill='#171729')
 elif i==2:
  for j in range(35):
   h=15+abs(sin(.21*j)*cos(.4*j))*148+30*sin(j*12)**2
   d.rounded_rectangle((42+j*12,266-h,49+j*12,266+h),4,fill=ink)
 elif i==3:
  d.polygon([(106,68),(320,68),(394,143),(394,459),(106,459)],fill='#fffaf0')
  d.polygon([(320,68),(320,143),(394,143)],fill='#ffc2af')
  for j in range(5):d.rectangle((148,209+j*39,345-84*(j==4),222+j*39),fill=ink)
 elif i==4:
  for j in range(9):
   x=200+47*(j%2);d.rectangle((x,25+j*28,x+50,48+j*28),fill=ink)
  d.rounded_rectangle((180,283,320,464),38,fill=ink)
  d.rounded_rectangle((213,376,287,433),16,fill='#ffd36a')
 elif i==5:
  d.rounded_rectangle((54,85,446,432),24,fill='#146248')
  for j in range(3):
   for k in range(4):
    x=83+j*116;y=120+k*74;d.rectangle((x,y,x+100,y+56),fill='#75d896' if k==0 else '#e5fff1')
 elif i==6:
  text('</>',250,245,193,'#9defdf')
  for j in range(3):d.rounded_rectangle((80,365+j*32,379-44*(j%2),378+j*32),6,fill=['#ff9863','#bad2ff','#faf6ee'][j])
 else:
  for j in range(12):
   a=j*pi/6;x=250+121*cos(a);y=254+121*sin(a)
   d.ellipse((x-77,y-77,x+77,y+77),fill='#5342df')
  d.ellipse((162,166,338,342),fill='#ffdd42')
 text(formats[i],250,603,94)
 return texture(np.array(im))
prints=[artwork(i) for i in range(8)]
badge=Image.new('RGBA',(160,160));d=ImageDraw.Draw(badge)
d.ellipse((3,3,157,157),fill='#128660',outline='white',width=10)
d.line([(42,80),(68,106),(119,54)],fill='white',width=15,joint='curve')
tick=texture(np.array(badge))
def check(x,y,r):
 quad(tick,x,y,r,r)
studio,sea,mac=map(texture,[room,sky,size(read('laptop.png'),W,H)])
sunset=texture(np.uint8(np.clip(sky.astype('f')*[.77,.46,.55]+[56,12,38],0,255)))
def init(w,h):
 global fb,sw,sh
 sw,sh=w,h;fb=ctx.simple_framebuffer((w,h),components=4);fb.use()
def opening(t):
 if t<3.08:
  a=thermal(3.1-2.75*Y+.44*np.sin(t*2+X*3)+t*.74)
  m=sil[:135,:,None]*np.clip(np.arange(108)[None,:,None]/26,0,1)**1.5
  b=thermal(1.1+np.sin(X[:,:108]*9+t*3)+Y[:,:108]*2+portrait[:135,:,0]/215)
  a[:,66:174]=a[:,66:174]*(1-m)+b*m
  tx=texture(c.GaussianBlur(a,(0,0),2.1))
  z=1.01+.23*curve(t,0,2.9);quad(tx,960+46*sin(t*1.6),540+42*sin(t),W*z+100,H*z+100,col=(224,207,232));tx.release()
  for i,(s,x) in enumerate([('Photos.',635),('Videos.',964),('Music.',1278)]):
   u=pop(t,.24+i*.16,.69);typeat(s,x,540+105*(1-u),89*(.82+.18*u),white,sat(u*1.6),rx=-1.18*(1-u))
  if t>2.16:
   a=np.full((45,80,4),255,'uint8');a[:,:,3]=255*(tiles<t-2.16)
   tx=texture(a);tx.filter=(gl.NEAREST,gl.NEAREST);quad(tx,col=paper);tx.release()
 elif t<6.18:
  for i,(s,st,en) in enumerate([('One code.',3.04,4.01),('Any file type.',4.01,5.12),('Introducing',5.12,6.18)]):
   if st<=t<en:
    q=pop(t,st,.58);o=e(t,en-.24,en)
    typeat('{  '+s+'  }',960,540+94*(1-q)-93*o,84*(.84+.16*q),black,sat(q*2)*(1-o),rx=.9*(1-q)-o)
  dx=378+255*pop(t,4,.7)-212*pop(t,5.12,.7)
  for k in (-1,1):
   for j in (-1,1):
    v=pop(t,3.01,.58);o=e(t,5.82,6.18)
    box(960+k*dx*v,540+j*174*v,19,19,black,op=1-o,r=pi*(1-v+o))
cdmask=mask('CD',360,'arialbd')
_,labs=c.connectedComponents(np.uint8(cdmask<.5))
hole=labs==labs[labs.shape[0]//2,int(labs.shape[1]*.75)]
hole=np.pad(hole,600)
portal=texture(np.dstack([np.full((*hole.shape,3),255,'uint8'),np.uint8(~hole)*255]))
ph,pw=hole.shape
hole=hole[600:-600,600:-600]
holex=np.where(hole)[1].mean()-hole.shape[1]*.5
def scene(t,clock=None):
 prog['now'].value=t if clock is None else clock
 prog['blendSky'].value=e(t,20.81,23.5)
 ctx.clear(*[v/255 for v in paper],1)
 if t<6.18:opening(t);return
 if t<9.03:
  p=e(t,6.18,6.64);u=e(t,7.66,9.03);s=1.27/(1-.961*u)
  x=960-holex*s*u;y=475+65*u+52*(1-p)
  if t>7.48:
   scene(9.03,t)
   box(960,540,1920,1080,paper,op=1-e(t,7.48,7.99))
   quad(portal,x,y,pw*s,ph*s,col=paper)
  typeat('CD',x,y,360*s,black,p,font='arialbd')
  v=e(t,6.41,6.88)
  typeat('cd.yash0.in',x,y+202*s+29*(1-v),58*s,black,v*(1-e(t,7.67,8.2)))
  return
 if t<18.98:
  v=curve(t,9,11.54);z=1+.21*curve(t,9,10.6)+1.93*e(t,10,11.57)
  z+=.082*(1-v)
  mx=960+68*sin((t-9)*2.15)*(1-v);my=540-96*z*(1-v)+27*cos((t-9)*2.25)*(1-v)
  if z<3.22:quad(studio,mx,my+96*z,W*z,H*z)
  g=z/3.;h=z*340/1080
  a=e(t,11.32,12.1);b=e(t,12.12,13.78);drop=e(t,13.56,14.13)
  code=e(t,13.92,14.62)
  close=e(t,15.46,16.62);pan=curve(t,16.05,18.19)
  g*=1+2.67*close;h*=1+2.67*close
  mx+=g*(340-680*pan)*close;my-=h*40*close;mx-=2970*e(t,18.03,18.98)
  def xy(x,y):return mx+g*(x-960),my+h*(y-540)
  def rect(x,y,w,l,col,rad=0,op=1,blur=0):box(*xy(x,y),w*g,l*h,col,rad*g,op,blur*g)
  def label(s,x,y,n,col=black,op=1,**kw):typeat(s,*xy(x,y),n*g,col,op,**kw)
  if t>=18.03:quad(sea,960,540,3072,1728)
  if t<18.8:quad(sea,mx,my,1920*g,1080*h,op=1-e(t,18.03,18.8))
  if 11.28<t<18.03:
   quad(sea,mx,my,1920*g,1080*h,op=e(t,11.28,11.58))
  sx=1230-270*drop;sy=540
  k=1-.065*sin(pi*e(t,13.62,14.06))
  ww=(760+338*code)*k;hh=(388+53*code)*k
  rect(sx,sy+20,ww+148,hh+150,(10,65,83),64,.21,73)
  rect(sx,sy,ww,hh,white,59,.96)
  if code<1:
   label('Send files',sx,508,80,black,1-code,font='arialbd')
   label('Drop your files here',sx,606,40,(78,86,93),1-code)
   rect(sx,408,62,7,orange,3,1-code)
  if code>0:
   label('Share this code',960,410,46,black,code*(1-close))
   for i,d in enumerate('48216'):
    v=pop(t,14.29+i*.176,.62)
    x=960+(i-2)*179
    rect(x,580,156,201,(237,239,235),28,code)
    label(d,x,580+68*(1-v),140*(.86+.14*v),black,sat(v),rx=1.45*(1-v))
   label('8 files',960,717,32,(86,87,86),code*(1-close))
  else:
   for i in range(8):
    j=i%4;l=i//4
    f=e(t,12.03+i*.035,12.74+i*.025)
    dx=418+164*(j-1.5);dy=531+(l-.5)*234
    u=curve(t,12.17+i*.027,13.69+i*.018)
    x=mix(dx,464+(i-3.5)*21,f)+765*u
    y=mix(dy,474+(i-3.5)*4,f)+61*u-135*sin(pi*u)
    printpic(i,*xy(x,y),g*(144+36*f)*(1-drop),.08*sin(pi*u),-.35*sin(pi*u),f*(i-3.5)*.098+.04*sin(t*2+i)*(1-f))
   px=670-248*a+833*b;py=868-300*a+14*b-151*sin(pi*b)
   point(*xy(px,py),g*(1-.21*sin(pi*a))*(1-drop),-.16*sin(pi*b))
  
  return
 if t<24.5:
  arr=e(t,22.15,24.48)
  quad(sea)
  if arr>0:
   z=1+2.85*(1-arr)
   xx=960+970*(1-arr)
   quad(mac,xx,540+50*z*(1-arr),W*z,H*z,op=sat(4*arr))
   quad(sunset,xx,540-50*z*arr,804*z,474*z,op=sat(4*arr))
  # Track a spaced stream through a banking turn, then pull it into the laptop.
  def path(i):
   s=t-.133*i
   a=curve(s,18.94,20.35);b=e(s,21.84,23.51)
   x=-1400+a*(2100-i*173+93*sin(2.5*s))
   y=196*sin((s-19.9)*3.21)+47*sin(4.5*s)
   z=286*sin(3.4*s+.33)+68
   return mix(x,104,b),mix(y,-48,b),mix(z,-220,b),b,s
  for j in range(63):
   v=(j*.61803+.97*(t-19))%1
   k=e(t,19,19.9)*(1-e(t,22.16,23.18))
   y=540+435*sin(j*41.732)+39*cos(t*2+j)
   box(2100-2340*v,y,(19+70*(j%4))*k,2+j%4,white,3,.48*k*sin(pi*v)**2,r=.08*sin(t+j))
  for z,i in sorted((path(i)[2],i) for i in range(8)):
   x,y,z,b,s=path(i)
   ang=.32*cos((s-19.9)*3.21)
   printpic(i,960+x,540+y,221*(1-.86*b),.24*sin(3*s),-.26+.5*sin(3.4*s+.2),ang,z,1-e(b,.72,1))
  x,y,z,b,s=path(-1)
  point(960+x*(1-b*.4),540+y,1.38-b,.56+.32*sin(t*3))
  return
 receiver(t)
def receiver(t):
 zoomin=e(t,24.52,25.82);swoop=e(t,27.87,28.93);rush=e(t,31.35,32.5)
 z=1+2.74*zoomin-2.74*swoop+1.56*rush
 drift=swoop*(1-rush)
 z+=drift*(.128+.05*sin(t*2.75))
 cx=960+drift*67*sin((t-28)*2.14);cy=540-50*z*(1-zoomin+swoop-rush)+drift*34*cos(t*2.2)
 if t<32.5:
  if z<1:
   quad(sunset,960,540,2432,1368)
  quad(mac,cx,cy+50*z,W*z,H*z)
  quad(sunset,cx,cy,804*z,474*z)
  g=z*804/W
  def pos(x,y):return cx+(x-960)*g,cy+(y-540)*g
  v=pop(t,24.55,.66);op=1-e(t,27.85,28.43)
  if op>0:
   box(cx,cy,1080*g*v,460*g*v,white,52*g,op)
   typeat('Receive files',cx,cy-128*g,62*g,black,op*sat(v),font='arialbd')
   for i,d in enumerate('48216'):
    p=pop(t,26+.25*i,.38);x,y=pos(640+126*i,562)
    box(x,y,110*g,149*g,(235,236,232),18*g,op*sat(v))
    if p>0:typeat(d,x,y+22*g*(1-p),89*g*p,black,op)
    elif t>25.5 and (i==0 or t>=25.75+.25*i):box(x,y,4*g,82*g,orange,1,op)
   k=1-.14*sin(pi*e(t,27.69,27.98))
   box(*pos(1344,562),201*g*k,149*g*k,orange,24*g,op*sat(v))
   typeat('Enter',*pos(1344,562),48*g*k,black,op*sat(v))
   p=e(t,26.83,27.75)
   point(*pos(982+390*p,761-178*p-43*sin(pi*p)),g*k*op)
  if t>27.86:
   # Each file follows a helix ending exactly at its own desktop slot.
   done=0
   for i in range(8):
    end=30.19+i*.204
    if t>end:done+=1
   if t<32.47:
    alpha=e(t,28.16,28.68)
    box(cx,cy,698*z,389*z,white,32*z,alpha*.94)
    msg=('Receiving files' if not done else str(done)+' of 8 received') if done<8 else 'All files received'
    typeat(msg,cx,cy-136*z,40*z,black,alpha,font='arialbd')
   flight=[]
   for i in range(8):
    end=30.19+i*.204
    a=e(t,27.83+.076*i,28.84+.079*i)
    u=curve(t,end-1.16,end)
    theta=i*pi/4+1.68*(t-28)-.34*u
    depth=(1140*(1-a)+250+185*sin(theta))*(1-u)
    tx=(i%4-1.5)*142*z;ty=(-17+137*(i//4))*z
    x=mix(553*cos(theta),tx,u)
    y=mix(319*sin(theta),ty,u)
    w=mix(218,84*z,u)
    flight.append((depth,i,cx+x,cy+y,w,-.34*cos(theta)*(1-u),.84*sin(theta)*(1-u),.35*cos(theta)*(1-u),sat(a*3),pop(t,end,.38)))
   for depth,i,x,y,w,rx,ry,r,alpha,p in sorted(flight):
    printpic(i,x,y,w,rx,ry,r,depth,alpha,.17)
    if p>0:check(x+w*.42,y+w*.54,40*z*p)
   f=e(t,32.26,32.5)
   if f:box(960,540,1920,1080,paper,op=f)
  return
 v=e(t,32.52,33.12);f=e(t,33.22,35.4);out=e(t,36.13,37.63)
 grad(t*.57,out)
 for i in range(8):
  q=pop(t,32.5+i*.038,.67)
  u=e(t,33.04+i*.06,34.79+i*.08)
  j=e(t,36.04+i*.057,37.33+i*.052)
  d=i-3.5
  x=960+d*(16+195*u)+sin(t*2+i)*7
  y=540+100*(1-q)-72*u+u*8*d*d+1300*j
  printpic(i,x,y,(275-61*u)*q,.23*sin(i+t)*(1-u),.52*sin(i+t)*(1-u)+.07*d*u,.055*d+.04*sin(i+t*2),110*cos(t*2+i)*(1-u)-210*j)
 for i in range(8):
  j=e(t,36.04+i*.057,37.33+i*.052)
  d=i-3.5
  check(960+d*211,617+8*d*d+1300*j,65*pop(t,34.81+.074*i,.43))
 check(638,877-43*f,69*v*(1-e(t,35.9,36.59)))
 typeat('Every file received',1002,877-43*f,66,black,v*(1-e(t,35.9,36.59)))
 q=pop(t,36.95,.88)
 typeat('Share files with five digits.',960,483+78*(1-q),92,black,sat(q))
 u=pop(t,37.34,.74)
 typeat('cd.yash0.in',960,627+40*(1-u),61,black,sat(u),font='arialbd')
def get(t):
 scene(t);return np.frombuffer(fb.read(components=3,alignment=1),np.uint8).reshape(sh,sw,3)
if __name__=='__main__':
 if len(sys.argv)==1:
  init(384,216)
  times=[1.9,4.72,6.93,8.25,8.6,9.2,10.8,11.8,12.96,13.66,14.96,15.55,16.54,17.4,18.23,19.64,20.24,20.89,22.36,23.52,24.48,25.8,26.64,27.73,28.63,29.64,30.61,32.12,33.39,35.77,36.95,38.7]
  c.imwrite('mixed-proof.jpg',np.vstack([np.hstack([get(t) for t in times[i:i+4]]) for i in range(0,len(times),4)])[:,:,::-1])
 else:
  init(1920,1080)
  enc=sp.Popen(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1920x1080','-r','60','-i','-','-c:v','h264_nvenc','-preset','p5','-rc','vbr','-cq','17','-b:v','0','-pix_fmt','yuv420p','mixed-motion.mp4'],stdin=sp.PIPE)
  for i in range(2400):
   t=i/60
   a=get(t)
   if any(x<t<y for x,y in [(2.2,2.9),(7.8,9),(10.1,11.45),(12.4,13.9),(15.5,23.9),(24.7,25.7),(27.9,31.9),(36.25,37.6)]):
    a=c.addWeighted(a,.5,get(t+.005),.5,0)
   enc.stdin.write(a)
   if i%300==0:print(i,flush=True)
  enc.stdin.close();sys.exit(enc.wait())



