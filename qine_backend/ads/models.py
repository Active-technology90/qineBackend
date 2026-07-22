from django.db import models
from django.core.exceptions import ValidationError


class Advertisement(models.Model):
    """
    Platform-wide or company-sponsored advertisement.
    """
    company = models.ForeignKey(
        'companies.Company', null=True, blank=True, on_delete=models.CASCADE,
        related_name='advertisements',
        help_text="If null, this is a platform-wide admin ad."
    )
    title = models.CharField(max_length=255, help_text="Ad campaign title")
    image = models.ImageField(upload_to='ads/', help_text="Banner image")
    target_link = models.URLField(
        blank=True, default='',
        help_text="Optional URL the ad links to when tapped"
    )
    target_pages = models.JSONField(
        default=list, blank=True,
        help_text='Pages where this ad should appear, e.g. ["home", "companies_list", "company_detail"]'
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Only active ads are shown to mobile users"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def clean(self):
        super().clean()
        if self.company and self.is_active:
            sub = self.company.subscriptions.filter(is_active=True).first()
            if not sub:
                raise ValidationError("Company must have an active subscription to post ads.")
            
            plan = sub.plan
            for page in self.target_pages:
                if page == "home" and not plan.can_ad_home_page:
                    raise ValidationError("Current subscription plan does not allow ads on the home page.")
                if page == "companies_list" and not plan.can_ad_companies_list:
                    raise ValidationError("Current subscription plan does not allow ads on the companies list page.")
                if page == "company_detail" and not plan.can_ad_company_detail:
                    raise ValidationError("Current subscription plan does not allow ads on the company detail page.")

    def __str__(self):
        status = "Active" if self.is_active else "Inactive"
        if self.company:
            return f"[{self.company.name}] {self.title} ({status})"
        return f"[Platform] {self.title} ({status})"
