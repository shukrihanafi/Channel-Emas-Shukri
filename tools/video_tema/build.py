import sys,subprocess,glob,json,numpy as np,wave,os,shutil,importlib
name,mood,seed,thumb=sys.argv[1],sys.argv[2],sys.argv[3],f'thumb_{sys.argv[1]}.png'
S=glob.glob('/root/.claude/skills/synced/*/muzik-latar-shukri/scripts')[0]
def sh(c): subprocess.run(c,shell=True,check=True,stdout=subprocess.DEVNULL if 'ffmpeg' in c else None)
import engine
m=importlib.import_module(name); v=m.v
card=v.card_at; end=v.end; n=int(round(end*30)); half=n//2
ps=[subprocess.Popen(['python3',f'{name}.py','part',str(a),str(b),f'{name}_{k}.mp4']) for k,(a,b) in enumerate([(0,half),(half,n)])]
for p in ps: assert p.wait()==0
sr=44100; sfx=np.zeros(int(sr*end)+sr)
rng=np.random.default_rng(int(seed))
def put(t,x):
    i=max(int(t*sr),0); sfx[i:i+len(x)]+=x[:len(sfx)-i]
def whoosh():
    d=int(.28*sr); x=rng.normal(0,1,d); x=np.convolve(x,np.ones(14)/14,'same'); return x*np.sin(np.linspace(0,np.pi,d))**2*0.22
def pop():
    d=int(.09*sr); tt=np.arange(d)/sr; f=1000-580*tt/.09; return np.sin(2*np.pi*np.cumsum(f)/sr)*np.exp(-tt*42)*0.09
for i,sc in enumerate(v.sc):
    if i: put(sc['a']-0.08,whoosh())
    last=-9
    for e in sc['els']:
        if e['fx']!='slide' and e['at']-last>0.35 and e['at']>sc['a']+0.25: put(e['at']-0.02,pop()); last=e['at']
w=wave.open('sfx.wav','wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((np.clip(sfx,-1,1)*32767).astype(np.int16).tobytes()); w.close()
sh(f'ffmpeg -v error -y -i {name}.mp3 -i sfx.wav -filter_complex "[0:a]highpass=f=70,acompressor=threshold=-20dB:ratio=2.5:attack=5:release=90:makeup=2,loudnorm=I=-16:TP=-1.5:LRA=8,aresample=44100,apad[a];[1:a]aresample=44100[b];[a][b]amix=inputs=2:normalize=0:duration=longest,alimiter=limit=0.89,atrim=0:{end}" -ac 2 base.wav')
sh(f'python3 {S}/music.py {mood} {end+3:.1f} bgm.wav 0 {seed}')
sh(f'python3 {S}/ding.py ding.wav')
final=end+0.1
sh(f'python3 {S}/mix_music.py base.wav bgm.wav ding.wav {card+0.1:.2f} mix.wav 0.1 {final:.2f}')
sh(f'ffmpeg -v error -y -loop 1 -framerate 30 -i {thumb} -frames:v 3 -c:v libx264 -preset veryfast -crf 16 -pix_fmt yuv420p {name}_th.mp4')
open('list.txt','w').write(''.join(f"file '{name}_{k}.mp4'\n" for k in ['th',0,1]))
sh(f'ffmpeg -v error -y -f concat -safe 0 -i list.txt -c copy {name}_body.mp4')
br=int(19.0*8192/final-175); br=min(br,3600)
os.makedirs('out',exist_ok=True)
sh(f'ffmpeg -v error -y -i {name}_body.mp4 -c:v libx264 -preset medium -b:v {br}k -pass 1 -passlogfile p_{name} -an -f null /dev/null')
sh(f'ffmpeg -v error -y -i {name}_body.mp4 -i mix.wav -map 0:v -map 1:a -c:v libx264 -preset medium -b:v {br}k -pass 2 -passlogfile p_{name} -pix_fmt yuv420p -c:a aac -b:a 160k -movflags +faststart -t {final:.2f} out/{name}.mp4')
sh(f'ls -l out/{name}.mp4; ffmpeg -v error -y -i out/{name}.mp4 -vf "fps=1/2.2,scale=270:480,tile=7x3" -frames:v 1 {name}_sheet.jpg')
