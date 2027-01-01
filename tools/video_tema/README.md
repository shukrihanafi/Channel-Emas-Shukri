# Video tema minggu (VO auto)

Alat untuk tugas berjadual "Video tema minggu". Salin folder ini ke folder kerja sebelum guna.

## Susunan folder kerja
- engine.py, build.py, thumbf.py (dari sini)
- f/anton.woff2, f/arch.woff2, f/dafoe.woff2 (npm: @fontsource/anton, @fontsource/archivo-black, @fontsource/mr-dafoe; fail *-latin-400-normal.woff2)
- lib/cutNN.png: cutout pose sebenar (Drive broll-library, ISNet, ikut skill thumbnail-aksi-shukri)
- lib/card.png: kad penutup orang-shukri-img-04.png (Drive)
- mx/<id>.mp4: klip Mixkit 720p; lib/*.jpg: gambar library
- <nama>.py (susun atur, contoh dalam contoh/), <nama>.mp3 (VO), thumb_<nama>.png

## Langkah
1. `python3 <nama>.py test 3,8,12 t.jpg` semak frame (teks tidak bertindih, watermark tidak kena teks/muka).
2. `thumbf.make('BARIS 1','BARIS 2','09',0.9,'<nama>')` dari folder kerja.
3. `python3 build.py <nama> <mood muzik> <seed>` hasil di out/<nama>.mp4 (<= 20 MB).
4. Semak <nama>_sheet.jpg, hantar ikut skill hantar-video-dm dengan "tema": true.

Contoh susun atur hanya rujukan cara guna engine; setiap video baharu guna susun atur dan style baharu ikut skill.

## Video isu semasa / berita
Tambah "ulang": false dalam job.json untuk video berita atau isu semasa, supaya bot tidak mengulangnya kemudian (Shukri 1/1). Sama untuk video gaji atau musim perayaan.

## Berita dunia (Shukri 1/1)
Video isu semasa ambil juga berita DUNIA tentang emas (contoh: bank pusat China dan negara lain beli emas, rizab emas dunia), bukan berita Malaysia sahaja. Tujuan: kesedaran dan rasa jangan terlepas, supaya orang mula simpan emas.
- Angka dan tarikh daripada sumber sah (World Gold Council, Reuters, bank pusat), dengan keratan sumber. Guna data paling baru.
- FOMO berdasarkan fakta sahaja. Jangan ramal harga, jangan janji untung, jangan beri nasihat pelaburan.
- Buat gambar sendiri; jangan salin grafik atau logo laman lain.

## Skrip rakam muka (Shukri 1/1)
Setiap minggu, selain 5 video, hantar SATU skrip untuk Shukri rakam sendiri (video muka). Tentang simpan emas, ada "wow": cerita atau soalan yang buat orang tengok habis. Tema lain daripada 5 video dan skrip minggu lepas. Workflow masukkan skrip ke apps teleprompter (kategori "Ikut Tema Laporan", data/skrip_mingguan.json), kemudian hantar peringatan pendek ke BOT SHUKRI dan pin (Shukri 1/1). Tema ikut laporan (Shukri 1/1): ambil daripada tema dalam laporan (laporan_state.json "rancangan"/"tema_berat"). Gaji boleh jika ada dalam laporan, hanya 25 hingga 7 hari bulan, dan bukan dua minggu berturut-turut. WAJIB skrip baharu: cerita dan sudutnya belum pernah jadi video (cari dalam data/state.json, laporan_state.json, skrip_minggu.json) dan lain daripada 5 video minggu itu (Shukri 1/1).
- Ikut skill skrip-shukri; panjang 50-90 saat; mula "Amboi"; tutup klik bio shukriee.com. Tiada janji untung, ramal harga atau angka tanpa sumber.
- Jangan buat video atau VO untuk skrip ini.
- Shukri 2/1: SATU skrip sahaja seminggu. Pilih yang terbaik minggu itu: isu viral/berita (disahkan, WAJIB baris SAMPAI), evergreen, atau uji; jangan asyik satu jenis. Video daripada skrip ini diberi slot depan oleh bot. Skrip yang lewat tarikh SAMPAI dipadam daripada senarai.
- Hantar: cabang baharu skrip/<nama-unik> daripada main, fail outbox/skrip.txt SAHAJA (baris pertama "TAJUK: <tajuk pendek>"; jika skrip isu semasa/harga, baris kedua WAJIB "SAMPAI: YYYY-MM-DD" (tarikh akhir masih relevan); jika tema gaji/bonus, baris "GAJI: ya"; kemudian skrip), tanpa tag emosi (Shukri 1/1: dia baca sendiri; jangan buat skrip_tag.txt), push cabang itu sahaja. Jangan edit repo shukriee-landing; apps baca sendiri.
