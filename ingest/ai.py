import threading
from functools import lru_cache
from openai import OpenAI
from django.conf import settings

# The outgoing messages of the most recent LLM call on this thread, stashed by
# the client wrapper so ingest.cost.log_call can persist question + answer on
# the llm_call ledger (the /logs page reads it). Celery prefork runs one task
# per process at a time, so a thread-local is exactly one task's context.
_exchange = threading.local()


def stash_exchange(messages):
    _exchange.messages = messages


def pop_exchange():
    msgs = getattr(_exchange, 'messages', None)
    _exchange.messages = None
    return msgs


class _CreditGuardCompletions:
    """Catch OpenRouter 402 (insufficient credits) on ANY LLM call and raise
    the operator alert centrally — call sites keep their own error handling."""

    def __init__(self, inner):
        self._inner = inner

    def create(self, **kwargs):
        stash_exchange(kwargs.get('messages'))
        try:
            return self._inner.create(**kwargs)
        except Exception as exc:
            text = str(exc)
            if '402' in text or 'Insufficient credits' in text:
                try:
                    from ingest.alerts import mark_credits_exhausted
                    mark_credits_exhausted()
                except Exception:
                    pass
            raise


class _CreditGuardChat:
    def __init__(self, inner):
        self.completions = _CreditGuardCompletions(inner.completions)


class _CreditGuardClient:
    """Transparent wrapper around the OpenAI client; unknown attributes pass through."""

    def __init__(self, inner):
        self.chat = _CreditGuardChat(inner.chat)
        self._inner = inner

    def __getattr__(self, name):
        return getattr(self._inner, name)


@lru_cache(maxsize=1)
def get_client() -> OpenAI:
    """Return a cached OpenAI-compatible client pointed at OpenRouter.

    timeout=120 caps any single call — without it a hung connection occupies
    the worker's single slot for the library default (10 min/attempt, ~30 min
    with retries), freezing the whole pipeline behind one request.
    """
    return _CreditGuardClient(OpenAI(
        api_key=settings.AI_API_KEY,
        base_url=settings.AI_API_URL,
        timeout=120.0,
        max_retries=1,
    ))
