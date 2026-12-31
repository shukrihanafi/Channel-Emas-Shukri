import sys
from engine import *
def bgc(acc):
    im=grain(np.zeros((H,W,3),np.float32)+18,4)
    lay=np.zeros((H,W),np.uint8); cv2.ellipse(lay,(W+80,120),(620,620),0,90,210,255,9,cv2.LINE_AA)
    a=(cv2.GaussianBlur(lay,(0,0),10)[...,None]*1.6+lay[...,None]*0.7)/255.0
    a=np.clip(a,0,1); return im*(1-a)+bgr(acc)*a
G=bgc('#F2C14E'); R=bgc('#E23B32'); E=bgc('#2FBF71')
RED='#FF5247'; GOLD='#F2C14E'
S=[
 dict(a=0,bg=R,els=[Burst(0,490,1220,460,'#E23B32',0.35),T('AMBOI,',0.15,350,'ital',96,GOLD),T('KALAU ADA ORANG',1.2,475,'big',96),T('JANJI DUIT KAU',2.0,590,'big',100),
   T('BERGANDA CEPAT,',2.8,730,'ital',92,RED),Pose('09',0,1010,height=1040),T('JANGAN BAYAR DULU.',3.9,900,'chip',90,('#E23B32','#FFFFFF'))],wm=252),
 dict(a=5.1,bg=Clip('mx/1711.mp4',1.0,0.5,0.55),els=[T('TENGOK SAMPAI HABIS,',5.2,400,'big',92),T('sebab ada',6.4,510,'ital',74,'#FFFFFF'),T('TIGA TANDA',7.0,1030,'gold',190),T('YANG KAU PATUT SEMAK.',7.8,1200,'chip',74)]),
 dict(a=9.1,bg=R,els=[T('1',9.2,450,'gold',300),T('SATU',9.2,620,'small',54),T('UNTUNG TINGGI',9.9,730,'big',130),T('YANG DIJAMIN,',10.6,875,'ital',96,RED),T('konon',11.6,1030,'ital',70,'#FFFFFF'),T('TIADA RISIKO.',12.0,1180,'chip',110,('#E23B32','#FFFFFF'))]),
 dict(a=13.0,bg=Clip('mx/8739.mp4',1.0,0.5,0.55),els=[T('2',13.1,430,'gold',260),T('KAU DIDESAK',13.7,640,'big',130),T('BAYAR HARI INI JUGA.',14.4,1180,'chip',84,('#E23B32','#FFFFFF'))]),
 dict(a=16.0,bg=G,els=[T('3',16.1,430,'gold',260),T('EMAS YANG DIJANJI',16.9,620,'big',104),T('TAK PERNAH SAMPAI',17.8,760,'ital',96,RED),T('KE TANGAN KAU.',18.7,920,'chip',104),
   Pose('09',16.0,1010,height=1000)],wm=252),
 dict(a=19.6,bg=Clip('mx/308.mp4',1.0,0.6,0.55),els=[T('CARA PALING SENANG',19.7,400,'big',92),T('nak semak?',20.4,520,'ital',96,GOLD),T('TENGOK SENARAI AMARAN',21.1,1000,'big',80),T('BANK NEGARA',22.2,1130,'chip',104),T('SURUHANJAYA SEKURITI',22.9,1270,'chip',72,('#F4F1EA','#17140F'))],wm=740),
 dict(a=24.15,bg=E,els=[T('SEBELUM KELUARKAN DUIT.',24.2,420,'big',80),T('Simpan emas',25.5,560,'ital',92,GOLD),T('SEPATUTNYA BUAT',26.1,690,'big',96),T('HATI TENANG.',26.9,840,'gold',170),Card('lib/img05.jpg',24.3,1185,w=340,rot=-3)],wm=1335,wmx=60),
 dict(a=27.8,bg=Clip('mx/32874.mp4',0.5,0.5,0.6),els=[T('EMAS FIZIKAL,',27.9,430,'gold',150),T('KAU BOLEH PEGANG SENDIRI,',28.8,570,'big',72),T('TAK PERLU KEJAR',30.1,1040,'big',100),T('JANJI CEPAT KAYA.',30.9,1180,'chip',94,('#E23B32','#FFFFFF'))]),
 dict(a=32.0,bg=G,els=[Burst(32.0,490,1330,470),T('NAK MULA DENGAN',32.1,370,'big',84),T('cara yang jelas?',32.6,480,'ital',84,GOLD),T('KLIK BIO,',33.7,640,'gold',180),T('pergi',34.4,780,'ital',68,'#FFFFFF'),T('shukriee.com',34.7,880,'chip',80,('#141010','#FFFFFF')),Pose('05',32.0,1010,height=1000)],nowm=True),
]
v=Video(S,36.3,'punch')
if __name__=='__main__': run(v,sys.argv)
