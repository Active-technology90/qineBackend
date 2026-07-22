# cart/views.py
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from .models import Cart, CartItem
from .serializers import CartSerializer, CartItemSerializer


class CartDetailView(generics.RetrieveAPIView):
    serializer_class = CartSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        cart, _ = Cart.objects.get_or_create(user=self.request.user)
        return cart


class CartItemAddView(generics.CreateAPIView):
    serializer_class = CartItemSerializer
    permission_classes = [IsAuthenticated]

    def perform_create(self, serializer):
        cart, _ = Cart.objects.get_or_create(user=self.request.user)
        product = serializer.validated_data["company_product"]
        qty = serializer.validated_data.get("qty", 1)

        # Validate product is active and available
        if not product.is_active:
            raise serializers.ValidationError({"detail": "This product is no longer available."})

        if not product.company.is_active:
            raise serializers.ValidationError({"detail": "This company is currently unavailable."})

        if product.stock < qty:
            raise serializers.ValidationError({
                "detail": f"Insufficient stock. Only {product.stock} available."
            })

        # Idempotent upsert: set qty to the requested value (not additive)
        item, created = CartItem.objects.get_or_create(
            cart=cart, company_product=product,
            defaults={"unit_price": product.price, "qty": qty}
        )
        if not created:
            new_qty = item.qty + qty
            if product.stock < new_qty:
                raise serializers.ValidationError({
                    "detail": f"Cannot add {qty} more. Only {product.stock} available (you already have {item.qty} in cart)."
                })
            item.qty = new_qty
            item.unit_price = product.price
            item.save()
        serializer.instance = item


class CartItemDetailView(generics.RetrieveUpdateDestroyAPIView):
    """View, update or remove a cart item."""
    serializer_class = CartItemSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return CartItem.objects.filter(cart__user=self.request.user)

    def perform_update(self, serializer):
        product = serializer.instance.company_product
        new_qty = serializer.validated_data.get("qty", serializer.instance.qty)
        if product.stock < new_qty:
            from rest_framework import serializers as sz
            raise sz.ValidationError({
                "detail": f"Insufficient stock. Only {product.stock} available."
            })
        serializer.save(unit_price=product.price)


# Import needed for ValidationError in perform_create
from rest_framework import serializers
