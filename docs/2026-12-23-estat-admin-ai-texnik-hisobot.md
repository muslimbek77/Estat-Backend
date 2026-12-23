# E-Stat admin paneli va AI dataset

**Texnik hisobot · 23-dekabr 2026**

## Amaliy natija

E-Stat boshqaruv panelida statistik forma tayyorlash uchun vizual konstruktor yaratildi. Bo‘limlar, ustunlar, satrlar va tekshiruv qoidalari bitta oynada sozlanadi. Xodim maketni saqlashdan oldin jadval qanday chiqishini ko‘radi. Mavjud forma versiyalari, ma’lumotnomalar va admin ruxsatlari bilan ishlash davom etadi.

| Bajarilgan ish | Ish jarayoniga ta’siri |
| --- | --- |
| **Konstruktorga tezkor kirish** | Bosh sahifa, chap menyu va forma versiyasidan ochiladi. Versiyalar kod, nom, yil va holat bo‘yicha topiladi. Qoralamalar ro‘yxat boshida turadi. |
| **Jonli jadval** | Satr va ustunlar, katak rejimlari, ko‘p qatorli sarlavhalar va birlashtirilgan kataklar tahrirlanadi. Import qilingan forma maketi ham ochiladi. |
| **Qoidalar muharriri** | Katak tanlash orqali taqqoslash, yig‘indi, majburiylik va bloklash sozlanadi. Murakkab qoidalarni EL JSON orqali kiritish mumkin. |
| **Saqlash nazorati** | E’lon qilingan versiyalar ko‘rish uchun ochiladi. Qoralamadagi o‘zgarishlar bir tranzaksiyada yoziladi. Shu orada ma’lumot o‘zgargan bo‘lsa, ustidan yozish rad etiladi. |
| **Admin interfeysi va so‘rovlari** | Menyudagi havolalar vazifalar bo‘yicha tartiblandi. Tashkilot xodimlari va ularning tarixidagi bog‘liq yozuvlar guruhli yuklanadi. Hisobot ro‘yxati uzun izohni tafsilot sahifasida ochadi. |

**Namoyish.** Konstruktorni oching, 1001-shaklning 2024-yilgi namunasini tanlang, keyin sinov qoralamasida satr, ustun va qoida qo‘shib, ko‘rikdan so‘ng saqlang. API ko‘rinishi [1001-shakl namunasida](frontend-contracts/examples/README.md) berilgan.

## AI uchun dataset tayyorlash

**Ishlaydigan qism.** Offline generator Git indeksiga kiritilgan README va hujjatlardan `project-knowledge.jsonl` hamda `manifest.json` yaratadi. Matn manbasi va bo‘lak tartibi har yozuvga qo‘shiladi. Manifestda manba fayllari, Git reviziyasi, xeshlar va yozuvlar soni saqlanadi. Hujjatlarni qidirish yoki manbali savol-javob tizimiga ulashda shu bilim to‘plamidan foydalanish mumkin.

**Keyingi bosqich.** Statistik tahlil uchun `report_facts` asosida agregat eksport ishlab chiqish taklif qilinadi. Eksportda yil, davr, forma versiyasi, bo‘lim, ko‘rsatkich va birlik saqlanadi. Shaxs va tashkilot identifikatorlari chiqarilmaydi, kichik guruhlar uchun e’lon qilish mezoni kelishiladi. Ushbu nashrda agregat eksport va AI integratsiyasi reja sifatida hujjatlashtirildi.

Generator bazaga ulanmaydi va tashqi AI xizmatiga so‘rov yubormaydi. Ishga tushirish tartibi va chiqish formati [AI dataset qo‘llanmasida](ai-dataset.md) ko‘rsatilgan.

## Tekshiruv va keyingi ishlar

Django admin testlarida ruxsatlar, forma maketi, saqlash reviziyasi va so‘rovlar tekshirildi. Chrome’da sinov bazasida konstruktorni ochish, forma tuzish, saqlash va mobil ko‘rinish tekshirildi. Ishchi muhitdagi tezlik va barcha rollar qatnashadigan topshirish oqimi pilotda o‘lchanadi.

1. **Bir shaklda pilot.** Metodolog forma tayyorlaydi, tashkilot vakili hisobot yuboradi, inspektor qaytarish va qabul qilishni sinaydi. Vaqt, amallar soni va xatolar qayd etiladi.
2. **Qoralama nusxasi va nashr tekshiruvi.** O‘tgan yilgi shakldan nusxa olish, versiyalar farqini ko‘rish va e’lon qilishdan oldin qoidalar havolalarini tekshirish.
3. **Inspektor ish navbati.** Hudud, forma, muddat va holat bo‘yicha hisobot topishni soddalashtirish va navbatdagi kutish vaqtini o‘lchash.
4. **Dataset piloti.** Avval hujjat qidiruvi uchun javob manbasini tekshirish, so‘ng tasdiqlangan statistik ko‘rsatkichlar kesimida alohida eksportni sinash.
