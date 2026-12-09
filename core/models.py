from django.db import models


class RateLimitEvent(models.Model):
    """One counted event (a failed login, an inquiry, a preview request).

    Stored in the database, not in process memory, so limits hold across
    gunicorn workers and restarts. Old rows are purged opportunistically and by
    ``manage.py cleanup_previews``.
    """

    scope = models.CharField(max_length=40)
    key = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=['scope', 'key', 'created_at'], name='rl_scope_key_created_idx')]

    def __str__(self):
        return f'{self.scope}:{self.key} @ {self.created_at:%Y-%m-%d %H:%M}'
