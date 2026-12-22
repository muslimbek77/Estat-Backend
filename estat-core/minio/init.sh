#!/bin/sh
# MinIO'ni bir marta sozlaydi: bucket, versiyalash va ilova uchun cheklangan foydalanuvchi.
# Ilova root login bilan emas, faqat o'z bucket'iga ruxsati bor MINIO_ACCESS_KEY bilan ishlaydi.
set -e

mc alias set local http://minio:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null

mc mb --ignore-existing "local/$MINIO_BUCKET"
# Tasodifan o'chirilgan yoki ustidan yozilgan fayllarni tiklash uchun
mc version enable "local/$MINIO_BUCKET"
# Tugallanmagan multipart yuklashlar va eski versiyalar 30 kundan keyin tozalanadi
if ! mc ilm rule ls "local/$MINIO_BUCKET" >/dev/null 2>&1; then
    mc ilm rule add --noncurrent-expire-days 30 --expire-delete-marker "local/$MINIO_BUCKET"
fi

cat > /tmp/estat-app-policy.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["s3:GetBucketLocation", "s3:ListBucket"],
      "Resource": ["arn:aws:s3:::$MINIO_BUCKET"]
    },
    {
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject",
                 "s3:AbortMultipartUpload", "s3:ListMultipartUploadParts"],
      "Resource": ["arn:aws:s3:::$MINIO_BUCKET/*"]
    }
  ]
}
EOF

mc admin policy create local estat-app /tmp/estat-app-policy.json
mc admin user add local "$MINIO_ACCESS_KEY" "$MINIO_SECRET_KEY"
mc admin policy attach local estat-app --user "$MINIO_ACCESS_KEY" 2>/dev/null || true

echo "MinIO tayyor: bucket=$MINIO_BUCKET, user=$MINIO_ACCESS_KEY"
