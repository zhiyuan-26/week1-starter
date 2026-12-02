from unittest.mock import MagicMock, patch

import requests
from django.core.cache import cache
from django.test import TestCase, override_settings

from .models import City

# Updated to match XWeather's JSON response structure
SAMPLE_RESPONSE = {
    "response": [{
        "periods": [{
            "tempC": 12.3,
            "feelslikeC": 11.0,
            "humidity": 80,
            "pressureMB": 1012,
            "windSpeedMPS": 4.1,
            "weather": "light rain",
            "icon": "10d.png"
        }]
    }]
}

SAMPLE_FORECAST_RESPONSE = {
    "response": [{
        "periods": [
            {
                "dateTimeISO": "2025-01-15T00:00:00-05:00",
                "avgTempC": 15.0,
                "feelslikeC": 14.0,
                "humidity": 75,
                "weather": "Sunny",
                "icon": "clear.png"
            },
            {
                "dateTimeISO": "2025-01-16T00:00:00-05:00",
                "avgTempC": 16.5,
                "feelslikeC": 15.5,
                "humidity": 70,
                "weather": "Partly Cloudy",
                "icon": "pcloudy.png"
            },
            {
                "dateTimeISO": "2025-01-17T00:00:00-05:00",
                "avgTempC": 14.2,
                "feelslikeC": 13.0,
                "humidity": 85,
                "weather": "Light Rain",
                "icon": "rain.png"
            }
        ]
    }]
}


def fake_response(payload=None):
    response = MagicMock()
    response.json.return_value = payload
    response.raise_for_status.return_value = None
    return response


@override_settings(XWEATHER_CLIENT_ID="test-client-id", XWEATHER_CLIENT_SECRET="test-client-secret")
class WeatherApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.city = City.objects.create(
            name="Dublin", country="Ireland", latitude=53.3498, longitude=-6.2603
        )

    def test_cities_json_lists_cities(self):
        response = self.client.get("/api/cities/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["name"], "Dublin")

    @patch("weathermap.views.requests.get")
    def test_weather_success(self, mock_get):
        mock_get.return_value = fake_response(SAMPLE_RESPONSE)
        response = self.client.get(f"/api/weather/{self.city.id}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["temperature"], 12.3)
        self.assertEqual(response.json()["description"], "light rain")
        self.assertEqual(mock_get.call_args.kwargs["params"]["units"], "metric")

    def test_unknown_city_returns_404(self):
        response = self.client.get("/api/weather/999999/")
        self.assertEqual(response.status_code, 404)

    @override_settings(XWEATHER_CLIENT_ID=None, XWEATHER_CLIENT_SECRET=None)
    def test_missing_key_returns_503(self):
        response = self.client.get(f"/api/weather/{self.city.id}/")
        self.assertEqual(response.status_code, 503)

    @patch("weathermap.views.requests.get")
    def test_rejected_key_does_not_leak_secret(self, mock_get):
        rejected = MagicMock(status_code=401)
        failing = fake_response()
        failing.raise_for_status.side_effect = requests.exceptions.HTTPError(
            "401 Client Error: Unauthorized for url: ...&client_id=test-client-id&client_secret=test-client-secret",
            response=rejected,
        )
        mock_get.return_value = failing

        response = self.client.get(f"/api/weather/{self.city.id}/")
        self.assertEqual(response.status_code, 502)
        self.assertNotIn("test-client-secret", response.content.decode())

    @patch("weathermap.views.requests.get", side_effect=requests.exceptions.Timeout)
    def test_timeout_returns_502(self, mock_get):
        response = self.client.get(f"/api/weather/{self.city.id}/")
        self.assertEqual(response.status_code, 502)

    @patch("weathermap.views.requests.get")
    def test_unexpected_payload_returns_502(self, mock_get):
        mock_get.return_value = fake_response({"unexpected": "shape"})
        response = self.client.get(f"/api/weather/{self.city.id}/")
        self.assertEqual(response.status_code, 502)

    # Forecast Tests
    @patch("weathermap.views.requests.get")
    def test_forecast_success(self, mock_get):
        mock_get.return_value = fake_response(SAMPLE_FORECAST_RESPONSE)
        response = self.client.get(f"/api/forecast/{self.city.id}/")

        self.assertEqual(response.status_code, 200)
        data = response.json()

        self.assertEqual(data["city"], "Dublin")
        self.assertEqual(len(data["forecast"]), 3)
        self.assertEqual(data["forecast"][0]["date"], "2025-01-15")
        self.assertEqual(data["forecast"][0]["temp"], 15.0)
        self.assertEqual(data["forecast"][0]["description"], "Sunny")
        self.assertEqual(mock_get.call_args.kwargs["params"]["filter"], "day")
        self.assertEqual(mock_get.call_args.kwargs["params"]["limit"], 3)

    def test_forecast_unknown_city_returns_404(self):
            response = self.client.get("/api/weather/999999/")
            self.assertEqual(response.status_code, 404)

    @override_settings(XWEATHER_CLIENT_ID=None, XWEATHER_CLIENT_SECRET=None)
    def test_forecast_missing_key_returns_503(self):
        response = self.client.get(f"/api/forecast/{self.city.id}/")
        self.assertEqual(response.status_code, 503)

    @patch("weathermap.views.requests.get")
    def test_forecast_rejected_key_does_not_leak_secret(self, mock_get):
        rejected = MagicMock(status_code=401)
        failing = fake_response()
        failing.raise_for_status.side_effect = requests.exceptions.HTTPError(
            "401 Client Error: Unauthorized for url: ...&client_id=test-client-id&client_secret=test-client-secret",
            response=rejected,
        )
        mock_get.return_value = failing

        response = self.client.get(f"/api/forecast/{self.city.id}/")
        self.assertEqual(response.status_code, 502)
        self.assertNotIn("test-client-secret", response.content.decode())

    @patch("weathermap.views.requests.get", side_effect=requests.exceptions.Timeout)
    def test_forecast_timeout_returns_502(self, mock_get):
        response = self.client.get(f"/api/forecast/{self.city.id}/")
        self.assertEqual(response.status_code, 502)

    @patch("weathermap.views.requests.get")
    def test_forecast_unexpected_payload_returns_502(self, mock_get):
        mock_get.return_value = fake_response({"unexpected": "shape"})
        response = self.client.get(f"/api/forecast/{self.city.id}/")
        self.assertEqual(response.status_code, 502)