# AI uchun loyiha ma’lumotlarini tayyorlash

Ushbu loyiha AI’dan ikki maqsadda foydalanishga tayyorlanadi:

1. **Loyiha bo‘yicha savol-javob.** README, API shartnomalari va texnik hujjatlarni qidirish yoki RAG tizimiga berish.
2. **Statistik tahlil.** Qabul qilingan hisobotlardagi ko‘rsatkichlarni tekshiriladigan agregat dataset sifatida chiqarish.

## Hozirgi holat

`scripts/ai_dataset/prepare_knowledge.py` Git indeksi orqali asosiy va servis README fayllarini, shuningdek asosiy va servis `docs/` papkalaridagi Markdown, HTML hamda JSON hujjatlarini tanlaydi. Tanlangan fayllarning ishchi nusxasidan offline JSONL corpus tayyorlaydi. `.env` yo‘llari va ramziy havolalar tashlab ketiladi. Private key yoki AWS access key ko‘rinishidagi matn topilgan manba ham tashlab ketiladi.

Root papkadan ishga tushiring:

```bash
python scripts/ai_dataset/prepare_knowledge.py
```

Natija `artifacts/ai-dataset/` ichida hosil bo‘ladi:

- `project-knowledge.jsonl` — AI qidiruvi yoki embedding bosqichiga beriladigan bo‘laklar.
- `manifest.json` — dataset versiyasi, Git revision, manba fayllarining SHA-256 xeshlari va yozuvlar soni.

Har JSONL yozuvida `id`, `schema_version`, `source`, `title`, `chunk_index`, `source_sha256` va `text` maydonlari bor. Chiqish lokal artifact bo‘lib qoladi va `.gitignore` orqali repoga kiritilmaydi. Generator tashqi AI xizmatiga hech qanday so‘rov yubormaydi.

Muayyan commit asosida qayta ishlab chiqish uchun shu commitning toza ishchi nusxasidan generatorni ishlating. Hujjatlarga qo‘shilgan JSON namunalari ham corpusga kiradi, shuning uchun ularda real foydalanuvchi yoki hisobot yozuvlari bo‘lmasligi kerak.

## Hisobot analitikasi uchun mavjud manba

`estat-core` servisida `report_facts` jadvali bor. U faqat inspektor hisobotni qabul qilganda sonli kataklarni yozadi, qayta ochilganda esa tegishli faktlarni olib tashlaydi. Shu jadval AI statistikasi uchun bazaviy manba bo‘la oladi; JSONB `report_rows`ni har savolda qayta ochish shart emas.

Biznes dataset eksporti alohida bosqichda `report_facts`dan agregat qiymatlarni chiqarishi kerak. Unda foydalanuvchi nomi, tashkilot nomi, INN, report ID yoki satr UID bo‘lmaydi. Hudud va faoliyat kesimlari qo‘shilsa, kichik guruhlarni oshkor qilmaslik uchun minimal tashkilotlar soni qoidasini qo‘llash kerak. Datasetga yil, davr, forma versiyasi, bo‘lim, satr kodi, ustun raqami, birlik va agregat qiymatlar uchun aniq schema hamda provenance qo‘shiladi.

## Ma’lumotni ulashdan oldingi talablar

- Hujjat corpusi va biznes analitika datasetini alohida saqlang.
- Har eksportga schema versiyasi, manba revisioni, yaratilgan vaqt va xeshlar yozilsin.
- Tashqi AI xizmatiga uzatishdan oldin dataset egasi, ruxsat darajasi, saqlash muddati va maxfiylik tekshiruvini belgilang.
- AI javobida ishlatilgan dataset revisioni va ko‘rsatkich ta’rifini qaytarish imkonini qoldiring.
- AI hosil qilgan xulosani rasmiy statistik hisobot yoki serverdagi validatsiya o‘rniga ishlatmang.
