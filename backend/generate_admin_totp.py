"""Generate a NEW admin TOTP secret for PhishGuard Backend v4.6.

Run this ONCE on your own computer:

    python generate_admin_totp.py

It prints a fresh random secret and an otpauth:// URI. Then:

1. Put the secret in Render Environment as ADMIN_TOTP_SECRET
   (Render dashboard -> your service -> Environment). Nowhere else.
2. Add the same secret to your authenticator app (Google
   Authenticator / Authy / 1Password): either scan/type from the
   otpauth:// URI with a QR tool you trust, or choose
   "Enter a setup key" in the app and type the secret manually.
3. Redeploy/restart the backend. From then on, admin calls need
   BOTH X-Admin-Key and a current 6-digit X-Admin-TOTP code.

NEVER put the secret in GitHub, chat, screenshots or this folder.
This script ships NO real secret — every run makes a new one, and
running it again does not change anything until you update Render
AND your authenticator app to the new secret (do both together or
you will lock yourself out of admin; recovery = remove
ADMIN_TOTP_SECRET in Render, restart, generate a fresh one).
"""

import base64
import secrets
import urllib.parse


def main():
    # 20 random bytes = 160 bits, the standard TOTP secret size.
    secret = base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")
    label = urllib.parse.quote("PhishGuard:admin")
    uri = (
        f"otpauth://totp/{label}"
        f"?secret={secret}&issuer=PhishGuard&algorithm=SHA1&digits=6&period=30"
    )
    print("New PhishGuard admin TOTP secret (keep it private):")
    print()
    print(f"  ADMIN_TOTP_SECRET={secret}")
    print()
    print("otpauth URI (for your authenticator app):")
    print()
    print(f"  {uri}")
    print()
    print("Next steps:")
    print("  1. Add ADMIN_TOTP_SECRET with the value above in Render")
    print("     Environment variables (never in GitHub or chat).")
    print("  2. Add the same secret to your authenticator app")
    print("     ('Enter a setup key', account: PhishGuard admin).")
    print("  3. Restart/redeploy the backend, then test an admin")
    print("     page with your admin key + the 6-digit code.")


if __name__ == "__main__":
    main()
