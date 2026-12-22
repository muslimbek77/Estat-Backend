# estat-protos

E-Stat mikroservislari orasidagi barcha gRPC kontraktlari (`.proto`) shu yerda. Har bir servis o'z kodini
shu fayllardan generatsiya qiladi, shuning uchun server va mijozda kontrakt farq qilib qolmaydi.

| Fayl                                         | Server                  | Mijozlar                      |
|----------------------------------------------|-------------------------|-------------------------------|
| `estat_protos/auth/v1/users.proto`           | estat-auth              | core, inspector, admin        |
| `estat_protos/inspector/v1/inspector.proto`  | estat-inspector-service | core                          |

Python modul yo'li papka yo'li bilan bir xil: `from estat_protos.auth.v1 import users_pb2, users_pb2_grpc`.

Bu repo mustaqil runtime yoki Docker servisi emas. Bu yerdagi `.proto` fayllari
server va client image'larini yig'ishda ishlatiladigan kontrakt manbasi; servislar
yonma-yon kataloglarda bo'lishi kerak.

## Servislarda qanday ishlatiladi

Servis repolari Desktop'da shu repo bilan yonma-yon turadi. `docker-compose.yml` dagi
`build.additional_contexts` repo'ni image'ga uzatadi, Dockerfile esa kodni image ichida generatsiya qiladi:

```dockerfile
COPY --from=estat-protos estat_protos /opt/estat-protos/estat_protos
RUN python -m grpc_tools.protoc -I /opt/estat-protos --python_out=/app --grpc_python_out=/app \
    $(find /opt/estat-protos -name '*.proto')
```

Lokal (docker'siz): servis papkasida `inv protoc` (`../estat-protos` dan `app/estat_protos/` ga yozadi,
u papka `.gitignore` da).

## Windows'da o'zgarish kiritish

1. Tegishli `.proto` faylni tahrir qiling.
2. Uni ishlatadigan Python servis repo'siga o'tib, kodni generatsiya qiling. Misol:

   ```powershell
   Set-Location D:\loyihalar\estat-core
   inv protoc
   ```

   Auth uchun `D:\loyihalar\estat-auth`, inspector uchun
   `D:\loyihalar\estat-inspector-service` katalogida shu buyruqni ishlating.
3. Shu contract'ni ishlatadigan server va client image'larini qayta build qilib,
   integration testlarni o'tkazing:

   ```powershell
   docker compose up -d --build app
   ```

4. Auth `users.proto` o'zgarsa, admin repo'dagi
   `app/integrations/auth/protos/users.proto` nusxasini ham yangilang.

Generatsiya qilingan `*_pb2.py` va `*_pb2_grpc.py` fayllarini faqat loyiha qoidasi
talab qilsa commit qiling; hozirgi repo sozlamalarida servis ichidagi generatsiya
katalogi `.gitignore` orqali e'tibordan chetda qoldiriladi.

## Qoidalar

- Maydon raqamini hech qachon qayta ishlatmang. O'chirilgan maydon `reserved` ga yoziladi.
- Mavjud maydon turini o'zgartirmang: yangi raqam bilan yangi maydon qo'shing.
- Mos kelmaydigan o'zgarish kerak bo'lsa yangi versiya paketi (`v2`) ochiladi, eski `v1` mijozlar o'tguncha qoladi.
- O'zgartirgandan keyin serverni ham, mijozlarni ham qayta yig'ing (`docker compose up -d --build`).
- Maydon nomi/type, service yoki RPC o'zgarishi bo'lsa, barcha server/client iste'molchilari
  bilan moslikni tekshiring; `.proto` kompilyatsiyasi yakka o'zi moslikni isbotlamaydi.
