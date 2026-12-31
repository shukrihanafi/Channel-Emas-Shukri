import sys,cv2,numpy as np,math
from engine import *
C=bg_char(); P=bg_paper(); N=bg_navy()
GOLD='#F2C14E'; INK='#17140F'
def head(t,n,dark=True): return T(f'{t} · {n}',0,285,'head',color='#C9A24A' if dark else '#7A1418',fx='slide')
def H0(a,t,n,dark=True):
    h=head(t,n,dark); h['at']=a; return h
K='keratan_kosmo.png'
def glass(t0,cx,cy,r):
    def f(im,t):
        u=t-t0
        if u<0 or u>1.3: return im
        x=int(cx-260+520*(u/1.3)); z=1.22
        big=zoom(im,z,x/W,cy/H)
        m=np.zeros((H,W),np.float32); cv2.circle(m,(x,cy),r,1.0,-1,cv2.LINE_AA)
        m=cv2.GaussianBlur(m,(0,0),2)[...,None]
        out=im*(1-m)+np.minimum(big*1.06+8,255)*m
        cv2.circle(out,(x,cy),r,(255,255,255),3,cv2.LINE_AA)
        return out
    return f
S=[
 dict(a=0,bg=C,els=[H0(0,'EMAS & SIMPANAN','EDISI GAJI'),T('AMBOI!',0.1,358,'ital',72,'#C9A24A'),
   T('GAJI',1.0,478,'big',140),T('RM10,000',1.4,650,'gold',190),T('DI KL PUN ADA ORANG TANYA,',2.2,795,'big',62),
   Pose('16',0,1010,height=1030,x=450),T('CUKUP KE TAK?',3.8,910,'chip',96,rot=-2)],wm=975,wmx=560),
 dict(a=4.8,bg=Clip('mx/23075.mp4',1.0,0.5),els=[T('DENGAR SAMPAI HABIS,',4.9,420,'big',86),T('sebab ada',6.0,530,'ital',70),
   T('SATU NOMBOR',6.5,1060,'gold',170),T('YANG RAMAI TERLEPAS PANDANG.',7.3,1220,'chip',70,('#F4F1EA',INK))]),
 dict(a=9.0,bg=P,els=[H0(9.0,'SUMBER BERITA','KOSMO',False),T('KOSMO PETIK PANDUAN',9.1,400,'big',92,INK),
   Card(K,9.25,730,w=730,rot=-2,outline=(0.0,0.585,0.93,0.86),label='kosmo.com.my · 28 Disember 2026'),
   T('BELANJAWANKU',10.2,1100,'chip',110,('#7A1418','#FFFFFF')),T('KWSP',11.0,1245,'big',120,INK)],),
 dict(a=12.3,bg=Clip('mx/1606.mp4',2.5,0.45),els=[T('PASANGAN DENGAN',12.4,430,'big',96),T('DUA ANAK',13.0,570,'gold',190),T('DI LEMBAH KLANG',13.5,720,'chip',86)]),
 dict(a=14.15,bg=N,els=[H0(14.15,'ANGGARAN BELANJA','BELANJAWANKU'),T('dianggarkan belanja',14.2,420,'ital',70,'#FFFFFF'),
   T('RM7,440',15.4,660,'gold',300),T('SEBULAN.',17.8,870,'big',120),
   Card(K,14.4,1120,w=480,rot=3,label='Sumber: Kosmo · KWSP')],wm=1350,fx=glass(16.0,480,660,190)),
 dict(a=18.5,bg=P,els=[H0(18.5,'KATA PAKAR','DIPETIK KOSMO',False),T('Seorang pakar ekonomi',18.6,420,'ital',66,INK),T('pula ingatkan,',19.6,520,'ital',66,INK),
   T('GAJI TINGGI',20.7,690,'big',180,INK),T('TAK JAMIN',21.5,880,'chip',150,('#7A1418','#FFFFFF')),T('KAYA,',22.0,1095,'big',210,INK),
   Card(K,18.7,1300,w=330,rot=-4,x=680)],wm=1340,wmx=100),
 dict(a=22.5,bg=Clip('mx/47007.mp4',0.8,0.5),els=[T('KALAU SEMUA HABIS',22.6,430,'big',92),T('UNTUK KOMITMEN',23.7,560,'gold',130),T('tanpa perancangan.',24.5,1180,'ital',78,'#FFFFFF')]),
 dict(a=25.7,bg=C,els=[H0(25.7,'SOALAN SEBENAR','01'),T('JADI SOALANNYA',25.8,400,'big',92),T('BUKAN BERAPA GAJI',26.7,530,'strike',96,'#BFB6A6'),T('YANG MASUK.',27.6,650,'strike',96,'#BFB6A6'),
   T('BERAPA YANG TINGGAL',29.5,830,'gold',150),T('JADI SIMPANAN.',30.4,975,'chip',96),Pose('13',25.7,1050,height=980,x=470)],wm=1360),
 dict(a=31.3,bg=N,els=[H0(31.3,'PILIHAN SIMPANAN','EMAS FIZIKAL'),T('EMAS FIZIKAL',31.4,420,'gold',150),T('boleh jadi satu tempat simpan,',32.2,540,'ital',52,'#FFFFFF'),
   Card('lib/img18.jpg',31.5,900,w=580,rot=-3)]),
 dict(a=33.7,bg=N,els=[H0(33.7,'MULA KECIL','EMAS FIZIKAL'),Card('lib/img16.jpg',33.7,800,w=540,rot=3),T('SIKIT-SIKIT',33.8,1180,'gold',160),T('pun jalan.',34.5,1310,'ital',72,'#FFFFFF')],wm=340),
 dict(a=35.25,bg=Clip('mx/46984.mp4',1.0,0.5),els=[T('JANGAN TUNGGU',35.3,430,'big',120),T('GAJI NAIK',35.8,590,'gold',190),T('BARU NAK MULA!',36.5,1160,'chip',96)]),
 dict(a=37.3,bg=C,els=[H0(37.3,'LANGKAH SETERUSNYA','KLIK BIO'),T('KLIK BIO,',37.4,440,'gold',200),T('pergi',38.2,570,'ital',70,'#FFFFFF'),
   T('shukriee.com',38.4,670,'chip',86,('#141010','#FFFFFF')),Pose('05',37.3,1000,height=1000),T('DAN SIMPAN EMAS',39.4,785,'big',96),T('BERSAMA SAYA.',40.4,900,'gold',100)],nowm=True),
]
v=Video(S,41.45,'swipe')
if __name__=='__main__': run(v,sys.argv)
