from __future__ import annotations

import uuid
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app


def test_security_headers_and_upload_validation():
    with TestClient(app) as client:
        res = client.get("/api/health")
        assert res.status_code == 200
        assert res.headers.get("x-content-type-options") == "nosniff"
        assert res.headers.get("x-frame-options") == "DENY"
        assert res.headers.get("referrer-policy") == "strict-origin-when-cross-origin"

        # Reject HTML/SVG XSS upload
        bad_svg = client.post(
            "/api/items",
            data={
                "kind": "lost",
                "title": "Test Item XSS Upload",
                "description": "Testing malicious SVG upload rejection in security suite.",
                "campus_zone": "main_library",
            },
            files={"photo": ("evil.svg", b"<svg><script>alert(1)</script></svg>", "image/svg+xml")},
        )
        assert bad_svg.status_code == 400
        assert "JPG, PNG, or WEBP" in bad_svg.json()["detail"]

        # Reject fake PNG bytes (non-image payload renamed .png)
        fake_png = client.post(
            "/api/items",
            data={
                "kind": "lost",
                "title": "Test Fake PNG",
                "description": "Testing corrupted image magic byte validation.",
                "campus_zone": "main_library",
            },
            files={"photo": ("evil.png", b"<html>not an image</html>", "image/png")},
        )
        assert fake_png.status_code == 400

        # Reject invalid campus zone
        bad_zone = client.post(
            "/api/items",
            data={
                "kind": "lost",
                "title": "Valid Title",
                "description": "Valid length description for zone validation check.",
                "campus_zone": "../../etc/passwd",
            },
        )
        assert bad_zone.status_code == 400


def test_handover_idor_protection_and_staff_key_guard(monkeypatch):
    tag = uuid.uuid4().hex[:6].upper()
    with TestClient(app) as client:
        client.post(
            "/api/items",
            data={
                "kind": "lost",
                "title": f"Red Tile Tracker {tag}",
                "description": f"Lost red Tile tracker with code 'SEC-{tag}' at Science Hall. Contact sec.owner@campus.edu.",
                "campus_zone": "science_hall",
                "reporter_name": "Owner Private",
                "reporter_contact": "sec.owner@campus.edu",
            },
        )
        found_res = client.post(
            "/api/items",
            data={
                "kind": "found",
                "title": f"Found Red Tile Tracker {tag}",
                "description": f"Found red Tile tracker with code 'SEC-{tag}' near Science Hall.",
                "campus_zone": "science_hall",
                "reporter_name": "Finder Private",
                "reporter_contact": "sec.finder@campus.edu",
                "finder_secret_question": "What code is on the Tile?",
                "finder_secret_answer": f"SEC-{tag}",
            },
        )
        match = found_res.json()["matches"][0]
        mid = match["id"]

        qs = client.post(f"/api/matches/{mid}/verify/start").json()["questions"]
        answers = [
            {"question_id": q["id"], "answer": f"SEC-{tag}" if q["id"] == "finder_secret" else f"red Tile SEC-{tag}"}
            for q in qs
        ]
        v_res = client.post(f"/api/matches/{mid}/verify/answer", json={"answers": answers}).json()
        assert v_res["passed"] is True
        claim_token = v_res["claim_token"]
        assert claim_token

        # Unauthenticated handover fetch masks contacts and pickup code
        anon_ho = client.get(f"/api/matches/{mid}/handover").json()
        assert anon_ho["authorized"] is False
        assert anon_ho["unlocked_contacts"]["owner_contact"] != "sec.owner@campus.edu"
        assert anon_ho["handover"]["pickup_code"].endswith("****")

        # Authorized handover fetch with claim_token returns full contacts & QR SVG
        auth_ho = client.get(f"/api/matches/{mid}/handover?token={claim_token}").json()
        assert auth_ho["authorized"] is True
        assert auth_ho["unlocked_contacts"]["owner_contact"] == "sec.owner@campus.edu"
        assert "<svg" in auth_ho["handover"]["qr_svg"]

        # Optional STAFF_API_KEY protection on override endpoints
        monkeypatch.setattr(settings, "staff_api_key", "super-secret-staff-key")
        unauth_staff = client.post(
            "/api/staff/override",
            json={"match_id": mid, "action": "approve_handover", "note": "test"},
        )
        assert unauth_staff.status_code == 403
        auth_staff = client.post(
            "/api/staff/override",
            headers={"X-Staff-Key": "super-secret-staff-key"},
            json={"match_id": mid, "action": "approve_handover", "note": "test"},
        )
        assert auth_staff.status_code == 200

