from django.test import TestCase
from django.contrib.auth import authenticate, get_user_model
from users.serializers import UserCreateSerializer, generate_unique_username

User = get_user_model()

class UsernameOrEmailAuthTestCase(TestCase):
    def setUp(self):
        # Create a user manually for testing auth backend
        self.user = User.objects.create_user(
            username="john.doe",
            email="john.doe@example.com",
            password="testpassword123"
        )

    def test_authenticate_by_username(self):
        # Authenticate by username
        user = authenticate(username="john.doe", password="testpassword123")
        self.assertIsNotNone(user)
        self.assertEqual(user.email, "john.doe@example.com")

    def test_authenticate_by_email(self):
        # Authenticate by email
        user = authenticate(username="john.doe@example.com", password="testpassword123")
        self.assertIsNotNone(user)
        self.assertEqual(user.username, "john.doe")

    def test_authenticate_case_insensitive(self):
        # Authenticate by email with mixed case
        user = authenticate(username="JoHn.DoE@ExAmPlE.cOm", password="testpassword123")
        self.assertIsNotNone(user)
        self.assertEqual(user.username, "john.doe")

    def test_authenticate_invalid_credentials(self):
        # Invalid username or email
        user = authenticate(username="nonexistent@example.com", password="testpassword123")
        self.assertIsNone(user)
        # Invalid password
        user = authenticate(username="john.doe@example.com", password="wrongpassword")
        self.assertIsNone(user)


class UsernameGenerationTestCase(TestCase):
    def test_generate_unique_username_basic(self):
        # Extract name before @
        username = generate_unique_username("alice@example.com")
        self.assertEqual(username, "alice")

    def test_generate_unique_username_multiple_ats(self):
        # Omit everything after last @ and sanitize
        username = generate_unique_username("alice@bob@example.com")
        self.assertEqual(username, "alicebob")

    def test_generate_unique_username_special_chars(self):
        # Clean special characters (e.g. +)
        username = generate_unique_username("alice+test@example.com")
        self.assertEqual(username, "alicetest")

    def test_generate_unique_username_conflict_resolution(self):
        # Create a user with username "conflict"
        User.objects.create_user(
            username="conflict",
            email="conflict@example.com",
            password="password123"
        )
        
        # Generating username for conflict@otherdomain.com should produce conflict1
        username = generate_unique_username("conflict@otherdomain.com")
        self.assertEqual(username, "conflict1")

        # Let's create conflict1
        User.objects.create_user(
            username="conflict1",
            email="conflict@otherdomain.com",
            password="password123"
        )

        # Generating username for conflict@thirddomain.com should produce conflict2
        username2 = generate_unique_username("conflict@thirddomain.com")
        self.assertEqual(username2, "conflict2")


class UserCreateSerializerTestCase(TestCase):
    def test_serializer_auto_generates_username(self):
        data = {
            "email": "newuser@example.com",
            "password": "Password123!",
            "phone_number": "251911223344",
        }
        serializer = UserCreateSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        user = serializer.save()
        self.assertEqual(user.username, "newuser")
        self.assertEqual(user.email, "newuser@example.com")
