from django.db.models import ProtectedError
from rest_framework.response import Response
from rest_framework import status
import logging

logger = logging.getLogger(__name__)

class SafeDeleteMixin:
    """
    Mixin to catch ProtectedError during deletion.
    If the object is referenced by other data, it deactivates it instead of deleting.
    """
    def perform_destroy(self, instance):
        try:
            instance.delete()
            return True
        except ProtectedError:
            # Check if the model has an 'is_active' field
            if hasattr(instance, "is_active"):
                instance.is_active = False
                instance.save(update_fields=["is_active"])
                return False
            # If no is_active field, re-raise the error or handle it
            raise

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        
        # Superusers can force a cascade or handle it manually if they wish, 
        # but for safety, we apply the same logic.
        deleted = self.perform_destroy(instance)
        
        if deleted:
            return Response(
                {"detail": "Object deleted successfully."},
                status=status.HTTP_204_NO_CONTENT
            )
        else:
            return Response(
                {
                    "detail": "This item is currently in use by other records (Orders, Products, etc.). "
                              "It has been deactivated and hidden instead of being deleted to preserve your history.",
                    "status": "deactivated"
                },
                status=status.HTTP_200_OK
            )
