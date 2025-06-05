from django.db import models
from django.contrib.auth import get_user_model

User = get_user_model()

class HistoryManager(models.Manager):
    def create(self, details, user):
        history = self.model(
            details=details,
            user=user
        )
        history.save()
        return history

# History model
class History(models.Model):
    id = models.AutoField(primary_key=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    details = models.TextField(max_length=250, blank=True, null=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='histories')

    def __str__(self):
        return f"{self.timestamp} - {self.user} - {self.details}"
    
    class Meta:
        ordering = ['-timestamp']
        verbose_name_plural = "Histories"