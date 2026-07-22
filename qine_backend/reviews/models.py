from django.db import models
from django.conf import settings

class VendorReview(models.Model):
    vendor_order = models.OneToOneField(
        "orders.VendorOrder", 
        on_delete=models.CASCADE, 
        related_name="vendor_review"
    )
    company = models.ForeignKey(
        "companies.Company", 
        on_delete=models.CASCADE, 
        related_name="reviews"
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, 
        on_delete=models.CASCADE, 
        related_name="vendor_reviews"
    )
    rating = models.PositiveSmallIntegerField()
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"VendorReview: {self.company.name} - {self.rating} stars"


class DeliveryReview(models.Model):
    delivery_assignment = models.OneToOneField(
        "delivery.DeliveryAssignment", 
        on_delete=models.CASCADE, 
        related_name="delivery_review"
    )
    driver = models.ForeignKey(
        settings.AUTH_USER_MODEL, 
        on_delete=models.CASCADE, 
        related_name="driver_reviews"
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, 
        on_delete=models.CASCADE, 
        related_name="given_delivery_reviews"
    )
    rating = models.PositiveSmallIntegerField()
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"DeliveryReview: {self.driver.username} - {self.rating} stars"
