import { defineMiddleware } from 'astro:middleware';

export const onRequest = defineMiddleware(async (context, next) => {
  const response = await next();
  const base = import.meta.env.BASE_URL.replace(/\/$/, '');

  if (!base) return response;

  // Пропускаем бинарные файлы и скрипты Vite, обрабатываем только страницы
  const pathname = context.url.pathname;
  if (pathname.match(/\.(js|css|png|jpg|jpeg|svg|ico|json|woff2?)$/i)) {
    return response;
  }

  const body = await response.text();
  if (!body.includes('<html') && !body.includes('<!doctype html')) {
    return new Response(body, {
      status: response.status,
      headers: response.headers,
    });
  }

  const updatedHtml = body.replace(
    /(href|src)=["']\/(?!\/|pf1e-srd-ru3(?:\/|["']|$))([^"']*)["']/gi,
    `$1="${base}/$2"`
  );

  const headers = new Headers(response.headers);
  headers.delete('content-length');

  return new Response(updatedHtml, {
    status: response.status,
    headers,
  });
});
