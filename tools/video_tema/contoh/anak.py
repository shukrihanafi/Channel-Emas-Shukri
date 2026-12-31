import sys
from engine import *
B=bg_red()
def L(t,at,y,size=96,rot=-1.5): return T(t,at,y,'label',size,None,rot)
def P(t,at,y,size=58,rot=2): return T(t,at,y,'tape',size,None,rot)
def N(t,at,y,size=76,rot=-3,x=CX): return T(t,at,y,'note',size,None,rot,MAXW,x)
def W_(t,at,y,size=64,rot=-2): return T(t,at,y,'small',size,'#FFFFFF',rot)
S=[
 dict(a=0,bg=B,els=[W_('AMBOI,',0.3,330),L('MAINAN YANG KAU BELI',1.3,450,88),P('UNTUK ANAK TAHUN LEPAS,',2.2,575,60),L('SEKARANG DI MANA?',3.5,720,104,2),Pose('07',0,930,height=1100,x=470)],wm=825,wmx=560),
 dict(a=4.55,bg=Clip('mx/42167.mp4',0.5,0.5,0.45),els=[P('TENGOK SAMPAI HABIS,',4.7,400,70,-2),L('ADA SATU HADIAH',5.8,1000,100),N('yang dia boleh simpan',6.7,1145,62,2),L('SAMPAI DEWASA.',7.8,1300,96,-2)],wm=640),
 dict(a=8.9,bg=B,els=[L('EMAS!',9.1,440,200,-2),P('MASA HARI JADI,',9.8,640,66),N('atau bila ada duit lebih,',10.9,790,62,-3),Card('lib/img14.jpg',9.2,1110,w=420,rot=4)],wm=940,wmx=60),
 dict(a=12.15,bg=Clip('mx/36923.mp4',0.5,0.5,0.4),els=[L('SIMPAN SEDIKIT',12.3,400,104),N('untuk dia,',13.1,540,76,3),P('IKUT KEMAMPUAN.',13.9,1220,66,-2)]),
 dict(a=14.9,bg=Clip('mx/33729.mp4',0.5,0.5,0.4),els=[P('SATU HARI NANTI,',15.0,390,72,-2),L('KAU SERAHKAN',16.3,520,110),N('dan cakap,',17.1,1230,80,3)]),
 dict(a=17.9,bg=B,els=[N('“ini mak ayah kumpul',18.0,420,78,-2),N('masa kau kecil dulu.”',19.3,590,78,2),Card('lib/img16.jpg',18.1,1000,w=520,rot=-4)],wm=1335),
 dict(a=21.1,bg=Clip('mx/10470.mp4',0.5,0.55,0.35),els=[L('BAYANGKAN',21.2,420,140,-2),L('MUKA DIA.',21.8,1240,140,2)]),
 dict(a=22.6,bg=B,els=[L('TAK PERLU',22.7,400,110),P('TUNGGU KAYA.',23.1,545,84),N('ini simpanan keluarga,',24.1,720,66,-2),P('BUKAN UNTUK BERJUDI',25.6,880,62,2),P('DENGAN HARGA.',26.8,985,62,-2),Pose('17',22.6,1100,height=900)],wm=1300,wmx=60),
 dict(a=27.6,bg=B,els=[L('MULA UNTUK SI KECIL',27.7,380,86),P('HARI NI!',28.8,500,80),L('KLIK BIO,',29.4,660,160,-2),N('pergi shukriee.com',30.2,810,66,2),P('DAN SIMPAN EMAS',31.5,940,62,-2),P('BERSAMA SAYA.',32.4,1045,62),Pose('05',27.6,1140,height=900)],nowm=True),
]
v=Video(S,33.7,'swipe')
if __name__=='__main__': run(v,sys.argv)
