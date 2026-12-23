# 1001-shakl: frontend sinov namunasi

Bu papkada frontendga kerak bo‘ladigan yangi backend API ko‘rinishidagi bitta haqiqiy forma versiyasi bor:

- JSON: [`form-1001-2024.version.json`](form-1001-2024.version.json)
- So‘rov namunasi: [`form-1001-2024.http`](form-1001-2024.http)
- API yo‘li: `GET /core/api/v1/forms/98/versions/270/`

Forma maketi `D:\stat_backend\forms\1001\2024\` JSON fayllaridan olingan. Forma nomi, soha, davr va muddat eski `hisobot` bazasidagi `app_formtype` metadata bilan solishtirildi. JSON esa lokal core servisning `FormVersionOut` response serializeridan olindi; qo‘lda boshqa schema yasalmadi.

## Frontendda ishlatish

`form-1001-2024.version.json` yangi backend qaytaradigan to‘liq forma versiyasi obyektidir. `sections` ichida titul va uchta ma’lumot bo‘limi hamda yakuniy bo‘lim bor. Jadvalni `header`, `body`, `columns` va `rows` maydonlaridan chizing. Katak qiymatlarini saqlash uchun `ReportRowIn` shaklidan foydalaning; form maketini report data deb saqlamang.

Lokal API bazasidagi yozuvlar:

| Qiymat | Namuna |
|---|---|
| Forma kodi | `1001` |
| Forma ID | `98` |
| Versiya ID | `270` |
| Yil | `2024` |
| Soha ID | `14` |
| Davr ID | `17` — yillik |
| Holat | `draft` |

Versiya `draft` bo‘lgani uchun endpoint faqat admin token bilan ochiladi. Frontend hozir form ko‘rinishini JSON fayldan offline chizishi yoki admin access token bilan ko‘rsatilgan GET URL’ni chaqirishi mumkin. Boshqa muhitda ID’lar farq qilsa, test database’dan forma ro‘yxatini o‘qib ID’larni yangilang.

Lokal bazada tashkilot yozuvi yo‘q. Shu sababli bu namuna forma maketini sinashga tayyor; `GET /organizations/{organization_id}/forms/`, report yaratish va saqlash oqimini ishlatish uchun alohida demo tashkilot, a’zo foydalanuvchi va schedule kerak. Ushbu namunaga soxta tashkilot yoki hisobot qatori qo‘shilmadi.

## Manbalar va chegaralar

Namuna eski JSON maketi va forma metadata bilan cheklangan. Eski bazadagi tashkilot nomi, INN, foydalanuvchi yoki hisobot qiymatlari olinmadi. Qoidalar eski `logic.js` dan avtomatik ko‘chirilmagan; response’da `rules_status` va `rules` maydonlari backend bazasidagi joriy holatni ko‘rsatadi.
