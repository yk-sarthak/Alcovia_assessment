import json
from pathlib import Path

import pytest

SAMPLES = json.loads((Path(__file__).parent.parent / "data" / "sample_calls.json").read_text())


@pytest.mark.parametrize("sample", SAMPLES, ids=[s["tool"] for s in SAMPLES])
def test_sample_call_matches(client, sample):
    client.post("/reset")
    response = client.post(f"/tools/{sample['tool']}", json=sample["request"]).json()
    if sample["tool"] == "search_faqs":
        assert response["data"]["results"][0] == sample["response"]["data"]["results"][0]
    else:
        assert response == sample["response"]