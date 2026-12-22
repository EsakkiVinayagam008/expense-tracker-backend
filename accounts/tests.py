from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

User = get_user_model()


class AuthenticationTests(APITestCase):
    def setUp(self):
        self.register_url = reverse("auth-register")
        self.login_url = reverse("auth-login")
        self.profile_url = reverse("auth-profile")
        self.change_pw_url = reverse("auth-change-password")
        self.logout_url = reverse("auth-logout")

    def test_register_login_profile_password_and_logout(self):
        # 1. Register
        res = self.client.post(
            self.register_url,
            {
                "username": "esakki",
                "email": "esakki@example.com",
                "first_name": "Esakki",
                "last_name": "V",
                "currency_symbol": "₹",
                "password": "StrongPassword!99",
                "confirm_password": "StrongPassword!99",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertIn("access", res.data["tokens"])
        self.assertIn("refresh", res.data["tokens"])

        # 2. Unauthenticated profile access is rejected
        unauth = self.client.get(self.profile_url)
        self.assertEqual(unauth.status_code, status.HTTP_401_UNAUTHORIZED)

        # 3. Login via email
        login_res = self.client.post(
            self.login_url,
            {"identifier": "esakki@example.com", "password": "StrongPassword!99"},
            format="json",
        )
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)
        access = login_res.data["tokens"]["access"]
        refresh = login_res.data["tokens"]["refresh"]

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

        # 4. Update profile
        prof_res = self.client.patch(
            self.profile_url,
            {"first_name": "Esakki Vinayagam", "bio": "Personal finance"},
            format="json",
        )
        self.assertEqual(prof_res.status_code, status.HTTP_200_OK)
        self.assertEqual(prof_res.data["first_name"], "Esakki Vinayagam")

        # 5. Change password
        pw_res = self.client.post(
            self.change_pw_url,
            {
                "old_password": "StrongPassword!99",
                "new_password": "NewStrongPassword!88",
                "confirm_password": "NewStrongPassword!88",
            },
            format="json",
        )
        self.assertEqual(pw_res.status_code, status.HTTP_200_OK)

        # 6. Logout blacklists refresh token
        logout_res = self.client.post(self.logout_url, {"refresh": refresh}, format="json")
        self.assertEqual(logout_res.status_code, status.HTTP_200_OK)

        refresh_res = self.client.post(reverse("auth-refresh"), {"refresh": refresh}, format="json")
        self.assertEqual(refresh_res.status_code, status.HTTP_401_UNAUTHORIZED)
