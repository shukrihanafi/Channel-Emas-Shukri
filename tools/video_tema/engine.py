import sys,math,json,subprocess,numpy as np,cv2
from PIL import Image,ImageDraw,ImageFont,ImageFilter
W,H,FPS=1080,1920,30; CX=490; MAXW=760
F={}
def font(n,s):
    k=(n,int(s))
    if k not in F:
        p={'anton':'f/anton.woff2','arch':'f/arch.woff2','script':'f/dafoe.woff2','pop':'/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf','lora':'/usr/share/fonts/truetype/google-fonts/Lora-Italic-Variable.ttf'}[n]
        F[k]=ImageFont.truetype(p,int(s))
        if n=='lora': F[k].set_variation_by_axes([700])
    return F[k]
rng=np.random.default_rng(7)
yy,xx=np.mgrid[0:H,0:W].astype(np.float32)
def blob(cx,cy,rx,ry): return np.exp(-(((xx-cx)/rx)**2+((yy-cy)/ry)**2))[...,None]
def rgb(h): return (int(h[1:3],16),int(h[3:5],16),int(h[5:7],16))
def bgr(h): return np.array(rgb(h)[::-1],np.float32)
def grad(a,b):
    g=(yy/H)[...,None]; return (bgr(a)*(1-g)+bgr(b)*g).astype(np.float32)
def grain(im,s=3.0):
    return im+cv2.resize(rng.normal(0,s,(H//2,W//2)).astype(np.float32),(W,H))[...,None]
def mix(im,col,m): return im*(1-m)+bgr(col)*m
def bg_char():
    im=grad('#17140F','#26211A'); im=mix(im,'#5A4318',blob(860,1500,420,520)*0.55); im=mix(im,'#4A1414',blob(60,500,380,520)*0.45)
    return grain(im)
def bg_paper():
    im=grad('#ECE8DF','#DFD8CA')
    for x0 in (80,400,720):
        y=1520
        while y<1900:
            cv2.line(im,(x0,y),(x0+int(rng.integers(180,280)),y),(170,176,182),8); y+=30
    return grain(im,4)
def bg_navy():
    im=grad('#0E1A33','#070D1C'); im=mix(im,'#B08A34',blob(900,400,300,380)*0.25); return grain(im)
def bg_red():
    im=grad('#96141C','#4A070D')
    for x in range(0,W,64):
        t=3 if x%256==0 else 2; im[:,x:x+t]=mix(im[:,x:x+t],'#FFC835',0.3)
    for y in range(0,H,64):
        t=3 if y%256==0 else 2; im[y:y+t]=mix(im[y:y+t],'#FFC835',0.3)
    return grain(im*(1-0.45*np.clip(((xx-540)/760)**2+((yy-960)/1200)**2-0.25,0,1))[...,None])
def bg_coal():
    return grain(mix(grad('#101014','#1B1B20'),'#4A3A10',blob(490,1100,460,620)*0.5))
def bg_dred():
    im=mix(grad('#3A080C','#12030A'),'#B01E24',blob(490,800,520,620)*0.55); return grain(mix(im,'#C9951F',blob(900,1650,360,420)*0.3))
def over(dst,src,x,y,al=1.0):
    h,w=src.shape[:2]; x,y=int(round(x)),int(round(y))
    x0,y0=max(x,0),max(y,0); x1,y1=min(x+w,W),min(y+h,H)
    if x1<=x0 or y1<=y0: return
    s=src[y0-y:y1-y,x0-x:x1-x].astype(np.float32); a=s[...,3:]/255*al
    r=dst[y0:y1,x0:x1]; r[:]=r*(1-a)+s[...,2::-1]*a
def ease(p):
    p=min(max(p,0),1); c=1.70158; return 1+(c+1)*(p-1)**3+c*(p-1)**2
def zoom(im,z,fx=0.5,fy=0.45):
    if abs(z-1)<0.0008: return im
    M=np.float32([[z,0,(1-z)*W*fx],[0,z,(1-z)*H*fy]])
    return cv2.warpAffine(im,M,(W,H),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
def cover(img,fx=0.5,fy=0.5,z=1.0):
    h,w=img.shape[:2]; k=max(W/w,H/h)*z
    M=np.float32([[k,0,-(w*k-W)*fx],[0,k,-(h*k-H)*fy]])
    return cv2.warpAffine(img,M,(W,H),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE)
def shadowed(layer,blur=14,off=12,op=0.55):
    pad=50
    c=Image.new('RGBA',(layer.width+pad*2,layer.height+pad*2))
    a=Image.new('L',c.size); a.paste(layer.split()[3].point(lambda v:int(v*op)),(pad,pad+off))
    sh=Image.new('RGBA',c.size); sh.putalpha(a.filter(ImageFilter.GaussianBlur(blur)))
    c.alpha_composite(sh); c.alpha_composite(layer,(pad,pad)); return c
def fitfont(t,f,sz,maxw):
    while font(f,sz).getlength(t)>maxw and sz>30: sz-=2
    return font(f,sz),sz
def text_sprite(t,kind,size=None,color=None,maxw=MAXW,rot=0):
    """kind: big ital gold small chip note head strike"""
    fn={'big':'anton','gold':'anton','ital':'lora','small':'pop','chip':'anton','note':'arch','strike':'anton','head':'pop','tape':'arch','label':'arch','yell':'anton'}[kind]
    size=size or {'big':140,'gold':190,'ital':74,'small':54,'chip':104,'note':84,'strike':100,'head':34,'tape':56,'label':96,'yell':150}[kind]
    if kind=='head': t=' '.join(t)
    pad_x={'chip':34,'note':44,'tape':40,'label':34}.get(kind,0)
    f,size=fitfont(t,fn,size,maxw-pad_x*2-10)
    bb=f.getbbox(t); tw=bb[2]-bb[0]; th=bb[3]-bb[1]
    m=26; w=tw+pad_x*2+m*2
    h=th+m*2+({'chip':44,'note':70,'head':18,'tape':40,'label':44}.get(kind,0))
    im=Image.new('RGBA',(w,h)); d=ImageDraw.Draw(im)
    ox=m+pad_x-bb[0]; oy=(h-th)//2-bb[1]
    if kind=='chip':
        bgc,fg=color or ('#F2C14E','#17140F')
        d.rounded_rectangle((m,m,w-m,h-m),14,fill=bgc); d.text((ox,oy),t,font=f,fill=fg)
    elif kind=='note':
        bgc,fg=color or ('#FFD95A','#2A0A0C')
        d.rectangle((m,m,w-m,h-m),fill=bgc); d.text((ox,oy+6),t,font=f,fill=fg)
        tape=Image.new('RGBA',(150,44),(244,237,224,190)).rotate(-4,expand=True)
        im.alpha_composite(tape,(w//2-tape.width//2,0))
    elif kind=='gold':
        mask=Image.new('L',(w,h)); ImageDraw.Draw(mask).text((ox,oy),t,font=f,fill=255,stroke_width=0)
        g=np.clip((np.arange(h)-oy-bb[1])/max(th,1),0,1)[:,None,None]
        col=np.array(rgb('#FFE9A8'))*(1-g)+np.array(rgb('#B9862B'))*g
        d.text((ox,oy),t,font=f,fill=(40,24,4,255),stroke_width=6,stroke_fill=(40,24,4,255))
        gi=Image.fromarray(np.repeat(col,w,1).astype(np.uint8)).convert('RGBA'); gi.putalpha(mask); im.alpha_composite(gi)
    elif kind=='tape':
        pts=[(m,m+6)]+[(x,m+int(rng.integers(0,9))) for x in range(m+30,w-m,34)]+[(w-m,m+4),(w-m,h-m-6)]+[(x,h-m-int(rng.integers(0,9))) for x in range(w-m-30,m,-34)]+[(m,h-m)]
        d.polygon(pts,fill='#EFEDE8'); d.text((ox,oy),t,font=f,fill='#1A1A1A')
    elif kind=='label':
        d.rectangle((m,m,w-m,h-m),fill='#FFDA4C'); d.text((ox,oy),t,font=f,fill='#1A1A1A')
    elif kind=='yell':
        gl=Image.new('RGBA',(w,h)); ImageDraw.Draw(gl).text((ox,oy),t,font=f,fill=(255,214,30,150)); im.alpha_composite(gl.filter(ImageFilter.GaussianBlur(16))); d=ImageDraw.Draw(im)
        d.text((ox,oy),t,font=f,fill=color or '#FFE94A',stroke_width=3,stroke_fill=(20,6,6))
    elif kind=='head':
        d.text((ox,oy),t,font=f,fill=color or '#C9A24A')
        d.line((m,h-8,w-m,h-8),fill=color or '#C9A24A',width=2)
    else:
        c=color or '#FFFFFF'
        dark=sum(rgb(c))<250
        d.text((ox,oy),t,font=f,fill=c,stroke_width=0 if dark else 4,stroke_fill=(16,10,8))
        if kind=='strike': d.line((m,h//2+4,w-m,h//2-8),fill='#E03B2F',width=14)
    if rot: im=im.rotate(rot,expand=True,resample=Image.BICUBIC)
    return np.array(shadowed(im,9,8,0.0 if kind=='head' else 0.55))
def T(t,at,y,kind='big',size=None,color=None,rot=0,maxw=MAXW,x=CX,fx='pop'):
    return dict(type='img',img=text_sprite(t,kind,size,color,maxw,rot),at=at,x=x,y=y,fx=fx)
def Burst(at,x,y,r=430,col='#F2C14E',op=0.3): return dict(type='burst',at=at,x=x,y=y,r=r,col=col,op=op,fx='slide')
def Card(path,at,y,w=740,rot=-3,x=CX,outline=None,label=None,crop=None):
    src=Image.open(path).convert('RGB')
    if crop: src=src.crop(crop)
    h=int(src.height*w/src.width); src=src.resize((w,h),Image.LANCZOS)
    b=18; lab=52 if label else 0
    im=Image.new('RGBA',(w+b*2,h+b*2+lab),(244,241,234,255)); im.paste(src,(b,b))
    d=ImageDraw.Draw(im)
    if outline:
        x0,y0,x1,y1=outline; d.rounded_rectangle((b+x0*w,b+y0*h,b+x1*w,b+y1*h),10,outline=(214,40,32),width=7)
    if label: d.text((im.width//2,h+b*2+lab//2-8),label,font=font('pop',28),fill=(60,50,40),anchor='mm')
    im=im.rotate(rot,expand=True,resample=Image.BICUBIC)
    return dict(type='img',img=np.array(shadowed(im,18,20,0.6)),at=at,x=x,y=y,fx='drop')
def cutout(n,h_scale):
    a=Image.open(f'lib/cut{n}.png').convert('RGBA')
    al=np.array(a)[...,3]; al[al<20]=0; a.putalpha(Image.fromarray(al))
    a=a.crop(a.getbbox())
    a=a.resize((int(a.width*h_scale),int(a.height*h_scale)),Image.LANCZOS)
    p=30; al=cv2.copyMakeBorder(np.array(a)[...,3],p,p,p,0 if False else p,cv2.BORDER_CONSTANT)
    ring=cv2.dilate(al,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(19,19)))
    im=Image.new('RGBA',(a.width+p*2,a.height+p*2)); w=Image.new('RGBA',im.size,(255,255,255,255)); w.putalpha(Image.fromarray(ring)); im.alpha_composite(w); im.alpha_composite(a,(p,p))
    return im
def Pose(n,at,top,height=900,x=CX,z=None):
    a=Image.open(f'lib/cut{n}.png'); al=np.array(a)[...,3]; al[al<20]=0
    bb=Image.fromarray(al).getbbox(); sc=z or height/(bb[3]-bb[1])
    im=cutout(n,sc)
    return dict(type='pose',img=np.array(shadowed(im,16,14,0.5)),at=at,x=x,top=top-80,fx='pop')
class Clip:
    def __init__(s,path,start=0.5,fx=0.5,dark=0.35):
        s.cap=cv2.VideoCapture(path); s.fps=s.cap.get(5) or 30; s.fx=fx; s.start=start; s.dark=dark; s.i=-1; s.fr=None
        s.dur=s.cap.get(7)/s.fps
    def get(s,u):
        want=int(min(s.start+u,s.dur-0.15)*s.fps)
        if want<s.i or s.i<0 or want-s.i>60: s.cap.set(1,want); s.i=want-1
        while s.i<want:
            ok,f=s.cap.read(); s.i+=1
            if ok: s.fr=f
        im=cover(s.fr,s.fx).astype(np.float32)
        g=(np.clip((1100-yy[:,:1])/800,0,1)*s.dark+np.clip((yy[:,:1]-900)/900,0,1)*s.dark)[...,None]
        return im*(1-g-0.1)
def load_bg(b):
    if isinstance(b,Clip): return b
    return b
WMS=Image.new('RGBA',(360,80)); ImageDraw.Draw(WMS).text((180,40),'shukriee.com',font=font('pop',40),fill=(255,255,255,135),anchor='mm',stroke_width=2,stroke_fill=(0,0,0,80))
WM=np.array(WMS.filter(ImageFilter.GaussianBlur(0.8)))
NOISE=[cv2.resize(rng.normal(0,1.6,(H//2,W//2)).astype(np.float32),(W,H))[...,None] for _ in range(4)]
class Video:
    def __init__(s,scenes,card_at,trans='swipe',cta_end=1.9,hooks=None):
        s.sc=scenes; s.card_at=card_at; s.end=card_at+cta_end; s.trans=trans
        s.card=cv2.imread('lib/card.png')
    def scene_frame(s,i,t):
        sc=s.sc[i]; a=sc['a']; b=s.sc[i+1]['a'] if i+1<len(s.sc) else s.card_at
        u=t-a; b_=sc['bg']
        if isinstance(b_,Clip): im=zoom(b_.get(u),1.0+0.05*u/(b-a))
        else: im=zoom(b_,1.0+0.035*u/(b-a)).copy()
        for e in sc['els']:
            v=t-(e['at']-0.04)
            if v<0 or (e.get('until') and t>e['until']): continue
            if e['type']=='burst':
                lay=np.zeros((H,W),np.uint8); n=24
                pts=[]
                for q in range(n*2):
                    rr=e['r']*(1.0 if q%2==0 else 0.62)*ease(v/0.3); an=q*math.pi/n+t*0.24
                    pts.append((e['x']+rr*math.cos(an),e['y']+rr*math.sin(an)))
                cv2.fillPoly(lay,[np.int32(pts)],255,cv2.LINE_AA)
                al_=lay[...,None].astype(np.float32)/255*e['op']
                im=im*(1-al_)+bgr(e['col'])*al_
                continue
            img=e['img']; k=ease(v/0.24); al=min(v/0.12,1); dy=0
            if e['fx']=='pop': z=0.82+0.18*k
            elif e['fx']=='drop': z=1.12-0.12*k; dy=-50*(1-min(v/0.3,1))
            elif e['fx']=='stamp': z=1.5-0.5*min(v/0.14,1)
            else: z=1.0; dy=40*(1-min(v/0.22,1))
            if e['type']=='pose': z*=1+0.03*u/(b-a)
            r=cv2.resize(img,None,fx=z,fy=z,interpolation=cv2.INTER_AREA if z<1 else cv2.INTER_LINEAR) if abs(z-1)>0.004 else img
            if e['type']=='pose': over(im,r,e['x']-r.shape[1]/2,e['top'],al)
            else: over(im,r,e['x']-r.shape[1]/2,e['y']-r.shape[0]/2+dy,al)
        if sc.get('fx'): im=sc['fx'](im,t)
        return im
    def render(s,t,fi):
        if t>=s.card_at:
            u=t-s.card_at; im=cover(s.card,z=1.0+0.03*u/1.9).astype(np.float32)
            if u<0.3: im=im*(u/0.3)+s.render(s.card_at-0.04,fi)*(1-u/0.3)+bgr('#F2C14E')*math.sin(math.pi*u/0.3)*0.2
            return np.clip(im,0,255)
        i=max(k for k in range(len(s.sc)) if s.sc[k]['a']<=t)
        sc=s.sc[i]; u=t-sc['a']
        im=s.scene_frame(i,t)
        if i>0 and u<0.18:
            q=u/0.18
            if s.trans=='swipe':
                prev=s.scene_frame(i-1,sc['a']-0.02); x=int(W*(1-(1-(1-q)**3)))
                out=prev.copy()
                if x<W: out[:,x:]=im[:,:W-x]; out[:,max(x-14,0):x]*=0.6
                im=out
            elif s.trans=='punch': im=zoom(im,1.0+0.14*(1-q))
            elif s.trans=='flash': im=zoom(im,1.0+0.08*(1-q))+bgr('#FFE14A')*(1-q)*0.45
            else: im=zoom(im,1.0+0.05*(1-q)); 
        im=im+NOISE[fi%4]
        if not sc.get('nowm'):
            over(im,WM,sc.get('wmx',CX-180),sc.get('wm',1335))
        return np.clip(im,0,255)
def run(v,argv):
    if argv[1]=='test':
        ts=[float(x) for x in argv[2].split(',')]; tiles=[]
        for t in ts:
            fr=v.render(t,int(t*30)).astype(np.uint8); fr=cv2.resize(fr,(360,640))
            cv2.putText(fr,f'{t:.1f}',(8,630),0,0.6,(0,255,0),2); tiles.append(fr)
        while len(tiles)%6: tiles.append(np.zeros_like(tiles[0]))
        cv2.imwrite(argv[3],np.vstack([np.hstack(tiles[i:i+6]) for i in range(0,len(tiles),6)]))
    elif argv[1]=='info': print(v.card_at,v.end)
    elif argv[1]=='part':
        a,b=int(argv[2]),int(argv[3])
        ff=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s','1080x1920','-r','30','-i','-','-c:v','libx264','-preset','veryfast','-crf','16','-pix_fmt','yuv420p',argv[4]],stdin=subprocess.PIPE)
        for i in range(a,b): ff.stdin.write(v.render(i/30,i).astype(np.uint8).tobytes())
        ff.stdin.close(); ff.wait()
