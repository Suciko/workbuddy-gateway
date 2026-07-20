from workbuddy_runner.quota import get_available_credits


class Response:
    status_code = 200

    def json(self):
        return {
            "code": 0,
            "data": {
                "Response": {
                    "Data": {
                        "Accounts": [
                            {"CycleCapacityRemainPrecise": "0"},
                            {"CapacityRemainPrecise": "12.5"},
                        ]
                    }
                }
            },
        }


class Session:
    def __init__(self):
        self.calls = []

    def post(self, url, json, headers, timeout):
        self.calls.append((url, json, headers, timeout))
        return Response()


def test_quota_lookup_sums_remaining_credits_and_uses_raw_bearer_token():
    session = Session()

    credits = get_available_credits("ck_eyJ.token", session=session)

    assert credits == 12.5
    assert session.calls[0][0].endswith("/v2/billing/meter/get-user-resource")
    assert session.calls[0][2]["Authorization"] == "Bearer eyJ.token"
    assert session.calls[0][1]["ProductCode"] == "p_tcaca"
