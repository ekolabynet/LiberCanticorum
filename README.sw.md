<p align="center"><img src="program/ikony/liber_canticorum_128.png" width="128" alt="Liber Canticorum"></p>

# Liber Canticorum 0.65.6
*Kitabu cha nyimbo cha liturujia cha bure kwa wanamuziki, kwaya na jumuiya za Kanisa*

🌐 [Polski](README.md) · [English](README.en.md) · [Français](README.fr.md) · [Español](README.es.md) · **Kiswahili**

*Liber canticorum* kwa Kilatini maana yake “kitabu cha nyimbo”. *Liber* ni “kitabu” na pia ni mwangwi wa *libre* –
huru, kama programu huria. Ikoni ni herufi nyekundu **C** kutoka ukurasa wa kwanza wa **Kitabu cha Nyimbo cha
Staniątki A** (1586), kinachohifadhiwa na Watawa Wabenediktini wa Staniątki (Poland).

Programu ya kuandaa na kuonyesha maneno ya nyimbo kwenye projekta au skrini kanisani, pamoja na nota, kicheza
sauti za kwaya, kihariri cha melodia, akodi za gitaa, rimoti kwenye simu na kitabu cha nyimbo kinachofanya kazi bila
intaneti. Inafanya kazi kwenye Windows, macOS na Linux. **Inaanza na hifadhidata tupu: maneno, nota na rekodi
unaziandika au kuzileta mwenyewe** – kifurushi cha programu hakina wimbo wowote.

## Kiswahili – lugha kamili

Kiolesura chote cha programu kimetafsiriwa kwa Kiswahili: menyu, madirisha, ujumbe, **kitabu cha nyimbo nje ya
mtandao** (simu, kishikwambi) na **rimoti ya simu** (pamoja na mwonekano wa mwanamuziki). Chagua lugha kwa kitufe
**🌐** kwenye skrini ya Mwanzo au **Mipangilio → 🌐 Lugha / Language** (hubadilika baada ya kuanzisha upya; kwa
chaguo-msingi lugha ya mfumo – kompyuta yenye Kiswahili huanza kwa Kiswahili).

**Masomo ya siku kwa Kiswahili:** kitufe “📖 Liturujia ya siku na mapendekezo…” hupakua masomo ya Misa ya siku kutoka
Vatican News kwa Kiswahili (“Neno la siku”) na kutafuta kwenye hifadhidata nyimbo zinazoendana nayo.

Tafsiri imefanywa kwa uangalifu, lakini **tunaomba msaada wa mzungumzaji asilia** kukagua istilahi za liturujia
(sehemu za Misa, vipindi vya liturujia) na za muziki. Faili ni `program/i18n/sw.json`: jozi “maandishi ya Kipolandi” →
“tafsiri”. Mapendekezo: [ripoti hitilafu au wazo](https://github.com/ekolabynet/LiberCanticorum/issues).

**Mpya katika 0.44 – kichupo “Mazoezi”: sauti kutoka kwenye nota, rangi ya sauti na usahihi, kurekodi.** Kichupo
kipya kama Combo: orodha ya nyimbo, nota (zenye **kiashiria** kinachofuata muziki) au maneno pamoja na akodi, na pembeni
**kichezaji cha sauti** kwa faili za MuseScore, MusicXML au MIDI: **kichanganyaji** (washa/zima, kiwango, solo kwa kila
sauti; mipangilio tayari: *sauti zote*, *melodia*, *sauti yangu juu ya upatanisho*, *upatanisho bila sauti yangu*, *sauti
yangu tu*, na yako mwenyewe), **kasi**, **kubadilisha ufunguo**, **kwaya safi ya “aa”/“uu”** iliyojengwa ndani (bila
SoundFont), **metronomu** yenye mizani na kuhesabu kabla ya kuingia, na **kipande A–B** kinachorudiwa. **🎤 Kipaza
sauti** huonyesha **spektra ya sauti** moja kwa moja: nota lengwa na harmoniki zake (mistari ya kijani), sauti yako
(nukta), fomanti F1/F2 na vokali, fomanti ya mwimbaji, rangi ya sauti na vibrato. **⏺ Rekodi** – imba pamoja na
uchezaji, kisha upate **tathmini ya usahihi wa sauti**; hifadhi kama WAV au ongeza kwenye nyenzo za wimbo. Rekodi
haziondoki kwenye kompyuta. Kufuatilia uchezaji na maneno kwenye Combo sasa ni **kipengele cha majaribio** (Mipangilio
→ “🧪 Vipengele vya majaribio”), kimezimwa kwa chaguo-msingi.

## Inachoweza kufanya

- **Maneno** – kusoma kwa herufi kubwa, kutafuta kwa kichwa na maneno, akodi kwa bofyo moja.
- **Slaidi na onyesho** – chagua wimbo na uuonyeshe kwenye projekta kwa kitufe kimoja; vitufe vya mishale, padi ya
  kugusa na kibofyo cha mawasilisho hufanya kazi kila mahali kwenye programu. Vichwa vya sehemu `[Kiitikio – wote]`
  huonekana kwa herufi ndogo juu ya maneno.
- **Nota** – tazama na usikilize nota (MuseScore, MusicXML, MIDI, PDF), kicheza sauti kwa kila sauti ya kwaya
  (Soprano, Alto, Tenori, Besi), kihariri cha melodia, utambuzi wa nota kutoka skani (Audiveris).
- **Mazoezi** – kila sauti ya kwaya peke yake kutoka kwenye nota: kichanganyaji, kasi, metronomu, kwaya ya “aa”,
  spektra ya sauti yako na usahihi kutoka kipaza sauti, kurekodi kipande.
- **Ratiba ya Misa** – sehemu za Misa pamoja na nyimbo, liturujia ya siku, mpango kwa wanamuziki, onyesho la ratiba nzima.
- **Rimoti ya simu / kishikwambi** kupitia Wi-Fi (kwa PIN, bila intaneti): kubadilisha slaidi, na **mwonekano wa
  mwanamuziki** – kishikwambi huonyesha maneno, akodi au nota, projekta huonyesha slaidi.
- **Kitabu cha nyimbo nje ya mtandao** – faili moja ya HTML kwa simu: maneno, slaidi, akodi zenye kubadilisha ufunguo, nota.
- **Kuhamisha nyenzo za kujifunza** – kitabu cha nyimbo PDF, rekodi za MP3 kwa kila sauti, toleo kwa waimbaji vipofu.
- **Kuleta** – PDF, DOCX, TXT, PowerPoint/Impress, nota za MuseScore (maneno chini ya nota), kurasa za mtandao.
- **📦 Kifurushi cha nyimbo (.lcpak)** – hamisha nyimbo ulizochagua pamoja na nyenzo zote (maneno, akodi, nota,
  rekodi, matoleo) kwenda kwenye kompyuta nyingine yenye Liber Canticorum: Faili → “📦 Hamisha nyimbo kwenye
  kifurushi…”, na kwenye kompyuta nyingine Faili → “📦 Leta kifurushi cha nyimbo…” (au buruta faili kwenye dirisha).

## Usakinishaji

Fungua `LiberCanticorum_0.65.6.zip` kisha endesha:
- Windows: `Liber Canticorum.bat` (Python kutoka python.org inahitajika, ukichagua “Add python.exe to PATH”),
- Linux: `Liber Canticorum.desktop` au `program/start.sh` (Debian/Ubuntu huenda zikahitaji `sudo apt install python3-venv libportaudio2`),
- macOS: `Liber Canticorum.command`.

Kuanza kwa mara ya kwanza, programu huandaa mazingira yenye maktaba (dakika chache, inahitaji intaneti). Hiari:
MuseScore (hakikisho na ubadilishaji wa nota), Audiveris (utambuzi wa nota), SoundFont kwa sauti bora.

## Hakimiliki ya nyimbo

Maneno, melodia na mipangilio ya nyimbo nyingi za kanisa zinalindwa na hakimiliki. Tafadhali heshimu kazi ya
watunzi na wachapishaji: taja chanzo, usichapishe mtandaoni maneno na nota za wengine bila ruhusa, na tumia vyanzo
vizuri (vitabu rasmi vya nyimbo vya jimbo au baraza la maaskofu). Ndani ya programu: Msaada → “© Hakimiliki ya nyimbo…”.

## Leseni

Programu huria: **GNU GPL toleo la 3 au la baadaye**. Picha za mandharinyuma: CC0. Ikoni: Font Awesome Free (CC BY 4.0).
