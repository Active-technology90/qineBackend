from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.shortcuts import get_object_or_404
from django.db import transaction
from django.db.models import Avg, Count
from decimal import Decimal

from .models import VendorReview, DeliveryReview
from .serializers import SubmitReviewSerializer, DeliveryReviewListSerializer
from orders.models import VendorOrder
from companies.models import Company


class MyDeliveryReviewsView(generics.GenericAPIView):
    """
    GET: Ratings & reviews the authenticated driver has received from customers.
    Returns the average, total, a 1–5 star distribution and the most recent reviews.
    """
    permission_classes = [IsAuthenticated]
    serializer_class = DeliveryReviewListSerializer

    def get(self, request, *args, **kwargs):
        user = request.user
        reviews = (
            DeliveryReview.objects
            .filter(driver=user)
            .select_related('customer', 'delivery_assignment')
            .order_by('-created_at')
        )

        # 1–5 star distribution
        distribution = {str(i): 0 for i in range(1, 6)}
        for row in reviews.values('rating').annotate(count=Count('rating')):
            distribution[str(row['rating'])] = row['count']

        total = reviews.count()
        avg = reviews.aggregate(value=Avg('rating'))['value'] or 0

        serializer = self.get_serializer(reviews[:50], many=True)
        return Response({
            "average_rating": f"{avg:.2f}",
            "total_reviews": total,
            "distribution": distribution,
            "reviews": serializer.data,
        }, status=status.HTTP_200_OK)

class SubmitReviewView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = SubmitReviewSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        vendor_order_id = serializer.validated_data['vendor_order_id']
        vendor_rating_data = serializer.validated_data.get('vendor_rating')
        delivery_rating_data = serializer.validated_data.get('delivery_rating')

        # 1. Validation
        vendor_order = get_object_or_404(VendorOrder, pk=vendor_order_id, master__user=request.user)

        if vendor_order.status != "fulfilled":
            return Response(
                {"detail": "You can only review fulfilled orders."}, 
                status=status.HTTP_400_BAD_REQUEST
            )

        with transaction.atomic():
            # 2. Vendor Review
            if vendor_rating_data:
                if hasattr(vendor_order, 'vendor_review'):
                    return Response({"detail": "Vendor already reviewed for this order."}, status=status.HTTP_400_BAD_REQUEST)
                
                vendor_review = VendorReview.objects.create(
                    vendor_order=vendor_order,
                    company=vendor_order.company,
                    customer=request.user,
                    rating=vendor_rating_data['rating'],
                    comment=vendor_rating_data.get('comment', '')
                )
                self._update_company_rating(vendor_order.company, vendor_review.rating)
                self._update_product_ratings(vendor_order, vendor_review.rating)

            # 3. Delivery Review
            if delivery_rating_data:
                if not hasattr(vendor_order, 'delivery') or not vendor_order.delivery.delivery_person:
                    return Response({"detail": "No delivery driver assigned to this order."}, status=status.HTTP_400_BAD_REQUEST)
                
                if hasattr(vendor_order.delivery, 'delivery_review'):
                    return Response({"detail": "Delivery already reviewed for this order."}, status=status.HTTP_400_BAD_REQUEST)

                driver = vendor_order.delivery.delivery_person
                delivery_review = DeliveryReview.objects.create(
                    delivery_assignment=vendor_order.delivery,
                    driver=driver,
                    customer=request.user,
                    rating=delivery_rating_data['rating'],
                    comment=delivery_rating_data.get('comment', '')
                )
                self._update_driver_rating(driver, delivery_review.rating)

        return Response({"detail": "Review submitted successfully."}, status=status.HTTP_201_CREATED)

    def _update_company_rating(self, company, new_rating):
        # Update cached stats for Company
        total_score = float(company.average_rating) * company.total_reviews
        company.total_reviews += 1
        company.average_rating = Decimal(str((total_score + new_rating) / company.total_reviews))
        company.save(update_fields=['average_rating', 'total_reviews'])

    def _update_product_ratings(self, vendor_order, new_rating):
        # Cascade rating to all products in this order
        for item in vendor_order.items.all():
            product = item.product_reference
            if product:
                total_score = float(product.average_rating) * product.total_reviews
                product.total_reviews += 1
                product.average_rating = Decimal(str((total_score + new_rating) / product.total_reviews))
                product.save(update_fields=['average_rating', 'total_reviews'])

    def _update_driver_rating(self, driver, new_rating):
        # Update cached stats for Driver (User)
        total_score = float(driver.average_rating) * driver.total_reviews
        driver.total_reviews += 1
        driver.average_rating = Decimal(str((total_score + new_rating) / driver.total_reviews))
        driver.save(update_fields=['average_rating', 'total_reviews'])
