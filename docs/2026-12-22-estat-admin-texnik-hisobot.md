# E-Stat boshqaruv panelini takomillashtirish

**Bajarilgan ishlar va kelgusi rejalar · 2026-yil 22-dekabr**

## Qisqa xulosa

E-Stat’da tashkilotlar statistik hisobot topshiradi, inspektorlar esa ularni tekshiradi. Bitta ustun noto‘g‘ri sozlansa yoki tekshiruv qoidasi boshqa bo‘limga qo‘yilsa, xato hisobot topshirish bosqichida bilinishi mumkin. Shu sabab ishni hisobot shaklini tayyorlashga mas’ul xodim ishlatadigan boshqaruv panelidan boshladim.

**Amaliy natija.** Forma bo‘limining tuzilishini bitta jadvalda ko‘rsatish va kataklarni tanlab oddiy qoidalarni tuzish imkoniyatini qo‘shdim. Qoida boshqa forma versiyasiga tegishli bo‘limga yozilmasligi uchun tekshiruv kiritdim. Panelning menyusi, jadvallari va asosiy amallarini bir xil uslubga keltirdim.

## E-Stat’da hisobot qanday o‘tadi?

1. **Administrator tayyorlaydi.** Hisobot shakli, muddati, ustunlari va tekshiruv qoidalarini sozlaydi. Tayyor shakl e’lon qilinadi.
2. **Tashkilot to‘ldiradi va yuboradi.** Masalan, jami qiymat tarkibiy qiymatlarga mos kelishi yoki ma’lum katak to‘ldirilishi kerak. Mavjud server mexanizmi bunday qoidalarni tekshiradi.
3. **Inspektor ko‘rib chiqadi.** Hisobot navbatdan olinadi. Inspektor qabul qiladi yoki izoh bilan qaytaradi. Tashkilot tuzatib, qayta yuborishi mumkin.
4. **Natija saqlanadi.** Muhim amallar tarixga yoziladi, tegishli holatlarda xabar yuboriladi va qabul qilingan ma’lumot tahlilda ishlatiladi.

## Ishning doirasi

Forma tayyorlashdan hisobot qabul qilinishigacha bo‘lgan oqimni ko‘rib chiqdim. Foydalanuvchi va inspektor huquqlari, serverdagi qoidalar, xizmatlarni kuzatish va tasdiqlangan qiymatni tekshirish qanday ishlashini o‘rgandim. O‘zgarishlarni shaklni tayyorlash va nazorat qilish bosqichiga qaratdim.

> **Navbatdagi maqsad.** Bitta namunaviy shaklni tanlab, uni tayyorlashdan qabul qilishgacha bo‘lgan jarayonni administrator, tashkilot vakili va inspektor rollarida tekshirishni rejalashtiryapman.

<!-- pagebreak -->

# Bajargan ishlarim va ularning sababi

| Bajarilgan ish | Nega kerak edi va qanday foyda beradi? |
|---|---|
| **Boshqaruv paneli ko‘rinishi yangilandi.** Menyu, asosiy tugmalar, jadvallar va forma sahifalari uchun bir xil uslub qo‘llandi. Shaklning holati va jadvaldagi katak rejimlari nomi bilan ko‘rsatiladi. | Xodim asosiy amalni tezroq topishi, qaysi katak to‘ldirilishi, qaysi biri avtomatik hisoblanishi yoki faqat o‘qilishini bir qarashda farqlashi mumkin. |
| **Forma bo‘limining jadval ko‘rigi yaratildi.** Satr, ustun, katak rejimi va bo‘limga tegishli amallar bitta sahifada. Katta jadvallarda bir sahifada 50 ta satr beriladi. | Avval tuzilmani tushunish uchun alohida ro‘yxatlar orasida yurish kerak edi. Endi jadvaldan kerakli satr, ustun yoki qoida ro‘yxatiga o‘tish mumkin. |
| **Oddiy qoida muharriri yaratildi.** Ikki katakni taqqoslash, katakni majburiy qilish yoki ikki katak qiymatini qo‘shish mumkin. | Masalan, “jami qiymat birinchi yo‘nalishdan kam bo‘lmasin” sharti uchun xodim ikkita katakni va taqqoslash belgisini tanlaydi. Panel qoidani server tushunadigan formatda tayyorlaydi. |
| **Saqlash va e’lon qilish nazorati aniqlashtirildi.** Qoida o‘ziga tegishli forma versiyasi bilan tekshiriladi. E’lon qilish va arxivlash uchun tahrir huquqi talab qilinadi. | Noto‘g‘ri versiyaga qoida yozishning oldi olinadi. Faqat ko‘rish huquqiga ega xodim shakl holatini o‘zgartira olmaydi. |
| **Katta ro‘yxatlarda ortiqcha yuk kamaytirildi.** Qoida ro‘yxati har yozuvning to‘liq mazmunini yuklamaydi. E’lon qilishda bo‘limda satr va ustun borligi yengilroq usulda tekshiriladi. | Ro‘yxatga uzatiladigan ma’lumot va tekshiruvdagi oraliq ish hajmi kamayadi. Tezlikdagi farq haqiqiy hajmdagi ma’lumot bilan o‘lchanadi. |

## Ko‘rsatish uchun misol

Administrator tahrirdagi bo‘limni ochadi, jadvalda **Jami** va **Birinchi yo‘nalish** satrlarini topadi. **Qoida qo‘shish** orqali ularni tanlab, **Katta yoki teng** shartini belgilaydi. Panel qoida matnini tayyorlaydi va administrator uni ko‘rib saqlaydi. Amaliy sinovda bir to‘g‘ri va bir noto‘g‘ri qiymat yuborilib, serverning javobi taqqoslanadi.

## Hozirgi chegaralar

Vizual muharrir aniq satrlar va asosiy ustunlardagi oddiy qoidalarni qamrab oladi. O‘tgan davr bilan solishtirish, boshqa shakldan qiymat olish, dinamik satrlar va murakkab shartlar uchun texnik tahrir ishlatiladi. Jadval ko‘rigi saqlangan shakl tuzilishini ko‘rsatadi.

<!-- pagebreak -->

# Kelgusi rejalarim

| Tartib | Amal | Natija qanday baholanadi? |
|---|---|---|
| **1. Amaliy sinov** | Bitta shaklni admin panelda tayyorlash, tashkilot bo‘lib yuborish, inspektor bo‘lib qaytarish, tuzatish va qabul qilish. | Har rol o‘z amallarini bajaradi. Xato va ogohlantirish tushunarli chiqadi. Qayta yuborish va qabul qilish tarixda ko‘rinadi. |
| **2. Qoidalarni yagona tartibga keltirish** | Panelda kiritilgan qoidalar va fayldan yuklangan qoidalar uchun bir xil ko‘rik, tekshiruv va o‘zgarish tarixi. Hozir fayldan qayta yuklash panelda kiritilgan qoidalarni almashtirib yuborishi mumkin. | Yuklashdan oldin qo‘shiladigan, o‘zgaradigan va o‘chadigan qoidalar ko‘rsatiladi. Mas’ul xodim farqni ko‘rib tasdiqlaydi. |
| **3. E’lon qilishdan oldingi tekshiruv** | Majburiy bo‘limlar, jadval, qoidalar va ularning manbalarini to‘liq tekshirish. | Xato bo‘lsa, panel muammo qaysi bo‘limda ekanini aytadi. Tayyor shaklni e’lon qilish uchun tushunarli mezon belgilanadi. |
| **4. Ish jarayonini kelishish** | Qaysi tashkilot qaysi shaklni ko‘rishi va hisobot xodim tomonidan ochilishi yoki jadval asosida yaratilishini belgilash. | Bir nechta turdagi tashkilot misolida ko‘rinadigan shakllar va hisobot qachon ochilishi tasdiqlanadi. |
| **5. Kengaytirish va o‘lchash** | Avvalgi yil shaklidan nusxa olish, murakkab qoidalar uchun vizual tahrir va katta jadvallar ishlash tezligini o‘lchash. | Yangi yil shaklini tayyorlash vaqti, amallar soni hamda katta sahifalarning javob vaqti bir xil sharoitda solishtiriladi. Natijaga qarab keyingi optimizatsiya tanlanadi. |

## Tekshiruv holati

Namuna ma’lumotlari bilan jadvalni kompyuter va telefon o‘lchamida tekshirdim. Brauzerda ikki katakni taqqoslash qoidasini tuzib saqladim. Dastur konfiguratsiyasi va hisobotning A4 joylashuvini tekshirdim. Ishchi muhitda to‘liq amaliy sinov keyingi bosqichga kiradi.

## Ishni boshlashdan oldin aniqlashtiradigan masalalar

- Namunaviy hisobot shaklini va sinovda har bir rolni bajaradigan ishtirokchilarni belgilash.
- Tashkilotga shakl biriktirish mezoni va hisobot qachon ochilishini aniqlashtirish.
- Sinov natijasiga qarab qoidalarni yuklash va e’lon oldidan tekshirish ishlarini tartiblash.

**Hisobot uchun asos.** E-Stat hisobot hayot sikli xaritasi, loyiha kodi, Django admin paneli, Core hisobot amallari va forma qoidalari hujjatlari.
