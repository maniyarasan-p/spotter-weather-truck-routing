import unittest

from .risk import (
    assess_checkpoint,
    classify_rain,
    classify_snow,
    classify_wind,
    recommend_route,
)


class WeatherRiskTests(unittest.TestCase):
    def test_wind_thresholds(self):
        self.assertEqual(classify_wind(24.9), "Low")
        self.assertEqual(classify_wind(25), "Moderate")
        self.assertEqual(classify_wind(35), "High")
        self.assertEqual(classify_wind(45), "Severe")
        self.assertEqual(classify_wind(55), "No Travel")

    def test_rain_thresholds(self):
        self.assertEqual(classify_rain(0.09), "Low")
        self.assertEqual(classify_rain(0.10), "Moderate")
        self.assertEqual(classify_rain(0.25), "High")
        self.assertEqual(classify_rain(0.50), "Severe")
        self.assertEqual(classify_rain(1.01), "No Travel")

    def test_snow_thresholds(self):
        self.assertEqual(classify_snow(0.49), "Low")
        self.assertEqual(classify_snow(0.5), "Moderate")
        self.assertEqual(classify_snow(1.0), "High")
        self.assertEqual(classify_snow(2.0), "Severe")
        self.assertEqual(classify_snow(3.01), "No Travel")

    def test_heavy_load_wind_rule(self):
        result = assess_checkpoint({"wind_mph": 46}, load_weight_lb=31000)
        self.assertEqual(result["risk_level"], "No Travel")

    def test_very_high_wind_is_no_travel_for_any_load(self):
        result = assess_checkpoint({"wind_mph": 55}, load_weight_lb=10000)
        self.assertEqual(result["risk_level"], "No Travel")

    def test_heavy_load_at_45_mph_is_no_travel(self):
        result = assess_checkpoint({"wind_mph": 45}, load_weight_lb=45000)
        self.assertEqual(result["risk_level"], "No Travel")

    def test_heavy_load_at_35_mph_is_severe(self):
        result = assess_checkpoint({"wind_mph": 35}, load_weight_lb=45000)
        self.assertEqual(result["risk_level"], "Severe")

    def test_route_recommendation(self):
        routes = [
            {"route_id": "A", "severe_miles": 10, "high_miles": 5, "average_risk_score": 2, "duration_hours": 3},
            {"route_id": "B", "severe_miles": 0, "high_miles": 8, "average_risk_score": 2, "duration_hours": 4},
        ]
        self.assertEqual(recommend_route(routes), "B")


if __name__ == "__main__":
    unittest.main()
