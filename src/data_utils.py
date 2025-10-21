import pandas as pd

def parse_cwa_json(data):
    """
    將 CWA JSON 轉成 DataFrame。
    目前支援三種格式：
      A) data['records']['Station']            ← 你現在的檔案是這種
      B) data['records']['location']
      C) data['cwaopendata']['location']
    """
    rows = []

    # A) 新版：records → Station
    if isinstance(data, dict) and "records" in data and isinstance(data["records"], dict) and "Station" in data["records"]:
        for s in data["records"]["Station"]:
            station = s.get("StationName")
            geo = s.get("GeoInfo", {})
            county = geo.get("CountyName")
            town   = geo.get("TownName")
            obs    = (s.get("ObsTime") or {}).get("DateTime")

            we = s.get("WeatherElement", {}) or {}
            # 有些是字串、有些是 dict
            temp = _to_float(we.get("AirTemperature"))
            rh   = _to_float(we.get("RelativeHumidity"))
            ws   = _to_float(we.get("WindSpeed"))
            wd   = _to_float(we.get("WindDirection"))
            # Now 可能是 {'Precipitation': '0.0'}
            now  = we.get("Now") or {}
            rain = _to_float(now.get("Precipitation") if isinstance(now, dict) else None)

            rows.append({
                "station": station,
                "county": county,
                "town": town,
                "datetime": obs,
                "TEMP": temp,
                "RH": rh,
                "WDSD": ws,
                "WDIR": wd,
                "H_1R": rain,  # 先放到 H_1R 欄(1hr降雨)，之後可再調整命名
            })

    # B) 舊版：records → location
    elif "records" in data and isinstance(data["records"], dict) and "location" in data["records"]:
        for loc in data["records"]["location"]:
            station = loc.get("locationName")
            for t in loc.get("time", []):
                obs_time = t.get("obsTime")
                row = {"station": station, "datetime": obs_time}
                for elem in t.get("weatherElement", []):
                    name = elem.get("elementName")
                    if not name:
                        continue
                    ev = elem.get("elementValue")
                    val = ev.get("value") if isinstance(ev, dict) else ev
                    row[name] = _to_float(val)
                rows.append(row)

    # C) 舊版：cwaopendata → location
    elif "cwaopendata" in data and isinstance(data["cwaopendata"], dict) and "location" in data["cwaopendata"]:
        for loc in data["cwaopendata"]["location"]:
            station = loc.get("locationName")
            for t in loc.get("time", []):
                obs_time = t.get("obsTime")
                row = {"station": station, "datetime": obs_time}
                for elem in t.get("weatherElement", []):
                    name = elem.get("elementName")
                    if not name:
                        continue
                    ev = elem.get("elementValue")
                    val = ev.get("value") if isinstance(ev, dict) else ev
                    row[name] = _to_float(val)
                rows.append(row)

    else:
        raise KeyError("找不到 location/Station（JSON 結構非 records/Station、records/location 或 cwaopendata/location）")

    df = pd.DataFrame(rows)
    if "datetime" in df.columns:
        df["datetime"] = pd.to_datetime(df["datetime"], errors="coerce")
    return df


def _to_float(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def merge_pm25_weather(pm25_df, cwa_df, station_map=None):
    """
    以 (站名 + 小時) 合併 PM2.5 與氣象。
    pm25_df 欄位需包含：['sitename','datetime','PM25']
    cwa_df   欄位需包含：['station','datetime', ...氣象欄位]
    """
    l = pm25_df.copy()
    r = cwa_df.copy()

    # 對齊到小時
    l["datetime"] = pd.to_datetime(l["datetime"]).dt.floor("h")
    r["datetime"] = pd.to_datetime(r["datetime"]).dt.floor("h")

    # 🚩 移除時區，避免 merge 出錯
    if pd.api.types.is_datetime64tz_dtype(r["datetime"]):
        r["datetime"] = r["datetime"].dt.tz_convert(None)
    if pd.api.types.is_datetime64tz_dtype(l["datetime"]):
        l["datetime"] = l["datetime"].dt.tz_convert(None)

    # 如果有站名對應表
    if station_map:
        l["sitename"] = l["sitename"].replace(station_map)

    merged = pd.merge(
        l, r,
        left_on=["sitename", "datetime"],
        right_on=["station", "datetime"],
        how="inner"
    )
    return merged


def find_station_mismatch(pm25_df, cwa_df):
    """看兩邊站名差異，幫忙做 mapping"""
    a = set(pm25_df["sitename"].unique())
    b = set(cwa_df["station"].unique())
    return {
        "only_in_pm25": sorted(a - b),
        "only_in_cwa":  sorted(b - a),
        "intersection": sorted(a & b),
    }
