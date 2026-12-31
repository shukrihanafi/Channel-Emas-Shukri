import sys,numpy as np,cv2
from PIL import Image,ImageDraw,ImageFont,ImageFilter
W,H=1080,1920
def latar():
    bg=np.zeros((H,W,3),np.float32)+np.array((150,20,28),np.float32)
    for x in range(0,W,64): bg[:,x:x+(3 if x%256==0 else 2)]=bg[:,x:x+2].mean((0,1))*0.55+np.array((255,200,53))*0.45
    for y in range(0,H,64): bg[y:y+(3 if y%256==0 else 2)]=bg[y:y+(3 if y%256==0 else 2)]*0.55+np.array((255,200,53))*0.45
    yy,xx=np.mgrid[0:H,0:W]
    bg*=(1-0.45*np.clip(((xx-540)/760)**2+((yy-960)/1200)**2-0.25,0,1))[...,None]
    bg+=np.random.default_rng(1).normal(0,4,(H,W,1))
    im=Image.fromarray(np.clip(bg,0,255).astype(np.uint8)).convert('RGBA')
    return im

def make(t1,t2,pose,sc_max,name):
    im=latar()
    def fit(t,w,mx):
        s=mx
        while ImageFont.truetype('f/anton.woff2',s).getbbox(t)[2]-ImageFont.truetype('f/anton.woff2',s).getbbox(t)[0]>w: s-=1
        return ImageFont.truetype('f/anton.woff2',s),s
    f1,s1=fit(t1,860,190); f2,s2=fit(t2,780,165)
    bb=f1.getbbox(t1); y1=312-bb[1]; x=540-(bb[0]+bb[2])/2
    sh=Image.new('RGBA',(W,H)); ImageDraw.Draw(sh).text((x,y1+8),t1,font=f1,fill=(0,0,0,200)); im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(10)))
    d=ImageDraw.Draw(im); d.text((x,y1),t1,font=f1,fill='white'); b1=y1+bb[3]
    hg=f2.getbbox('HG'); lh=hg[3]-hg[1]+52; tb=f2.getbbox(t2); lw=tb[2]-tb[0]+56
    gr=np.linspace(0,1,lh)[:,None,None]; col=np.array((255,222,80))*(1-gr)+np.array((255,180,30))*gr
    col=Image.fromarray(np.repeat(col,lw,1).astype(np.uint8))
    lab=Image.new('RGBA',(lw,lh)); m=Image.new('L',(lw,lh)); ImageDraw.Draw(m).rounded_rectangle((0,0,lw-1,lh-1),22,fill=255); lab.paste(col,(0,0),m)
    ImageDraw.Draw(lab).text((28-tb[0],26-hg[1]),t2,font=f2,fill=(15,10,10)); lab=lab.rotate(2,expand=True,resample=Image.BICUBIC)
    ly=int(b1+20); shp=Image.new('RGBA',(W,H)); shp.paste((0,0,0,170),(540-lab.width//2,ly+10),lab.split()[3]); im.alpha_composite(shp.filter(ImageFilter.GaussianBlur(10))); im.alpha_composite(lab,(540-lab.width//2,ly))
    pt=ly+lab.height+18
    cut=Image.open(f'lib/cut{pose}.png').convert('RGBA'); a=np.array(cut)[...,3]; a[a<20]=0; cut.putalpha(Image.fromarray(a)); bx=cut.getbbox(); cut=cut.crop(bx)
    top=pt+96+18
    sc=min(sc_max,1060/cut.width)
    sc=max(sc,(1690-top)/cut.height)
    c=cut.resize((int(cut.width*sc),int(cut.height*sc)),Image.LANCZOS)
    P=30; al=cv2.copyMakeBorder(np.array(c)[...,3],P,P,P,P,cv2.BORDER_CONSTANT); ring=cv2.dilate(al,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(29,29)))
    pose_=Image.new('RGBA',(c.width+2*P,c.height+2*P),(255,255,255,255)); pose_.putalpha(Image.fromarray(ring)); pose_.alpha_composite(c,(P,P))
    lay=Image.new('RGBA',(W,H)); lay.paste(pose_,(540-pose_.width//2,top-P+14),pose_)
    shd=Image.new('RGBA',(W,H)); shd.paste((0,0,0,140),(0,16),lay.split()[3]); im.alpha_composite(shd.filter(ImageFilter.GaussianBlur(18))); im.alpha_composite(lay)
    pf=ImageFont.truetype('f/arch.woff2',52); pw=pf.getlength('shukriee.com')+90
    d=ImageDraw.Draw(im); d.rounded_rectangle((540-pw/2,pt,540+pw/2,pt+96),48,fill=(20,16,16),outline=(255,200,53),width=5); d.text((540,pt+48),'shukriee.com',font=pf,fill='white',anchor='mm')
    im.convert('RGB').save(f'thumb_{name}.png'); return im.convert('RGB').crop((0,240,1080,1680))
