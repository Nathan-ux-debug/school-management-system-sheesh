import logging
import time
from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render

logger = logging.getLogger('school_system.security')


def get_client_ip(request):
    """Extract client IP, respecting X-Forwarded-For only when behind a trusted proxy."""
    if getattr(settings, 'USE_X_FORWARDED_FOR', False):
        xff = request.META.get('HTTP_X_FORWARDED_FOR', '')
        if xff:
            return xff.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', '127.0.0.1')


def _identity_key(request):
    if getattr(request, 'user', None) and request.user.is_authenticated:
        return f'u:{request.user.pk}'
    return f'ip:{get_client_ip(request)}'


def check_rate_limit(bucket, limit, window_seconds):
    """
    Fixed-window atomic counter backed by Django cache.
    Returns (allowed: bool, count: int, remaining: int, retry_after: int).
    """
    window_slot = int(time.time() // window_seconds)
    cache_key = f'rl:{bucket}:{window_slot}'
    retry_after = max(1, window_seconds - int(time.time() % window_seconds))

    added = cache.add(cache_key, 1, timeout=window_seconds + 5)
    if added:
        count = 1
    else:
        try:
            count = cache.incr(cache_key)
        except ValueError:
            cache.set(cache_key, 1, timeout=window_seconds + 5)
            count = 1

    remaining = max(0, limit - count)
    return count <= limit, count, remaining, retry_after


def too_many_requests_response(request, retry_after, limit=None):
    if request.headers.get('Accept', '').startswith('application/json') or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        resp = JsonResponse(
            {'detail': 'Too many requests. Please slow down and try again later.', 'retry_after': retry_after},
            status=429,
        )
    else:
        resp = render(request, '429.html', {'retry_after': retry_after}, status=429)
    resp['Retry-After'] = str(retry_after)
    if limit is not None:
        resp['X-RateLimit-Limit'] = str(limit)
        resp['X-RateLimit-Remaining'] = '0'
    return resp


class RateLimitMiddleware:
    """
    Global and endpoint-specific rate limiting middleware for high-traffic deployments.
    Protects login, registration codes, writes/POSTs, and general page loads.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not getattr(settings, 'RATE_LIMIT_ENABLED', True):
            return self.get_response(request)

        path = request.path
        if path in ('/healthz', '/healthz/'):
            return self.get_response(request)

        static_url = getattr(settings, 'STATIC_URL', '/static/') or '/static/'
        media_url = getattr(settings, 'MEDIA_URL', '/media/') or '/media/'
        if not static_url.startswith('/'):
            static_url = '/' + static_url
        if not media_url.startswith('/'):
            media_url = '/' + media_url
        if path.startswith(static_url) or path.startswith(media_url):
            return self.get_response(request)

        ip = get_client_ip(request)
        actor = _identity_key(request)

        rules = []
        if request.method == 'POST':
            if path == '/accounts/login/':
                rules.append((f'login_ip:{ip}', getattr(settings, 'RL_LOGIN_LIMIT', 10), 300))
            elif path == '/accounts/register/':
                rules.append((f'reg_code:{ip}', getattr(settings, 'RL_REGCODE_LIMIT', 10), 600))
            elif path == '/accounts/register/form/':
                rules.append((f'reg_form:{ip}', getattr(settings, 'RL_REGFORM_LIMIT', 5), 1800))
            rules.append((f'write:{actor}', getattr(settings, 'RL_WRITE_LIMIT', 60), 60))
        else:
            rules.append((f'read:{actor}', getattr(settings, 'RL_READ_LIMIT', 240), 60))

        last_limit = None
        last_remaining = None
        for bucket, limit, window in rules:
            allowed, _, remaining, retry_after = check_rate_limit(bucket, limit, window)
            last_limit, last_remaining = limit, remaining
            if not allowed:
                logger.warning('Rate limit exceeded: bucket=%s path=%s ip=%s', bucket, path, ip)
                return too_many_requests_response(request, retry_after, limit=limit)

        response = self.get_response(request)
        if last_limit is not None and isinstance(response, HttpResponse):
            response['X-RateLimit-Limit'] = str(last_limit)
            response['X-RateLimit-Remaining'] = str(last_remaining)
        return response
