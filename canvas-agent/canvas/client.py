"""Thin wrapper around the real Canvas REST API.

Not used at all while mock mode is on (Settings -> "Use sample data").
Once real Canvas access is available, turn that toggle off and enter a
Canvas URL + access token in Settings; this becomes the thing that
actually talks to Canvas.

Canvas API docs:
- Assignments:  https://canvas.instructure.com/doc/api/assignments.html
- Submissions:  https://sso.canvaslms.com/doc/api/submissions.html
"""

import requests


class CanvasAPIError(Exception):
    pass


class CanvasClient:
    def __init__(self, base_url: str, access_token: str):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.headers.update({"Authorization": f"Bearer {access_token}"})

    def get(self, path: str, params: dict | None = None) -> list | dict:
        """GET a Canvas endpoint and return the parsed JSON, following
        pagination automatically for list responses (Canvas uses a Link
        header with rel="next" for pagination)."""
        url = f"{self.base_url}{path}"
        results = []
        while url:
            response = self.session.get(url, params=params, timeout=15)
            if not response.ok:
                raise CanvasAPIError(
                    f"Canvas API request failed ({response.status_code}): {url}\n{response.text}"
                )
            data = response.json()

            if isinstance(data, list):
                results.extend(data)
            else:
                return data

            # Only the first request needs query params; subsequent
            # "next" links already include them.
            params = None
            url = response.links.get("next", {}).get("url")

        return results
