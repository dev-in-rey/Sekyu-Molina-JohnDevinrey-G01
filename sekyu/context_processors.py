from django.conf import settings


def database_fallback_status(request):
    return {
        "using_sqlite_fallback": getattr(settings, "USING_SQLITE_FALLBACK", False),
    }
