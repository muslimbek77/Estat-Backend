__all__ = (
    'etag_response',
)

import hashlib

from fastapi import Request, Response, status


def _matches(request: Request, etag: str) -> bool:
    header = request.headers.get('if-none-match')
    if not header:
        return False
    if header.strip() == '*':
        return True
    # Gateway (nginx gzip) ETag'ni W/"..." ga aylantiradi
    return etag in {value.strip().removeprefix('W/') for value in header.split(',')}


def etag_response(request: Request, body: bytes) -> Response:
    """
    Tayyor JSON tanani ETag bilan qaytaradi. `If-None-Match` mos kelsa - bo'sh 304.

    private: javob token bilan olinadi; no-cache: har safar ETag bilan tekshiriladi (ma'lumot admin'da tuzatilsa
    ham frontend eski nusxada qolib ketmaydi), lekin o'zgarmagan bo'lsa tana qayta yuklanmaydi.
    """
    etag = f'"{hashlib.sha256(body).hexdigest()[:32]}"'
    headers = {'ETag': etag, 'Cache-Control': 'private, no-cache'}
    if _matches(request, etag):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    return Response(content=body, media_type='application/json', headers=headers)
