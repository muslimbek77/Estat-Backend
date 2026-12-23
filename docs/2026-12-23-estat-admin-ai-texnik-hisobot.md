# E-Stat admin paneli va AI dataset

**Yakuniy texnik hisobot · 23-dekabr 2026**

## Natija va ish doirasi

Statistik forma tayyorlash jarayoni Django admin ichida bitta vizual konstruktorga jamlandi. Metodolog forma maketini, satr va ustunlarni, katak sozlamalarini hamda tekshiruv qoidalarini yonma-yon ko‘radi. Tayyorlangan qoralama mavjud Core servisining forma versiyasi va EL qoidalari formatida saqlanadi.

| Yo‘nalish | Bajarilgan ish |
| --- | --- |
| **Tuzilma va ko‘rik** | Bo‘lim, satr, ustun va kataklarni tahrirlash. Dinamik satr andozalari, ko‘p qatorli sarlavhalar, birlashtirilgan kataklar va tarjimalarni ko‘rish. Eski tizimdan import qilingan maketlarni ochish. |
| **Qoidalar** | Katak tanlab taqqoslash, yig‘indi, majburiylik va bloklash qoidalarini tuzish. Bo‘lim va yakuniy qoidalarni boshqarish, murakkab shartlar uchun EL JSON tahriri. |
| **Saqlash va ruxsatlar** | Qoralamani bitta tranzaksiyada saqlash. Maketdagi satr va ustun havolalarini tekshirish. E’lon qilingan yoki arxivlangan versiyani ko‘rish rejimida ochish. Boshqa tahrir ustidan yozishni reviziya tekshiruvi bilan rad etish. |
| **Admin interfeysi** | Bosh sahifa, chap menyu, versiyalar ro‘yxati va versiya tafsilotidan konstruktorga kirish. Versiyani kod, nom yoki yil bo‘yicha qidirish, holat bo‘yicha filtrlash. Barcha menyu havolalarini ish vazifalariga qarab tartiblash va ranglarni birlashtirish. |
| **So‘rovlar va navigatsiya** | Tashkilot maydonlarini mantiqiy guruhlarga ajratish. Xodim va tashkilot ma’lumotlarini guruhli yuklash. Bildirishnomalar ro‘yxatini oxirgi 50 ta bilan cheklash. Hisobot ro‘yxatida uzun izohlar, forma bo‘limlari qatorida esa maket JSON yuklanishini qisqartirish. |
| **Integratsiya va hujjatlar** | 1001-shaklning API javobi, so‘rov namunasi, frontend ma’lumotnomasi va offline AI dataset qo‘llanmasini repozitoriyga qo‘shish. |

**Tekshiruv.** 18 ta Django admin testi o‘tdi. Chrome’da kirish, qidiruv, jadval ko‘rigi, qoida tanlash, saqlash va qayta ochish hamda mobil ko‘rinish sinov bazasida tekshirildi. Ishchi muhitdagi javob vaqti va administrator, tashkilot vakili, inspektor rollari qatnashadigan to‘liq topshirish oqimi pilotda baholanadi.

## Skrinshotlar · kirish va versiya tanlash

Skrinshotlar mahalliy sinov panelidan olingan. `TEST` yozuvlari sinov versiyalarini bildiradi.

![Bosh sahifa va konstruktor tugmasi](screenshots/01-admin-home.png)

**1-rasm.** Bosh sahifadagi konstruktor tugmasi, tezkor bo‘limlar va to‘liq chap menyu.

![Versiyani tanlash sahifasi](screenshots/02-constructor-entry.png)

**2-rasm.** Forma kodi, nomi yoki yil bo‘yicha qidirish va holat filtri. Qoralamalar ro‘yxat boshida.

## Skrinshotlar · jadval va qoidalar

![Import qilingan 1001-shakl bo‘limi ko‘rigi](screenshots/03-imported-form-preview.png)

**3-rasm.** 1001-shakldan import qilingan jadval maketi. Ko‘p qatorli sarlavha va qiymat kiritish kataklari ko‘rinadi. [API namunasi](frontend-contracts/examples/README.md)

![Katak tanlash orqali qoida tuzish](screenshots/04-rule-editor.png)

**4-rasm.** Sinov qoralamasida ikkita katak va taqqoslash operatori tanlangan.

## AI dataset · bajarilgan va tekshirilgan

Git indeksidagi loyiha va servis hujjatlari asosida offline bilim to‘plami tayyorlandi. Generator Markdown, HTML va JSON hujjatlarini o‘qiydi, matnni bo‘laklarga ajratadi va har bo‘lakning manbasini saqlaydi. Chiqish fayllari lokal `artifacts/ai-dataset/` papkasida hosil bo‘ladi.

```bash
python scripts/ai_dataset/prepare_knowledge.py
```

| Chiqish | Tekshiruv natijasi |
| --- | --- |
| `project-knowledge.jsonl` | `711a20f` reviziyasida 23 ta manbadan 123 ta JSONL yozuv. Barcha yozuvlar JSON sifatida o‘qildi, identifikatorlar noyob, manba yo‘llari manifestga mos. |
| `manifest.json` | Sxema versiyasi, Git reviziyasi, manba xeshlari va yozuvlar soni tekshirildi. Xuddi shu reviziyada qayta ishga tushirilganda JSONL tarkibi bir xil chiqdi. |

Generator bazaga ulanmaydi va tashqi AI xizmatiga so‘rov yubormaydi. Hujjatlar yangilanganda manba va bo‘lak soni o‘zgarishi mumkin. Chiqish formati va foydalanish tartibi [AI dataset qo‘llanmasida](ai-dataset.md) berilgan.

## Keyingi bosqich

1. **Bitta forma bilan pilot.** Metodolog forma tayyorlaydi, tashkilot vakili yuboradi, inspektor qaytarish va qabul qilishni sinaydi. Vaqt, amallar soni va xatolar qayd etiladi.
2. **Qoralama nusxasi va e’lon oldi tekshiruvi.** O‘tgan yilgi shakldan nusxa olish, versiyalar farqini va yo‘qolgan qoida havolalarini ko‘rsatish.
3. **Inspektor ish navbati.** Hudud, forma, muddat va holat filtrlari bilan hisobot topishni yengillashtirish. Kutish vaqtini o‘lchash.
4. **AI qidiruvi va statistik dataset piloti.** Hujjat savol-javobida manba ko‘rsatishni sinash. `report_facts` asosidagi agregat eksportni alohida ishlab chiqish, identifikatorlar va kichik guruhlarga doir qoidalarni kelishish. Statistik eksport va AI integratsiyasi shu bosqichga rejalashtirilgan.
