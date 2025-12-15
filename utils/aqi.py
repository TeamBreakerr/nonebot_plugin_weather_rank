def calculate_aqi_us(pm25: float) -> int:
    """
    Calculate US AQI from PM2.5 concentration (ug/m3).
    Based on US EPA 2016 standard.
    """
    if pm25 < 0:
        return 0
    
    if pm25 <= 12.0:
        return _linear(50, 0, 12.0, 0, pm25)
    elif pm25 <= 35.4:
        return _linear(100, 51, 35.4, 12.1, pm25)
    elif pm25 <= 55.4:
        return _linear(150, 101, 55.4, 35.5, pm25)
    elif pm25 <= 150.4:
        return _linear(200, 151, 150.4, 55.5, pm25)
    elif pm25 <= 250.4:
        return _linear(300, 201, 250.4, 150.5, pm25)
    elif pm25 <= 350.4:
        return _linear(400, 301, 350.4, 250.5, pm25)
    elif pm25 <= 500.4:
        return _linear(500, 401, 500.4, 350.5, pm25)
    else:
        return 500

def _linear(aqi_high, aqi_low, conc_high, conc_low, conc):
    return int(((aqi_high - aqi_low) / (conc_high - conc_low)) * (conc - conc_low) + aqi_low)

def get_aqi_category_us(aqi: int) -> str:
    if aqi <= 50:
        return "Good"
    elif aqi <= 100:
        return "Moderate"
    elif aqi <= 150:
        return "Unhealthy for Sensitive Groups"
    elif aqi <= 200:
        return "Unhealthy"
    elif aqi <= 300:
        return "Very Unhealthy"
    else:
        return "Hazardous"
