// Fixed workers.dev address in front of the local Mental Skills Playground origin (port 8010).
// MSP_ORIGIN is controlled by the deployment/keepalive script, never by incoming requests.
export function originURL(value) {
  const origin = new URL(value);
  if (
    origin.protocol !== 'https:' ||
    origin.username ||
    origin.password ||
    origin.port ||
    origin.pathname !== '/' ||
    origin.search ||
    origin.hash ||
    !/^[a-z0-9-]+\.trycloudflare\.com$/.test(origin.hostname)
  ) {
    throw new Error('Configure an HTTPS Mental Skills Playground tunnel origin');
  }
  return origin;
}

export function gateway(fetchOrigin = fetch) {
  return {
    async fetch(request, env) {
      let origin;
      try {
        origin = originURL(env.MSP_ORIGIN);
      } catch {
        return new Response('Mental Skills Playground tunnel origin has not been configured yet.', {
          status: 503,
          headers: { 'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'no-store' }
        });
      }

      const incoming = new URL(request.url);
      const target = new URL(incoming.pathname + incoming.search, origin);
      target.protocol = origin.protocol;
      target.host = origin.host;

      const headers = new Headers(request.headers);
      headers.delete('host');
      headers.set('x-forwarded-proto', incoming.protocol.slice(0, -1));

      const upstreamRequest = new Request(target, {
        method: request.method,
        headers,
        redirect: 'manual',
        duplex: 'half',
        body: ['GET', 'HEAD'].includes(request.method) ? undefined : request.body
      });

      let response;
      const attempts = ['GET', 'HEAD'].includes(request.method) ? 2 : 1;
      for (let attempt = 0; attempt < attempts; attempt++) {
        try {
          response = await fetchOrigin(upstreamRequest.clone());
        } catch {
          if (attempt + 1 < attempts) continue;
          return unavailable(request);
        }
        if (![502, 503, 504, 530].includes(response.status) || attempt + 1 === attempts) break;
        await response.body?.cancel();
      }

      if ([502, 503, 504, 530].includes(response.status)) return unavailable(request);

      const outgoing = new Headers(response.headers);
      outgoing.set('Cache-Control', 'no-store');
      outgoing.set('X-MSP-Gateway', 'permanent');

      const location = outgoing.get('Location');
      if (location) {
        const redirect = new URL(location, origin);
        if (redirect.origin === origin.origin) {
          outgoing.set('Location', incoming.origin + redirect.pathname + redirect.search + redirect.hash);
        }
      }

      return new Response(response.body, {
        status: response.status,
        statusText: response.statusText,
        headers: outgoing
      });
    }
  };
}

function unavailable(request) {
  const headers = { 'Cache-Control': 'no-store', 'Retry-After': '15', 'X-MSP-Gateway': 'permanent' };
  if (request.method === 'GET' && (request.headers.get('Accept') || '').includes('text/html')) {
    headers['Content-Type'] = 'text/html; charset=utf-8';
    return new Response(
      '<!doctype html><html lang="he" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="15"><title>Mental Skills Playground מתחבר מחדש</title><body style="font:20px system-ui;line-height:1.7;max-width:650px;margin:12vh auto;padding:24px;background:#0d1117;color:#f0f6fc"><h1>Mental Skills Playground מתחבר מחדש</h1><p>החיבור לשרת המקומי (פורט 8010) מתחדש כעת. הדף ינסה להתחבר שוב אוטומטית בעוד 15 שניות.</p><p>הכתובת הקבועה נשארת זהה.</p><a href="" style="color:#58a6ff">נסה שוב עכשיו</a></body></html>',
      { status: 503, headers }
    );
  }
  headers['Content-Type'] = 'application/json; charset=utf-8';
  return new Response(
    JSON.stringify({ error: 'msp_origin_unavailable', message: 'Mental Skills Playground local origin is temporarily unreachable.' }),
    { status: 503, headers }
  );
}

export default gateway();
