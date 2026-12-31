import sys
from engine import *
A=bg_dred(); B=bg_coal()
def Y(t,at,y,size=150,rot=-5,x=CX,c=None,maxw=MAXW): return T(t,at,y,'yell',size,c,rot,maxw,x)
def w(t,at,y,size=46,x=CX): return T(t,at,y,'small',size,'#FFFFFF',-5,MAXW,x)
RED='#FF6054'
S=[
 dict(a=0,bg=A,els=[w('AMBOI,',0.2,335,56,300),Y('KAU TUNGGU',0.9,450,130),Y('HARGA EMAS',1.4,590,160),Y('TURUN',1.9,750,200,-5,CX,'#FFFFFF'),Pose('13',0,1030,height=1000,x=440),Y('DAH BERAPA LAMA?',2.2,910,96)],wm=1000,wmx=570),
 dict(a=3.2,bg=A,els=[w('jawab',3.3,330,60),Y('JUJUR',3.3,490,300,-6,CX,'#F2C14E'),Y('TENGOK SAMPAI HABIS,',4.5,700,84),Y('MUNGKIN KAU TERSENTAP.',5.6,800,68,-5,CX,'#FFFFFF'),Pose('04',3.2,920,height=1100,x=450)],wm=900,wmx=580),
 dict(a=7.45,bg=Clip('mx/12837.mp4',1.0,0.45,0.55),els=[Y('HARGA NAIK,',7.6,420,130),Y('KAU KATA MAHAL.',8.5,560,100,-5,CX,'#FFFFFF'),Y('HARGA TURUN,',9.6,1030,130),w('kau kata',10.4,1140,56),Y('TUNGGU TURUN LAGI.',10.9,1250,88,-5,CX,RED)],wm=730),
 dict(a=12.1,bg=Clip('mx/39822.mp4',0.5,0.5,0.55),els=[w('akhirnya,',12.2,330,64),Y('SATU GRAM',13.0,470,190),Y('PUN TAK ADA.',13.7,660,160,-5,CX,RED)],wm=1335),
 dict(a=14.5,bg=B,els=[Y('TIADA SIAPA TAHU',14.6,410,96),Y('HARGA ESOK,',15.4,560,170,-5,CX,'#FFFFFF'),w('saya pun tak tahu.',16.2,700,58),Pose('16',14.5,880,height=1100,x=440)],wm=790,wmx=560),
 dict(a=17.3,bg=A,els=[w('tapi ada cara',17.4,350,64),Y('TAK PERLU MENEKA.',18.5,480,100),Y('BELI SIKIT',19.8,660,170,-5,CX,'#FFFFFF'),Y('SETIAP BULAN,',20.3,820,130),Card('lib/img14.jpg',19.6,1085,w=340,rot=4),Y('IKUT KEMAMPUAN.',21.1,1340,70,-3)],wm=245),
 dict(a=22.2,bg=B,els=[w('harga tinggi,',22.3,330,58),Y('DAPAT KURANG.',23.0,450,110,-5,CX,'#FFFFFF'),Card('lib/carta.jpg',22.25,780,w=720,rot=-2),w('harga rendah,',23.9,1090,58),Y('DAPAT LEBIH.',24.7,1220,130)],wm=1335),
 dict(a=25.6,bg=Clip('mx/21835.mp4',1.0,0.55,0.55),els=[Y('YANG PALING SENANG',25.7,400,90),Y('TERLEPAS,',26.6,540,160,-5,CX,RED),w('orang yang asyik',27.4,1110,60),Y('MENUNGGU.',28.4,1240,150)],wm=700),
 dict(a=29.1,bg=B,els=[w('ingat,',29.2,340,64),Y('INI SIMPANAN,',29.8,490,140),Y('BUKAN SPEKULASI.',30.8,640,106,-5,CX,RED),Card('lib/img05.jpg',29.3,1020,w=520,rot=-4)],wm=1335),
 dict(a=32.1,bg=A,els=[Y('JOM MULA BULAN NI!',32.2,370,92),Y('KLIK BIO,',33.3,520,180,-5,CX,'#FFFFFF'),w('pergi',34.1,645,54),T('shukriee.com',34.4,735,'chip',76,('#141010','#FFFFFF')),Y('DAN SIMPAN EMAS',35.3,860,96),Y('BERSAMA SAYA.',36.2,970,90),Pose('17',32.1,1060,height=960)],nowm=True),
]
v=Video(S,37.45,'flash')
if __name__=='__main__': run(v,sys.argv)
