import json
import os
import threading
from flask import request, has_request_context

_thread_local = threading.local()

_locales_dir = os.path.join(os.path.dirname(__file__), '..', '..', '..', 'locales')

# English is the default and the fallback for any unknown or unsupported locale.
DEFAULT_LOCALE = 'en'
DEFAULT_LANGUAGE_INSTRUCTION = 'Please respond in English.'

# Locales that are no longer served; requests for them fall back to English.
_UNSUPPORTED_LOCALES = {'zh'}

# Load language registry
try:
    with open(os.path.join(_locales_dir, 'languages.json'), 'r', encoding='utf-8') as f:
        _languages = json.load(f)
except (OSError, ValueError):
    _languages = {}

# Load translation files
_translations = {}
for filename in os.listdir(_locales_dir):
    if filename.endswith('.json') and filename != 'languages.json':
        locale_name = filename[:-5]
        if locale_name in _UNSUPPORTED_LOCALES:
            continue
        with open(os.path.join(_locales_dir, filename), 'r', encoding='utf-8') as f:
            _translations[locale_name] = json.load(f)


def _normalize_locale(locale) -> str:
    """Return a supported locale, falling back to English."""
    if isinstance(locale, str) and locale in _translations and locale not in _UNSUPPORTED_LOCALES:
        return locale
    return DEFAULT_LOCALE


def set_locale(locale: str):
    """Set locale for current thread. Call at the start of background threads."""
    _thread_local.locale = locale


def get_locale() -> str:
    if has_request_context():
        raw = request.headers.get('Accept-Language', DEFAULT_LOCALE)
        return _normalize_locale(raw)
    return _normalize_locale(getattr(_thread_local, 'locale', DEFAULT_LOCALE))


def t(key: str, **kwargs) -> str:
    locale = get_locale()
    messages = _translations.get(locale, _translations.get(DEFAULT_LOCALE, {}))

    value = messages
    for part in key.split('.'):
        if isinstance(value, dict):
            value = value.get(part)
        else:
            value = None
            break

    if value is None:
        value = _translations.get(DEFAULT_LOCALE, {})
        for part in key.split('.'):
            if isinstance(value, dict):
                value = value.get(part)
            else:
                value = None
                break

    if value is None:
        return key

    if kwargs:
        for k, v in kwargs.items():
            value = value.replace(f'{{{k}}}', str(v))

    return value


def get_language_instruction() -> str:
    locale = get_locale()
    lang_config = _languages.get(locale) or _languages.get(DEFAULT_LOCALE) or {}
    return lang_config.get('llmInstruction', DEFAULT_LANGUAGE_INSTRUCTION)
