from __future__ import annotations

import uuid
from fastapi.testclient import TestClient

from app.main import app


def test_full_api_lifecycle_flow():
    tag = uuid.uuid4().hex[:6].upper()
    with TestClient(app) as client:
        # Health & Seeded items
        h = client.get("/api/health")
        assert h.status_code == 200
        items = client.get("/api/items").json()
        assert len(items) >= 20

        # Report lost item
        lost_res = client.post(
            "/api/items",
            data={
                "kind": "lost",
                "title": f"Blue Nike Backpack {tag}",
                "description": f"Lost my navy blue Nike backpack with 'DEV-{tag}' luggage tag at Engineering Quad. Contact dev@campus.edu.",
                "campus_zone": "engineering_quad",
                "reporter_name": "Dev",
                "reporter_contact": "dev@campus.edu",
            },
        )
        assert lost_res.status_code == 200
        lost_json = lost_res.json()
        assert "[REDACTED-EMAIL]" in lost_json["item"]["public_description"]

        # Report matching found item
        found_res = client.post(
            "/api/items",
            data={
                "kind": "found",
                "title": f"Found Navy Nike Backpack {tag}",
                "description": f"Found a navy blue Nike backpack with 'DEV-{tag}' luggage tag near Engineering Quad hallway.",
                "campus_zone": "engineering_quad",
                "reporter_name": "Sam",
                "reporter_contact": "@sam_f",
                "finder_secret_question": "What tag code is on the luggage tag?",
                "finder_secret_answer": f"DEV-{tag}",
            },
        )
        assert found_res.status_code == 200
        found_json = found_res.json()
        assert len(found_json["matches"]) >= 1
        top_match = found_json["matches"][0]
        assert top_match["score"] >= 0.55

        # Start verification
        v_start = client.post(f"/api/matches/{top_match['id']}/verify/start")
        assert v_start.status_code == 200
        qs = v_start.json()["questions"]
        assert len(qs) == 4

        # Answer verification
        answers = []
        for q in qs:
            if q["id"] == "finder_secret":
                answers.append({"question_id": q["id"], "answer": f"DEV-{tag}"})
            else:
                answers.append({"question_id": q["id"], "answer": f"Nike DEV-{tag} navy luggage tag"})

        v_ans = client.post(
            f"/api/matches/{top_match['id']}/verify/answer",
            json={"answers": answers},
        )
        assert v_ans.status_code == 200
        ans_json = v_ans.json()
        assert ans_json["passed"] is True
        assert ans_json["handover"]["pickup_code"].startswith("PKP-")
        assert "<svg" in ans_json["handover"]["qr_svg"]

        # Confirm handover
        ho_conf = client.post(f"/api/matches/{top_match['id']}/handover/confirm")
        assert ho_conf.status_code == 200
        assert ho_conf.json()["status"] == "Handed over"
