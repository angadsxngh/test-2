#!/usr/bin/env python3
import time

import requests
from dotenv import load_dotenv

from apps.plane.config.settings import settings
from apps.plane.utils.auth import get_authenticated_session


# Load env variables
load_dotenv()


def get_csrf_token(session):
    """Get CSRF token from server"""
    csrf_response = session.get(settings.CSRF_URL)
    csrf_response.raise_for_status()
    csrf_token = csrf_response.json().get("csrf_token")

    if not csrf_token:
        raise ValueError("Failed to fetch CSRF token")

    return csrf_token


def create_admin():
    """Create admin user (Phase 1)"""
    print("🚀 Phase 1: Creating admin user...")

    # Create session
    session = requests.Session()

    # Get CSRF token
    csrf_token = get_csrf_token(session)
    print("[INFO] Fetched CSRF Token for admin creation")

    # Prepare payload
    payload = {
        "csrfmiddlewaretoken": csrf_token,
        "is_telemetry_enabled": settings.IS_TELEMETRY_ENABLED,
        "first_name": settings.SEEDER_ADMIN_FIRST_NAME,
        "last_name": settings.SEEDER_ADMIN_LAST_NAME,
        "email": settings.SEEDER_ADMIN_EMAIL,
        "company_name": settings.SEEDER_COMPANY_NAME,
        "password": settings.SEEDER_ADMIN_PASSWORD,
        "confirm_password": settings.SEEDER_ADMIN_PASSWORD,
    }

    headers = {"Referer": f"{settings.WEB_URL}", "X-CSRFToken": csrf_token, "Accept": "application/json"}

    # Try to create admin
    print(f"[INFO] Creating admin: {settings.SEEDER_ADMIN_EMAIL}")
    response = session.post(settings.SIGNUP_URL, data=payload, headers=headers)

    try:
        resp_json = response.json()
    except Exception:
        resp_json = {"raw": response.text}

    # Handle response
    admin_created = False
    if response.status_code in (200, 201):
        print(f"✅ Admin created: {settings.SEEDER_ADMIN_EMAIL}")
        admin_created = True
    elif response.status_code in (302, 400):
        error_msg = str(resp_json)
        if "email" in error_msg.lower() and "exists" in error_msg.lower():
            print(f"ℹ️ Admin already exists: {settings.SEEDER_ADMIN_EMAIL} — proceeding to profile setup")
            admin_created = True  # Existing admin, we can still setup profile
        elif "invalid_SEEDER_ADMIN_PASSWORD" in error_msg.lower():
            print("[ERROR] Password does not meet requirements — update SEEDER_ADMIN_PASSWORD in .env")
            return False
        else:
            print(f"[ERROR] Could not create admin: {error_msg}")
            return False
    elif response.status_code == 500:
        # Check if this is a frontend build error (HTML response) vs actual API error
        if "<!DOCTYPE html>" in str(resp_json.get("raw", "")):
            print("⚠️ Frontend build error detected (status 500), but admin might be created")
            print("🔍 Checking if admin was actually created by attempting login...")
            # We'll try to proceed to login phase to verify if admin exists
            admin_created = True
        else:
            print(f"[ERROR] Server error (500): {resp_json}")
            return False
    else:
        print(f"[ERROR] Unexpected status {response.status_code}: {resp_json}")
        return False

    return admin_created


def setup_admin_profile():
    """Setup admin profile information (Phase 2) - using auth utility"""
    print("\n🔧 Phase 2: Setting up admin profile and completing onboarding...")

    try:
        # Use the shared auth utility
        session = get_authenticated_session()
        print("✅ Admin authentication successful")

        # Prepare headers for API calls (match user script pattern exactly)
        headers = {
            "Content-Type": "application/json",
            "X-CSRFToken": session.cookies.get("csrftoken", ""),
            "Referer": f"{settings.WEB_URL}",  # Match user script exactly
        }

        # Step 1: Update admin name (using same pattern as user script)
        print(f"📝 Setting admin name: {settings.SEEDER_ADMIN_FIRST_NAME} {settings.SEEDER_ADMIN_LAST_NAME}")
        name_payload = {"first_name": settings.SEEDER_ADMIN_FIRST_NAME, "last_name": settings.SEEDER_ADMIN_LAST_NAME}

        name_resp = session.patch(f"{settings.BASE_URL}/users/me/", json=name_payload, headers=headers)

        if name_resp.status_code == 200:
            print("✅ Admin name updated successfully")
        else:
            print(f"⚠️ Failed to update admin name - HTTP {name_resp.status_code}: {name_resp.text[:200]}")

        # Step 2: Setup admin profile (exact same pattern as user script)
        print("👑 Setting admin profile: Executive role, Engineering use case")
        profile_payload = {"role": "Executive", "use_case": "Engineering"}

        profile_resp = session.patch(f"{settings.BASE_URL}/users/me/profile/", json=profile_payload, headers=headers)

        if profile_resp.status_code == 200:
            print("✅ Admin profile updated successfully")
        else:
            print(f"❌ Failed to update admin profile - HTTP {profile_resp.status_code}: {profile_resp.text[:200]}")
            return False

        # Step 3: Check current user status to see if there are onboarding fields we need to set
        print("🔍 Checking admin user status for onboarding fields...")
        try:
            user_status_resp = session.get(f"{settings.BASE_URL}/users/me/", headers=headers)
            if user_status_resp.status_code == 200:
                user_data = user_status_resp.json()

                # Look for onboarding-related fields
                onboarding_fields = {}
                relevant_fields = []

                for key, value in user_data.items():
                    if any(keyword in key.lower() for keyword in ["onboard", "tour", "complete", "setup"]):
                        relevant_fields.append(f"{key}: {value}")
                        if isinstance(value, bool) and not value:
                            onboarding_fields[key] = True

                if relevant_fields:
                    print("📊 Found onboarding-related fields:")
                    for field in relevant_fields:
                        print(f"   {field}")
                else:
                    print("📊 No obvious onboarding fields found in user data")

                # Try to set any incomplete onboarding fields
                if onboarding_fields:
                    print(f"🎯 Setting onboarding completion flags: {list(onboarding_fields.keys())}")
                    onboard_resp = session.patch(f"{settings.BASE_URL}/users/me/", json=onboarding_fields, headers=headers)
                    if onboard_resp.status_code == 200:
                        print("✅ Onboarding flags updated successfully")
                    else:
                        print(f"⚠️ Could not update onboarding flags: {onboard_resp.status_code}")
                else:
                    print("ℹ️ No onboarding flags needed updating")

        except Exception as e:
            print(f"⚠️ Could not check/update onboarding status: {e}")

        # Step 4: Try some common onboarding completion patterns
        print("🎯 Attempting standard onboarding completion...")

        common_onboarding_payloads = [
            {"is_onboarded": True},
            {"onboarding_step": "completed"},
            {"is_tour_completed": True},
            {"profile_complete": True},
        ]

        for payload in common_onboarding_payloads:
            try:
                onboard_resp = session.patch(f"{settings.BASE_URL}/users/me/", json=payload, headers=headers)
                if onboard_resp.status_code == 200:
                    print(f"✅ Successfully applied onboarding payload: {payload}")
                    break
            except Exception:
                continue

        return True

    except Exception as e:
        print(f"❌ Error setting up admin profile: {e!s}")
        return False


async def main():
    """Main function to create admin and setup profile"""
    print("🚀 Starting admin backfill with complete onboarding...")
    start_time = time.time()

    # Phase 1: Create admin user
    admin_available = create_admin()

    if not admin_available:
        print("❌ Admin creation failed. Stopping.")
        return

    # Small delay between phases (same as user script)
    print("\n⏳ Waiting 2 seconds before setting up admin profile...")
    time.sleep(2)

    # Phase 2: Setup admin profile and complete onboarding
    profile_success = setup_admin_profile()

    # Summary
    elapsed_time = time.time() - start_time
    print(f"\n🎊 Admin backfill complete! Total time: {elapsed_time:.1f} seconds")

    if profile_success:
        print("✅ Admin user created and profile setup completed successfully!")
        print("📋 Admin Details:")
        print(f"   - Email: {settings.SEEDER_ADMIN_EMAIL}")
        print(f"   - Name: {settings.SEEDER_ADMIN_FIRST_NAME} {settings.SEEDER_ADMIN_LAST_NAME}")
        print(f"   - Company: {settings.SEEDER_COMPANY_NAME}")
        print("   - Role: Executive")
        print("   - Use Case: Engineering")
        print("   - Onboarding: Completed where possible")
    else:
        print("⚠️ Admin user created but profile setup had issues. Check the logs above.")


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
